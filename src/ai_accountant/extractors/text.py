"""text/plain と text/html のテキスト抽出。"""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path

from ai_accountant.models import ExtractedText


def _decode(data: bytes) -> str:
    for encoding in ("utf-8", "cp932"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


class PlainTextExtractor:
    name = "plain-text"

    def extract(self, path: Path) -> ExtractedText:
        try:
            text = _decode(path.read_bytes()).strip()
        except OSError as exc:
            return ExtractedText.failure(f"テキストを読み込めません: {exc}")
        if not text:
            return ExtractedText.failure("テキストが空です")
        return ExtractedText.success(text)


class _HtmlTextCollector(HTMLParser):
    _SKIP_TAGS = {"script", "style", "noscript"}

    def __init__(self) -> None:
        super().__init__()
        self._chunks: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(data)

    def text(self) -> str:
        return "\n".join(line.strip() for line in "".join(self._chunks).splitlines() if line.strip())


class HtmlTextExtractor:
    name = "html-text"

    def extract(self, path: Path) -> ExtractedText:
        try:
            raw = _decode(path.read_bytes())
        except OSError as exc:
            return ExtractedText.failure(f"HTMLを読み込めません: {exc}")
        parser = _HtmlTextCollector()
        parser.feed(raw)
        parser.close()
        text = parser.text()
        if not text:
            return ExtractedText.failure("HTMLからテキストを抽出できませんでした")
        return ExtractedText.success(text)
