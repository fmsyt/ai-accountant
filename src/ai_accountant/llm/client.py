"""OpenAI 互換 API（strata）への最小クライアント。"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from typing import Protocol


class LlmUnavailable(RuntimeError):
    """strata に到達できない・応答が得られないとき。次回に回す対象。"""


class ChatClient(Protocol):
    def complete(self, system_prompt: str, user_prompt: str) -> str: ...


class OpenAiCompatibleClient:
    """``POST {base_url}/chat/completions`` を呼ぶだけの薄い実装。"""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float | None) -> None:
        self._endpoint = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        payload = {
            "model": self._model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        request = urllib.request.Request(
            self._endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raise LlmUnavailable(f"strata が HTTP {exc.code} を返しました") from exc
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            raise LlmUnavailable(f"strata に接続できません: {exc}") from exc

        return _extract_message_content(body)


def _extract_message_content(body: str) -> str:
    try:
        parsed = json.loads(body)
        content = parsed["choices"][0]["message"]["content"]
    except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
        raise LlmUnavailable("strata の応答形式が想定と異なります") from exc
    if not isinstance(content, str) or not content.strip():
        raise LlmUnavailable("strata の応答が空です")
    return content
