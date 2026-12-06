"""
HTTP 请求工具 - 封装 httpx，带重试、UA 轮换、代理支持
"""
from typing import Optional

import httpx
from fake_useragent import UserAgent
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type


class HttpClient:
    """带重试和 UA 轮换的 HTTP 客户端"""

    def __init__(self, timeout: float = 15.0, max_retries: int = 3,
                 proxy: Optional[str] = None, default_headers: Optional[dict] = None):
        self.timeout = timeout
        self.max_retries = max_retries
        self.proxy = proxy
        self.ua = UserAgent()
        self.default_headers = default_headers or {}
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                proxy=self.proxy,
                http2=False,  # 需要时可开启，需要安装 httpx[http2]
                follow_redirects=True,
            )
        return self._client

    def _make_headers(self, custom_headers: Optional[dict] = None) -> dict:
        headers = {
            "User-Agent": self.ua.random,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            **self.default_headers,
        }
        if custom_headers:
            headers.update(custom_headers)
        return headers

    async def get(self, url: str, params: Optional[dict] = None,
                  headers: Optional[dict] = None, **kwargs) -> httpx.Response:
        """异步 GET，带重试"""
        client = await self._get_client()
        merged_headers = self._make_headers(headers)

        @retry(
            stop=stop_after_attempt(self.max_retries),
            wait=wait_exponential(multiplier=1, min=1, max=10),
            retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
            reraise=True,
        )
        async def _do():
            resp = await client.get(url, params=params, headers=merged_headers, **kwargs)
            resp.raise_for_status()
            return resp

        try:
            return await _do()
        except Exception as e:
            logger.warning(f"HTTP GET failed {url}: {e}")
            raise

    async def get_json(self, url: str, params: Optional[dict] = None,
                       headers: Optional[dict] = None, **kwargs) -> dict | list:
        """异步 GET JSON"""
        resp = await self.get(url, params=params, headers=headers, **kwargs)
        return resp.json()

    async def get_text(self, url: str, params: Optional[dict] = None,
                       headers: Optional[dict] = None, **kwargs) -> str:
        """异步 GET 文本"""
        resp = await self.get(url, params=params, headers=headers, **kwargs)
        return resp.text

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None
