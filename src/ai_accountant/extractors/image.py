"""画像入口のプレースホルダ。

将来の流れ:
1. YomiToku で OCR（手書きは画像も strata に見せて照合）
2. 抽出テキストを strata へ渡す

現時点では未対応として要確認へ回す。
"""

from __future__ import annotations

from pathlib import Path

from ai_accountant.models import ExtractedText


class ImageExtractor:
    name = "image-placeholder"

    def extract(self, path: Path) -> ExtractedText:
        return ExtractedText.failure("画像は未対応です（将来OCR対応）")


class UnsupportedExtractor:
    """未対応 MIME type 用。理由に MIME を含める。"""

    name = "unsupported"

    def __init__(self, mime: str) -> None:
        self._mime = mime

    def extract(self, path: Path) -> ExtractedText:
        return ExtractedText.failure(f"未対応のMIMEタイプです: {self._mime}")
