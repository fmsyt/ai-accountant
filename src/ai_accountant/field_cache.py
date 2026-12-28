"""md5 ごとの領収書項目キャッシュ。dry-run の結果を apply で再利用する。"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

from ai_accountant.models import ReceiptFields


class FieldCache:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _load(self) -> dict[str, dict[str, object]]:
        if not self._path.exists():
            return {}
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {
            str(md5): entry
            for md5, entry in data.items()
            if isinstance(entry, dict)
        }

    def _save(self, data: dict[str, dict[str, object]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)

    def get(self, md5: str) -> ReceiptFields | None:
        entry = self._load().get(md5)
        if entry is None:
            return None
        raw_date = entry.get("date")
        store = entry.get("store")
        amount = entry.get("amount")
        if not isinstance(raw_date, str) or not isinstance(store, str):
            return None
        if isinstance(amount, bool) or not isinstance(amount, int):
            return None
        try:
            parsed_date = date.fromisoformat(raw_date)
        except ValueError:
            return None
        if not store.strip() or amount < 0:
            return None
        return ReceiptFields(date=parsed_date, store=store, amount=amount)

    def put(self, md5: str, fields: ReceiptFields) -> None:
        data = self._load()
        data[md5] = {
            "date": fields.date.isoformat(),
            "store": fields.store,
            "amount": fields.amount,
        }
        self._save(data)

    def remove(self, md5: str) -> None:
        data = self._load()
        if md5 in data:
            del data[md5]
            if data:
                self._save(data)
            else:
                self._path.unlink(missing_ok=True)
