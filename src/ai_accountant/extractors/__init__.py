"""テキスト抽出器のパッケージ。"""

from ai_accountant.extractors.base import TextExtractor
from ai_accountant.extractors.registry import select_extractor

__all__ = ["TextExtractor", "select_extractor"]
