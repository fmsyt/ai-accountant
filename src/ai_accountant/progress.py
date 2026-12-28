"""処理中に工程の進捗を出力するためのレポーター。"""

from __future__ import annotations

import sys
from typing import Protocol, TextIO


class ProgressReporter(Protocol):
    def emit(self, message: str) -> None: ...


class NullProgress:
    """出力しないレポーター（テストやライブラリ利用時の既定）。"""

    def emit(self, message: str) -> None:
        return None


class StdoutProgress:
    """1工程ごとに即時フラッシュして STDOUT へ出す。"""

    def __init__(self, stream: TextIO | None = None) -> None:
        self._stream = stream

    def emit(self, message: str) -> None:
        stream = self._stream if self._stream is not None else sys.stdout
        stream.write(message + "\n")
        stream.flush()
