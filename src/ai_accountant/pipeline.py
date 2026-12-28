"""inbox 1ファイルを処理するパイプライン。

工程ごとに関数（メソッド）を分け、各工程は差し替え可能な依存を受け取る:
- スキャン: scanner
- MIME 判定: mime
- テキスト抽出: TextExtractor（select_extractor で選択）
- 項目抽出: ReceiptFieldExtractor（strata）
- 命名・配置先決定: naming / planner
- 台帳・失敗回数・移動ログ: ledger / FailureStore / Journal
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ai_accountant.config import Config
from ai_accountant.extractors import TextExtractor, select_extractor
from ai_accountant.field_cache import FieldCache
from ai_accountant.failure_store import FailureStore
from ai_accountant.hashing import md5_file
from ai_accountant.journal import Journal
from ai_accountant.ledger import Ledger, make_entry
from ai_accountant.llm import (
    FieldExtractionError,
    LlmUnavailable,
    NonTargetDocument,
    ReceiptFieldExtractor,
)
from ai_accountant.mime import detect_mime
from ai_accountant.models import (
    ExtractedText,
    FileReport,
    ReceiptFields,
    ReportStatus,
    ScannedFile,
)
from ai_accountant.naming import extension_for, unique_path_in
from ai_accountant.planner import PlacementPlanner
from ai_accountant.progress import NullProgress, ProgressReporter
from ai_accountant.scanner import is_stable, scan_inbox


@dataclass
class ReceiptPipeline:
    config: Config
    field_extractor: ReceiptFieldExtractor
    ledger: Ledger
    failures: FailureStore
    field_cache: FieldCache
    journal: Journal
    planner: PlacementPlanner
    extractor_selector: Callable[[str], TextExtractor] = select_extractor
    progress: ProgressReporter = field(default_factory=NullProgress)
    _known_md5s: set[str] = field(default_factory=set, init=False, repr=False)

    def process_inbox(self) -> list[FileReport]:
        self.progress.emit(f"inbox をスキャン中: {self.config.inbox_dir}")
        self._known_md5s = self.ledger.known_md5s()
        scanned = scan_inbox(self.config.inbox_dir, self.config.min_age_seconds)
        self.progress.emit(f"候補ファイル: {len(scanned)} 件")
        reports: list[FileReport] = []
        for index, item in enumerate(scanned, start=1):
            self.progress.emit(f"[{index}/{len(scanned)}] {item.path.name}")
            reports.append(self.process_file(item))
        self.progress.emit("inbox の処理が完了しました")
        return reports

    def process_file(self, item: ScannedFile) -> FileReport:
        if not is_stable(item, self.config.min_age_seconds):
            self._emit(item.path, "更新直後のため次回に回します")
            return FileReport(
                source=item.path,
                status=ReportStatus.SKIPPED_TOO_NEW,
                reason=(
                    f"更新から{item.age_seconds:.0f}秒（{self.config.min_age_seconds}秒未満）"
                    "のため次回に回す"
                ),
            )
        try:
            return self._process_stable_file(item.path)
        except Exception as exc:  # noqa: BLE001 - 1ファイルの異常で全体を止めない
            self._emit(item.path, f"エラーが発生しました: {exc}")
            if not self.config.dry_run:
                self.journal.record("error", source=item.path, reason=str(exc))
            return FileReport(
                source=item.path,
                status=ReportStatus.DEFERRED,
                reason=f"処理中に例外が発生しました: {exc}",
            )

    # ---- 工程ごとのステップ ------------------------------------------------

    def _process_stable_file(self, path: Path) -> FileReport:
        self._emit(path, "md5 を計算中...")
        md5 = md5_file(path)
        self._emit(path, f"md5: {md5}")
        if md5 in self._known_md5s:
            self._emit(path, "台帳に登録済みのためスキップします")
            return FileReport(
                source=path,
                status=ReportStatus.SKIPPED_PROCESSED,
                md5=md5,
                reason="同じmd5が台帳に登録済み",
            )

        mime = detect_mime(path)
        self._emit(path, f"MIME: {mime}")
        fields = self.field_cache.get(md5)
        used_cached_fields = fields is not None
        if fields is not None:
            self._emit(path, "抽出項目キャッシュを再利用します")
        else:
            extracted = self._extract_text(path, mime)
            if not extracted.ok:
                self._emit(path, f"テキストを抽出できません: {extracted.reason}")
                return self._handle_review(
                    path,
                    md5=md5,
                    mime=mime,
                    reason=extracted.reason or "テキストを抽出できません",
                )
            self._emit(path, f"テキストを抽出しました（{len(extracted.text or '')}文字）")

            self._emit(path, "strata に項目抽出を依頼中...")
            try:
                fields = self.field_extractor.extract(extracted.text or "")
            except NonTargetDocument as exc:
                self._emit(path, str(exc))
                return self._handle_review(path, md5=md5, mime=mime, reason=str(exc))
            except FieldExtractionError as exc:
                self._emit(path, f"項目を抽出できません: {exc}")
                return self._handle_review(path, md5=md5, mime=mime, reason=f"項目を抽出できません: {exc}")
            except LlmUnavailable as exc:
                self._emit(path, f"strata から応答がありません: {exc}")
                return self._handle_llm_unavailable(path, md5=md5, mime=mime, reason=str(exc))

            self._emit(
                path,
                f"項目抽出完了: {fields.kind.label} / {fields.date.isoformat()} / "
                f"{fields.store} / {fields.amount:,}円",
            )
            if self.config.dry_run:
                self.field_cache.put(md5, fields)

        return self._handle_placement(
            path,
            md5=md5,
            mime=mime,
            fields=fields,
            used_cached_fields=used_cached_fields,
        )

    def _extract_text(self, path: Path, mime: str) -> ExtractedText:
        extractor = self.extractor_selector(mime)
        extractor_name = getattr(extractor, "name", type(extractor).__name__)
        self._emit(path, f"テキスト抽出中（{extractor_name}）...")
        return extractor.extract(path)

    def _handle_placement(
        self,
        path: Path,
        *,
        md5: str,
        mime: str,
        fields: ReceiptFields,
        used_cached_fields: bool = False,
    ) -> FileReport:
        extension = extension_for(path, mime)
        destination = self.planner.reserve(fields, extension)
        self._known_md5s.add(md5)
        self._emit(path, f"配置先: {destination}")

        if self.config.dry_run:
            return FileReport(
                source=path,
                status=ReportStatus.PLANNED,
                md5=md5,
                mime=mime,
                fields=fields,
                destination=destination,
                used_cached_fields=used_cached_fields,
            )

        self._emit(path, "ファイルを配置先へ移動中...")
        self._apply_place(path, destination, md5=md5, fields=fields)
        self._emit(path, "配置と台帳への記録が完了しました")
        return FileReport(
            source=path,
            status=ReportStatus.PLACED,
            md5=md5,
            mime=mime,
            fields=fields,
            destination=destination,
            used_cached_fields=used_cached_fields,
        )

    def _apply_place(
        self,
        source: Path,
        destination: Path,
        *,
        md5: str,
        fields: ReceiptFields,
    ) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        source_name = source.name
        shutil.move(str(source), str(destination))
        self.ledger.append(
            make_entry(
                fields,
                md5=md5,
                source_filename=source_name,
                dest_path=self._dest_relative(destination),
            )
        )
        self.journal.record("place", source=source, destination=destination, md5=md5)
        self.failures.clear(md5)
        self.field_cache.remove(md5)

    def _handle_llm_unavailable(
        self,
        path: Path,
        *,
        md5: str,
        mime: str,
        reason: str,
    ) -> FileReport:
        if self.config.dry_run:
            attempts = self.failures.get(md5) + 1
        else:
            attempts = self.failures.increment(md5)

        if attempts >= self.config.max_attempts:
            detail = f"strataへの失敗が{attempts}回に達したため要確認へ: {reason}"
            self._emit(path, detail)
            return self._handle_review(path, md5=md5, mime=mime, reason=detail)

        self._emit(path, f"次回に回します（試行{attempts}/{self.config.max_attempts}）")
        return FileReport(
            source=path,
            status=ReportStatus.DEFERRED,
            md5=md5,
            mime=mime,
            reason=f"{reason}（試行{attempts}/{self.config.max_attempts}、次回に回す）",
        )

    def _handle_review(
        self,
        path: Path,
        *,
        md5: str,
        mime: str,
        reason: str,
    ) -> FileReport:
        destination = unique_path_in(self.config.review_dir, path.name)
        self._emit(path, f"要確認行き: {reason}")
        if self.config.dry_run:
            self._emit(path, f"要確認の行き先: {destination}")
            return FileReport(
                source=path,
                status=ReportStatus.NEEDS_REVIEW,
                md5=md5,
                mime=mime,
                destination=destination,
                reason=reason,
            )

        self._emit(path, "要確認フォルダへ移動中...")
        self.config.review_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(destination))
        self.journal.record("review", source=path, destination=destination, md5=md5, reason=reason)
        self.failures.clear(md5)
        self._emit(path, f"要確認フォルダへ移動しました: {destination}")
        return FileReport(
            source=path,
            status=ReportStatus.MOVED_TO_REVIEW,
            md5=md5,
            mime=mime,
            destination=destination,
            reason=reason,
        )

    def _emit(self, path: Path, message: str) -> None:
        self.progress.emit(f"{path.name}: {message}")

    def _dest_relative(self, destination: Path) -> str:
        try:
            return str(destination.relative_to(self.config.dest_dir))
        except ValueError:
            return str(destination)
