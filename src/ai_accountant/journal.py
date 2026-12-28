"""移動・要確認への送り方を記録する追記型ログ。"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class Journal:
    def __init__(self, path: Path) -> None:
        self._path = path

    def record(
        self,
        action: str,
        *,
        source: Path,
        destination: Path | None = None,
        md5: str | None = None,
        reason: str | None = None,
    ) -> None:
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "action": action,
            "source": str(source),
            "destination": str(destination) if destination is not None else None,
            "md5": md5,
            "reason": reason,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            fh.flush()
