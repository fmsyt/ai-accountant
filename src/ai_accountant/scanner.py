"""inbox をスキャンし、同期途中でないファイルだけを候補にする。"""

from __future__ import annotations

import time
from pathlib import Path

from ai_accountant.models import ScannedFile


def list_inbox_files(inbox_dir: Path) -> list[Path]:
    """inbox 直下の通常ファイルを名前順で返す（隠しファイルは除外）。"""
    return sorted(
        p
        for p in inbox_dir.iterdir()
        if p.is_file() and not p.name.startswith(".")
    )


def scan_inbox(inbox_dir: Path, min_age_seconds: int, now: float | None = None) -> list[ScannedFile]:
    """全候補を ScannedFile として返す。mtime が新しいものも含め、判定は呼び出し側で行う。"""
    now = time.time() if now is None else now
    results: list[ScannedFile] = []
    for path in list_inbox_files(inbox_dir):
        mtime = path.stat().st_mtime
        results.append(ScannedFile(path=path, mtime=mtime, age_seconds=now - mtime))
    return results


def is_stable(item: ScannedFile, min_age_seconds: int) -> bool:
    return item.age_seconds >= min_age_seconds
