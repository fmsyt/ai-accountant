"""配置台帳（JSON Lines）の読み書き。md5 で処理済み判定する。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ai_accountant.models import ReceiptFields


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def make_entry(
    fields: ReceiptFields,
    *,
    md5: str,
    source_filename: str,
    dest_path: str,
) -> dict[str, object]:
    return {
        "date": fields.date.isoformat(),
        "store": fields.store,
        "amount": fields.amount,
        "source_filename": source_filename,
        "md5": md5,
        "dest_path": dest_path,
        "recorded_at": _utc_now_iso(),
    }


class Ledger:
    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def entries(self) -> list[dict[str, object]]:
        if not self._path.exists():
            return []
        entries: list[dict[str, object]] = []
        with self._path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue  # 壊れた行は無視して他を読む
                if isinstance(entry, dict):
                    entries.append(entry)
        return entries

    def known_md5s(self) -> set[str]:
        return {
            str(entry["md5"])
            for entry in self.entries()
            if isinstance(entry.get("md5"), str)
        }

    def append(self, entry: dict[str, object]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
