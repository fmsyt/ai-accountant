"""MIME type からテキスト抽出器を選ぶ入口。"""

from __future__ import annotations

from ai_accountant.extractors.base import TextExtractor
from ai_accountant.extractors.image import ImageExtractor, UnsupportedExtractor
from ai_accountant.extractors.pdf import PdfTextExtractor
from ai_accountant.extractors.text import HtmlTextExtractor, PlainTextExtractor
from ai_accountant.mime import Route, route_mime


def select_extractor(mime: str) -> TextExtractor:
    route = route_mime(mime)
    if route is Route.PDF:
        return PdfTextExtractor()
    if route is Route.PLAIN_TEXT:
        return PlainTextExtractor()
    if route is Route.HTML:
        return HtmlTextExtractor()
    if route is Route.IMAGE:
        return ImageExtractor()
    return UnsupportedExtractor(mime)
