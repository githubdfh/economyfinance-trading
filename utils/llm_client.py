"""
LLM 客户端 - 封装 AI 模型调用

支持：
- Anthropic / 火山引擎 Claude API
- 批量对话、结构化 JSON 输出
"""
import json
import os
import re
from typing import Any, Dict, List, Optional

from loguru import logger


def resolve_api_key_with_source(config: Optional[dict] = None) -> tuple:
    """返回 (key, 来源名)。来源名用于日志，避免把 Key 本身打出来。"""
    config = config or {}
    provider = str(config.get("provider") or "").lower()
    base_url = str(config.get("base_url") or "").lower()
    candidates = [
        ("config.llm.api_key", config.get("api_key")),
        ("LLM_API_KEY", os.environ.get("LLM_API_KEY")),
    ]
    if provider in ("anthropic", "claude", "volcengine", "ark"):
        candidates.append(("ANTHROPIC_API_KEY", os.environ.get("ANTHROPIC_API_KEY")))
    elif provider in ("openai", "gpt"):
        if (
            "dashscope" in base_url
            or "aliyun" in base_url
            or "token-plan" in base_url
            or "qwencloud" in base_url
        ):
            if "token-plan" in base_url:
                # Token Plan 与按量计费的 Key 不通用，专用 Key 优先
                candidates.append(
                    ("QWEN_TOKEN_PLAN_API_KEY", os.environ.get("QWEN_TOKEN_PLAN_API_KEY"))
                )
                candidates.append(
                    ("TOKEN_PLAN_API_KEY", os.environ.get("TOKEN_PLAN_API_KEY"))
                )
            candidates.append(("DASHSCOPE_API_KEY", os.environ.get("DASHSCOPE_API_KEY")))
        else:
            candidates.append(("OPENAI_API_KEY", os.environ.get("OPENAI_API_KEY")))
    else:
        candidates.extend([
            ("DASHSCOPE_API_KEY", os.environ.get("DASHSCOPE_API_KEY")),
            ("OPENAI_API_KEY", os.environ.get("OPENAI_API_KEY")),
            ("ANTHROPIC_API_KEY", os.environ.get("ANTHROPIC_API_KEY")),
        ])
    for name, value in candidates:
        if value:
            return str(value), name
    return "", ""


def resolve_api_key(config: Optional[dict] = None) -> str:
    """按 provider 解析 API Key，避免把一家厂商的 Key 发到另一家。"""
    return resolve_api_key_with_source(config)[0]


