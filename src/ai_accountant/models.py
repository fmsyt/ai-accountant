"""ドメインモデルとレポート用の値オブジェクト。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum
from pathlib import Path


class DocumentKind(str, Enum):
    """内容から判定した書類の種類。"""

    RECEIPT = "receipt"
    CREDIT_CARD_STATEMENT = "credit_card_statement"
    STATEMENT = "statement"
    OTHER = "other"

    @property
    def label(self) -> str:
        if self is DocumentKind.RECEIPT:
            return "領収書"
        if self is DocumentKind.CREDIT_CARD_STATEMENT:
            return "クレジットカード明細"
        if self is DocumentKind.STATEMENT:
            return "明細書"
        return "その他"


@dataclass(frozen=True)
class ReceiptFields:
    """LLM 抽出結果を検証した領収書の3項目。"""

    date: date
    store: str
    amount: int
    kind: DocumentKind = DocumentKind.RECEIPT


class ReportStatus(str, Enum):
    PLANNED = "planned"  # dry-run で配置予定
    PLACED = "placed"  # apply で配置済み
    NEEDS_REVIEW = "needs_review"  # dry-run で要確認行き予定
    MOVED_TO_REVIEW = "moved_to_review"  # apply で要確認へ移動済み
    DEFERRED = "deferred"  # 次回に回す（strata応答なし等）
    SKIPPED_TOO_NEW = "skipped_too_new"  # mtime が新しい
    SKIPPED_PROCESSED = "skipped_processed"  # md5 が台帳に存在


@dataclass(frozen=True)
class FileReport:
    source: Path
    status: ReportStatus
    md5: str | None = None
    mime: str | None = None
    fields: ReceiptFields | None = None
    destination: Path | None = None
    reason: str | None = None
    used_cached_fields: bool = False


@dataclass(frozen=True)
class ScannedFile:
    path: Path
    mtime: float
    age_seconds: float


@dataclass(frozen=True)
class ExtractedText:
    """テキスト抽出の結果。成功時は text、失敗時は reason が入る。"""

    text: str | None
    reason: str | None = None

    @property
    def ok(self) -> bool:
        return self.text is not None

    @staticmethod
    def success(text: str) -> "ExtractedText":
        return ExtractedText(text=text)

    @staticmethod
    def failure(reason: str) -> "ExtractedText":
        return ExtractedText(text=None, reason=reason)
