"""ファイル名・配置パスの決定（決定的な処理。LLM 出力は直接パスにしない）。"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from ai_accountant.mime import MIME_HTML, MIME_PDF, MIME_PLAIN
from ai_accountant.models import ReceiptFields

MAX_STORE_LENGTH = 40
_FALLBACK_STORE = "不明"
_UNSAFE_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')
_WHITESPACE = re.compile(r"\s+")
_UNDERSCORES = re.compile(r"_+")

_MIME_EXTENSIONS = {
    MIME_PDF: ".pdf",
    MIME_PLAIN: ".txt",
    MIME_HTML: ".html",
}


def sanitize_store_name(raw: str, max_length: int = MAX_STORE_LENGTH) -> str:
    """店名をファイル名に埋め込める形へ正規化する。

    - NFKC 正規化
    - パス区切りや制御文字を除去
    - 空白をアンダースコアに置換
    - 先頭のドットを除去（隠しファイル化を防ぐ）
    - 長さ制限
    """
    text = unicodedata.normalize("NFKC", raw).strip()
    text = _UNSAFE_CHARS.sub("", text)
    text = _WHITESPACE.sub("_", text)
    text = _UNDERSCORES.sub("_", text).strip("._")
    if len(text) > max_length:
        text = text[:max_length].rstrip("._")
    return text or _FALLBACK_STORE


def extension_for(source_path: Path, mime: str) -> str:
    suffix = source_path.suffix.lower()
    if suffix and re.fullmatch(r"\.[a-z0-9]{1,8}", suffix):
        return suffix
    return _MIME_EXTENSIONS.get(mime.lower(), ".bin")


def year_dir(dest_dir: Path, fields: ReceiptFields) -> Path:
    return dest_dir / f"{fields.date.year:04d}"


def base_stem(fields: ReceiptFields) -> str:
    store = sanitize_store_name(fields.store)
    return f"{fields.date:%Y%m%d}_{fields.kind.label}_{store}"


def destination_for(
    dest_dir: Path,
    fields: ReceiptFields,
    extension: str,
    reserved: set[Path] | None = None,
) -> Path:
    """衝突しない配置先パスを返す。index は同日同名の連番（1始まり）。

    ``reserved`` に同一実行内で確定済みのパスを渡すと、それも衝突として数える。
    """
    directory = year_dir(dest_dir, fields)
    stem = base_stem(fields)
    reserved = reserved or set()
    index = 1
    while True:
        candidate = directory / f"{stem}_{index}{extension}"
        if not candidate.exists() and candidate not in reserved:
            return candidate
        index += 1


def unique_path_in(directory: Path, filename: str) -> Path:
    """要確認フォルダなど、元のファイル名を保ったまま衝突を避ける。"""
    candidate = directory / filename
    if not candidate.exists():
        return candidate
    path = Path(filename)
    stem, suffix = path.stem, path.suffix
    index = 1
    while True:
        candidate = directory / f"{stem}.{index}{suffix}"
        if not candidate.exists():
            return candidate
        index += 1
