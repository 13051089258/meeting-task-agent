"""沿用课程实验 16 的模型客户端接口，适配 OpenAI 兼容服务。"""
from __future__ import annotations

import json
import urllib.error
import urllib.request


class LLMUnavailable(Exception):
    """未配置密钥或网络不可达时抛出，供上层切换到离线确定性模式。"""


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str,
                 temperature: float = 0.0, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.timeout = timeout

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def chat(self, messages: list[dict], max_tokens: int = 600) -> str:
        if not self.available:
            raise LLMUnavailable("未配置 API Key")
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": max_tokens,
        }
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + self.api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip()
        except (urllib.error.URLError, KeyError, ValueError, TimeoutError) as exc:
            raise LLMUnavailable(f"模型调用失败：{type(exc).__name__}: {exc}") from exc
