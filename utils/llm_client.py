"""
LLM 客户端 - 封装 AI 模型调用

支持：
- Anthropic / 火山引擎 Claude API
- 批量对话、结构化 JSON 输出
"""
import json
import os
from typing import Any, Dict, List, Optional

from loguru import logger


def resolve_api_key(config: Optional[dict] = None) -> str:
    """按通用 → 云厂商顺序解析 API Key，避免把 Qwen Key 叫成 ANTHROPIC_API_KEY。"""
    config = config or {}
    for value in (
        config.get("api_key"),
        os.environ.get("LLM_API_KEY"),
        os.environ.get("DASHSCOPE_API_KEY"),
        os.environ.get("OPENAI_API_KEY"),
        os.environ.get("ANTHROPIC_API_KEY"),
    ):
        if value:
            return str(value)
    return ""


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
    ):
        self.api_key = api_key or resolve_api_key({"api_key": ""})
        self.base_url = base_url or os.environ.get("ANTHROPIC_BASE_URL", "")
        self.model = model
        self.provider = provider.lower()
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.extra_body = extra_body or {}
        self._client = None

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
        try:
            return json.loads(stripped)
        except (json.JSONDecodeError, ValueError):
            pass

        # 尝试提取 ```json ... ``` 代码块
        import re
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

        logger.warning(f"无法从 LLM 响应中解析 JSON: {text[:200]}")
        return None