class LLMClient:
    """LLM 调用客户端"""

    def __init__(
        self,
        api_key: str = "",
        base_url: str = "",
        model: str = "claude-sonnet-5",
        provider: str = "anthropic",
        max_tokens: int = 4000,
        temperature: float = 0.3,
        extra_body: Optional[dict] = None,
        pricing: Optional[dict] = None,
        max_retries: Optional[int] = None,
        timeout: Optional[float] = None,
    ):
        self.provider = provider.lower()
        self.api_key = api_key or resolve_api_key({
            "api_key": "", "provider": self.provider, "base_url": base_url,
        })
        if base_url:
            self.base_url = base_url
        elif self.provider in ("anthropic", "claude", "volcengine", "ark"):
            self.base_url = os.environ.get("ANTHROPIC_BASE_URL", "")
        else:
            self.base_url = os.environ.get("OPENAI_BASE_URL", "")
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.extra_body = extra_body or {}
        self.pricing = pricing or {}
        self.max_retries = max_retries
        self.timeout = timeout
        self.usage = {
            "calls": 0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
        self._client = None

    def _record_usage(self, prompt_tokens: int = 0, completion_tokens: int = 0) -> None:
        prompt_tokens = int(prompt_tokens or 0)
        completion_tokens = int(completion_tokens or 0)
        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += prompt_tokens
        self.usage["completion_tokens"] += completion_tokens
        self.usage["total_tokens"] += prompt_tokens + completion_tokens

    def usage_summary(self) -> dict:
        data = dict(self.usage)
        input_price = float(self.pricing.get("input_price_per_m", 0) or 0)
        output_price = float(self.pricing.get("output_price_per_m", 0) or 0)
        data["estimated_cost"] = round(
            data["prompt_tokens"] / 1_000_000 * input_price
            + data["completion_tokens"] / 1_000_000 * output_price,
            6,
        )
        return data

    def _get_client(self):
        """获取底层 SDK 客户端（懒加载）"""
        if self._client:
            return self._client

        if self.provider in ("anthropic", "claude", "volcengine", "ark"):
            try:
                import anthropic
            except ImportError:
                raise ImportError("需要安装 anthropic 库: pip install anthropic")

            if not self.api_key:
                raise ValueError("未配置 API Key，请在 config.yaml 中设置 llm.api_key 或设置环境变量 ANTHROPIC_API_KEY")

            kwargs = {
                "api_key": self.api_key,
            }
            if self.base_url:
                kwargs["base_url"] = self.base_url

            self._client = anthropic.Anthropic(**kwargs)

        elif self.provider in ("openai", "gpt"):
            try:
                import openai
            except ImportError:
                raise ImportError("需要安装 openai 库: pip install openai")

            if not self.api_key:
                raise ValueError("未配置 API Key")

            kwargs = {"api_key": self.api_key}
            if self.base_url:
                kwargs["base_url"] = self.base_url
            if self.max_retries is not None:
                kwargs["max_retries"] = max(0, int(self.max_retries))
            if self.timeout is not None:
                kwargs["timeout"] = float(self.timeout)

            self._client = openai.OpenAI(**kwargs)

        else:
            raise ValueError(f"不支持的 LLM provider: {self.provider}")

        return self._client

    def _create_supports_param(self, client, name: str) -> bool:
        """检测底层 SDK 的 messages.create 是否支持某个参数。

        anthropic SDK 1.x 起移除了 temperature 等参数，直接传会 TypeError，
        因此按签名动态决定是否传入。
        """
        import inspect

        try:
            params = inspect.signature(client.messages.create).parameters
            return name in params
        except (TypeError, ValueError):
            # 拿不到签名时按支持处理，出错再兜底
            return True

    def chat(self, prompt: str, system: str = "") -> str:
        """
        单次对话，返回文本内容。
        """
        client = self._get_client()

        if self.provider in ("anthropic", "claude", "volcengine", "ark"):
            messages = [{"role": "user", "content": prompt}]
            kwargs = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "messages": messages,
            }
            if system:
                kwargs["system"] = system
            if self._create_supports_param(client, "temperature"):
                kwargs["temperature"] = self.temperature
            resp = client.messages.create(**kwargs)
            usage = getattr(resp, "usage", None)
            if usage is not None:
                self._record_usage(
                    getattr(usage, "input_tokens", 0),
                    getattr(usage, "output_tokens", 0),
                )
            # 合并所有 text block
            text_parts = []
            for block in resp.content:
                if block.type == "text":
                    text_parts.append(block.text)
            return "\n".join(text_parts)

        elif self.provider in ("openai", "gpt"):
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})
            resp = client.chat.completions.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                messages=messages,
                **({"extra_body": self.extra_body} if self.extra_body else {}),
            )
            usage = getattr(resp, "usage", None)
            if usage is not None:
                self._record_usage(
                    getattr(usage, "prompt_tokens", 0),
                    getattr(usage, "completion_tokens", 0),
                )
            return resp.choices[0].message.content or ""

        return ""

    def chat_json(self, prompt: str, system: str = "") -> Any:
        """
        对话并解析为 JSON 对象。
        自动处理 ```json 代码块包裹的情况。
        """
        text = self.chat(prompt, system=system)
        return self._extract_json(text)

    @staticmethod
    def _extract_json(text: str) -> Any:
        """从文本中提取 JSON 对象/数组"""
        if not text:
            return None

        # 先尝试直接解析
        stripped = text.strip()
        # 去掉未闭合的 ```json 开头和可能的结尾 ```
        stripped = re.sub(r"^\s*```(?:json)?\s*", "", stripped, flags=re.I)
        stripped = re.sub(r"\s*```\s*$", "", stripped).strip()
        try:
            return json.loads(stripped)
        except (json.JSONDecodeError, ValueError):
            pass

        # 尝试提取 ```json ... ``` 代码块
        m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", stripped)
        if m:
            try:
                return json.loads(m.group(1).strip())
            except (json.JSONDecodeError, ValueError):
                pass

        # 尝试提取第一个 { ... } 或 [ ... ]
        for opener, closer in [("{", "}"), ("[", "]")]:
            start = stripped.find(opener)
            end = stripped.rfind(closer)
            if start >= 0 and end > start:
                candidate = stripped[start : end + 1]
                try:
                    return json.loads(candidate)
                except (json.JSONDecodeError, ValueError):
                    continue

        # 输出被截断时：尽量抢救已经完整的对象，避免整批 20 条全丢
        salvaged = LLMClient._salvage_json_objects(stripped)
        if salvaged:
            logger.warning(
                f"LLM JSON 不完整，已抢救 {len(salvaged)} 个完整对象"
            )
            return salvaged

        logger.warning(
            f"无法从 LLM 响应中解析 JSON（长度 {len(text)}）: {text[:200]}"
        )
        return None

    @staticmethod
    def _salvage_json_objects(text: str) -> list:
        """从被截断的 JSON 数组/对象文本中提取完整对象。"""
        decoder = json.JSONDecoder()
        start = text.find("[")
        if start < 0:
            start = text.find("{")
        if start < 0:
            return []

        objects = []
        i = start + 1 if text[start] == "[" else start
        while i < len(text):
            while i < len(text) and text[i] in " \t\r\n,":
                i += 1
            if i >= len(text) or text[i] == "]":
                break
            try:
                obj, end = decoder.raw_decode(text, i)
            except (json.JSONDecodeError, ValueError):
                # 跳过坏对象，继续找下一个 {"... 对象，避免一个未转义引号
                # 导致整批已返回的结果全部丢弃。
                nxt = text.find('{"', i + 1)
                if nxt < 0:
                    break
                i = nxt
                continue
            objects.append(obj)
            i = end
        return objects
