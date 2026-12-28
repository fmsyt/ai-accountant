"""md5 ごとの領収書項目キャッシュ。1件を1ファイル（<md5>.json）で保存する。

dry-run の抽出結果を --apply で再利用するためのもの。
"""

from __future__ import annotations

import json
import os
import re
from datetime import date
from pathlib import Path

from ai_accountant.models import DocumentKind, ReceiptFields

_MD5_PATTERN = re.compile(r"[0-9a-f]{32}")


class FieldCache:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    @property
    def directory(self) -> Path:
        return self._directory

    def _entry_path(self, md5: str) -> Path:
        if not _MD5_PATTERN.fullmatch(md5):
            raise ValueError(f"md5 の形式が不正です: {md5!r}")
        return self._directory / f"{md5}.json"

    def get(self, md5: str) -> ReceiptFields | None:
        path = self._entry_path(md5)
        if not path.exists():
            return None
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(entry, dict):
            return None
        raw_date = entry.get("date")
        store = entry.get("store")
        amount = entry.get("amount")
        raw_kind = entry.get("kind")
        if not isinstance(raw_date, str) or not isinstance(store, str):
            return None
        if not isinstance(raw_kind, str):
            return None  # 種類を記録していない旧形式のキャッシュは無効扱い
        if isinstance(amount, bool) or not isinstance(amount, int):
            return None
        try:
            kind = DocumentKind(raw_kind)
        except ValueError:
            return None
        if kind is DocumentKind.OTHER:
            return None
        try:
            parsed_date = date.fromisoformat(raw_date)
        except ValueError:
            return None
        if not store.strip() or amount < 0:
            return None
        return ReceiptFields(date=parsed_date, store=store, amount=amount, kind=kind)

    def put(self, md5: str, fields: ReceiptFields) -> None:
        path = self._entry_path(md5)
        self._directory.mkdir(parents=True, exist_ok=True)
        entry = {
            "kind": fields.kind.value,
            "date": fields.date.isoformat(),
            "store": fields.store,
            "amount": fields.amount,
        }
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)

    def remove(self, md5: str) -> None:
        self._entry_path(md5).unlink(missing_ok=True)
