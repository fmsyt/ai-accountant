"""MIME type の判定と入口振り分け。

拡張子に頼る前に先頭バイトを見て、PDF と主要画像は確実に判定する。
"""

from __future__ import annotations

import mimetypes
from enum import Enum
from pathlib import Path

MIME_PDF = "application/pdf"
MIME_PLAIN = "text/plain"
MIME_HTML = "text/html"
MIME_UNKNOWN = "application/octet-stream"


class Route(str, Enum):
    PDF = "pdf"
    PLAIN_TEXT = "plain_text"
    HTML = "html"
    IMAGE = "image"
    UNSUPPORTED = "unsupported"


def _sniff_mime(head: bytes) -> str | None:
    if head.startswith(b"%PDF-"):
        return MIME_PDF
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"II*\x00") or head.startswith(b"MM\x00*"):
        return "image/tiff"
    if head.startswith(b"BM"):
        return "image/bmp"
    return None


def detect_mime(path: Path) -> str:
    try:
        with path.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        head = b""
    sniffed = _sniff_mime(head)
    if sniffed:
        return sniffed
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or MIME_UNKNOWN


def route_mime(mime: str) -> Route:
    mime = mime.lower()
    if mime == MIME_PDF:
        return Route.PDF
    if mime == MIME_PLAIN:
        return Route.PLAIN_TEXT
    if mime == MIME_HTML:
        return Route.HTML
    if mime.startswith("image/"):
        return Route.IMAGE
    return Route.UNSUPPORTED
