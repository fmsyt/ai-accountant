"""strata 失敗回数の永続化。一定回数で要確認へ送るために使う。"""

from __future__ import annotations

import json
import os
from pathlib import Path


class FailureStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _load(self) -> dict[str, int]:
        if not self._path.exists():
            return {}
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {
            str(key): int(value)
            for key, value in data.items()
            if isinstance(value, int) and value >= 0
        }

    def _save(self, data: dict[str, int]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)

    def get(self, md5: str) -> int:
        return self._load().get(md5, 0)

    def increment(self, md5: str) -> int:
        data = self._load()
        count = data.get(md5, 0) + 1
        data[md5] = count
        self._save(data)
        return count

    def clear(self, md5: str) -> None:
        data = self._load()
        if md5 in data:
            del data[md5]
            self._save(data)
