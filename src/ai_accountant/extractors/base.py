"""テキスト抽出器の共通インターフェース。"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from ai_accountant.models import ExtractedText


class TextExtractor(Protocol):
    """1ファイルからテキストを抽出する工程。実装を差し替え可能にする。"""

    name: str

    def extract(self, path: Path) -> ExtractedText: ...
