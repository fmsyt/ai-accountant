"""配置先パスの連番管理。1回の実行内で同じ配置先を二重に計画しない。"""

from __future__ import annotations

from pathlib import Path

from ai_accountant.models import ReceiptFields
from ai_accountant.naming import destination_for


class PlacementPlanner:
    def __init__(self, dest_dir: Path) -> None:
        self._dest_dir = dest_dir
        self._reserved: set[Path] = set()

    def reserve(self, fields: ReceiptFields, extension: str) -> Path:
        destination = destination_for(
            self._dest_dir,
            fields,
            extension,
            reserved=self._reserved,
        )
        self._reserved.add(destination)
        return destination
