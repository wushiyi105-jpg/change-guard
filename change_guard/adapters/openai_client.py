"""Minimal OpenAI-compatible chat client using only the standard library HTTP stack."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from change_guard.domain.errors import ModelFailure
from change_guard.domain.ports import ModelPort

MAX_RESPONSE = 2_000_000


class OpenAICompatibleClient(ModelPort):
    def __init__(self, timeout: int = 45) -> None:
        self.timeout = timeout

    @staticmethod
    def endpoint(base_url: str) -> str:
        base = base_url.rstrip("/")
        return f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"

    def complete(self, base_url: str, api_key: str, model: str, messages: list[dict]) -> str:
        body = json.dumps({
            "model": model,
            "messages": messages,
            "temperature": 0,
        }, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint(base_url),
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read(MAX_RESPONSE + 1)
        except urllib.error.HTTPError as exc:
            detail = exc.read(600).decode("utf-8", "replace").strip()
            raise ModelFailure(f"模型服务返回 HTTP {exc.code}：{detail or exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise ModelFailure(f"无法连接模型服务：{exc.reason}") from exc
        except TimeoutError as exc:
            raise ModelFailure("模型服务超时") from exc
        if len(raw) > MAX_RESPONSE:
            raise ModelFailure("模型响应超过 2 MB，已拒绝")
        try:
            payload = json.loads(raw.decode("utf-8"))
            content = payload["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ModelFailure("模型响应不是 OpenAI-compatible chat/completions 结构") from exc
        if not isinstance(content, str) or not content.strip():
            raise ModelFailure("模型返回了空内容")
        return content
