"""dry-run / apply の結果表示。"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from ai_accountant.models import FileReport, ReportStatus

_STATUS_LABELS = {
    ReportStatus.PLANNED: "配置予定",
    ReportStatus.PLACED: "配置済み",
    ReportStatus.NEEDS_REVIEW: "要確認予定",
    ReportStatus.MOVED_TO_REVIEW: "要確認へ移動",
    ReportStatus.DEFERRED: "保留(次回)",
    ReportStatus.SKIPPED_TOO_NEW: "スキップ(更新直後)",
    ReportStatus.SKIPPED_PROCESSED: "スキップ(処理済み)",
}


def _format_report(report: FileReport) -> list[str]:
    label = _STATUS_LABELS[report.status]
    lines = [f"[{label}] {report.source.name}"]
    if report.mime:
        lines.append(f"  MIME: {report.mime}")
    if report.md5:
        lines.append(f"  md5: {report.md5}")
    if report.fields is not None:
        fields = report.fields
        lines.append(
            f"  抽出: {fields.kind.label} / {fields.date.isoformat()} / "
            f"{fields.store} / {fields.amount:,}円"
        )
        if report.used_cached_fields:
            lines.append("  抽出結果: md5 キャッシュを再利用")
    if report.destination is not None:
        lines.append(f"  行き先: {report.destination}")
    if report.reason:
        lines.append(f"  理由: {report.reason}")
    return lines


def render_report(
    reports: list[FileReport],
    *,
    dry_run: bool,
    inbox_dir: Path,
    dest_dir: Path,
) -> str:
    lines: list[str] = []
    mode = "dry-run（ファイルは移動しません）" if dry_run else "apply（ファイルを移動します）"
    lines.append(f"モード: {mode}")
    lines.append(f"inbox: {inbox_dir}")
    lines.append(f"配置先: {dest_dir}")
    lines.append("")
    if not reports:
        lines.append("処理対象のファイルはありません。")
    for report in reports:
        lines.extend(_format_report(report))
        lines.append("")

    counts = Counter(report.status for report in reports)
    summary = ", ".join(
        f"{_STATUS_LABELS[status]}: {counts[status]}"
        for status in _STATUS_LABELS
        if counts[status]
    )
    lines.append(f"合計 {len(reports)} 件" + (f"（{summary}）" if summary else ""))
    return "\n".join(lines)
