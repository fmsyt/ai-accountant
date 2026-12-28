import json
import os
import time
from datetime import date
from pathlib import Path

from ai_accountant.config import load_config
from ai_accountant.field_cache import FieldCache
from ai_accountant.failure_store import FailureStore
from ai_accountant.journal import Journal
from ai_accountant.ledger import Ledger
from ai_accountant.llm import FieldExtractionError, LlmUnavailable, NonTargetDocument
from ai_accountant.models import DocumentKind, ReceiptFields, ReportStatus
from ai_accountant.pipeline import ReceiptPipeline
from ai_accountant.planner import PlacementPlanner


class FakeFieldExtractor:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = 0

    def extract(self, text: str):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.result


class RecordingProgress:
    def __init__(self):
        self.messages = []

    def emit(self, message: str) -> None:
        self.messages.append(message)


FIELDS = ReceiptFields(date=date(2026, 12, 28), store="テスト商店", amount=1200)


def _config(tmp_path: Path, *, dry_run: bool = True, max_attempts: int = 3):
    inbox = tmp_path / "inbox"
    dest = tmp_path / "dest"
    inbox.mkdir(exist_ok=True)
    env = {
        "RECEIPT_INBOX_DIR": str(inbox),
        "RECEIPT_DEST_DIR": str(dest),
        "RECEIPT_STATE_DIR": str(tmp_path / "state"),
        "STRATA_API_KEY": "test-key",
        "RECEIPT_MAX_ATTEMPTS": str(max_attempts),
    }
    return load_config(env, dry_run=dry_run)


def _pipeline(config, extractor: FakeFieldExtractor, progress=None) -> ReceiptPipeline:
    return ReceiptPipeline(
        config=config,
        field_extractor=extractor,
        ledger=Ledger(config.ledger_path),
        failures=FailureStore(config.failures_path),
        field_cache=FieldCache(config.field_cache_dir),
        journal=Journal(config.journal_path),
        planner=PlacementPlanner(config.dest_dir),
        progress=progress or RecordingProgress(),
    )


def _put_file(directory: Path, name: str, content: bytes) -> Path:
    path = directory / name
    path.write_bytes(content)
    old = time.time() - 600
    os.utime(path, (old, old))
    path.touch()
    os.utime(path, (old, old))
    return path


def test_dry_run_caches_fields_without_moving_or_writing_operational_state(tmp_path: Path):
    config = _config(tmp_path, dry_run=True)
    source = _put_file(config.inbox_dir, "receipt.txt", b"receipt 1200")
    pipeline = _pipeline(config, FakeFieldExtractor(result=FIELDS))

    reports = pipeline.process_inbox()

    assert [r.status for r in reports] == [ReportStatus.PLANNED]
    assert reports[0].destination == config.dest_dir / "2026" / "20261228_領収書_テスト商店_1.txt"
    assert source.exists()
    assert not config.ledger_path.exists()
    assert not config.journal_path.exists()
    assert not config.failures_path.exists()
    cache_dir = config.field_cache_dir
    cached_files = list(cache_dir.iterdir())
    assert [p.name for p in cached_files] == ["eb1a2132bc5384a44c89e02f2c7bb270.json"]
    assert json.loads(cached_files[0].read_text(encoding="utf-8")) == {
        "kind": "receipt",
        "date": "2026-12-28",
        "store": "テスト商店",
        "amount": 1200,
    }


def test_apply_moves_and_records_ledger(tmp_path: Path):
    config = _config(tmp_path, dry_run=False)
    source = _put_file(config.inbox_dir, "receipt.txt", b"receipt 1200")
    pipeline = _pipeline(config, FakeFieldExtractor(result=FIELDS))

    reports = pipeline.process_inbox()

    destination = config.dest_dir / "2026" / "20261228_領収書_テスト商店_1.txt"
    assert reports[0].status == ReportStatus.PLACED
    assert destination.exists()
    assert not source.exists()
    entries = Ledger(config.ledger_path).entries()
    assert entries[0]["store"] == "テスト商店"
    assert entries[0]["amount"] == 1200
    assert entries[0]["source_filename"] == "receipt.txt"
    assert entries[0]["dest_path"] == "2026/20261228_領収書_テスト商店_1.txt"
    assert len(entries[0]["md5"]) == 32
    assert config.journal_path.exists()


def test_apply_reuses_dry_run_fields_but_replans_destination(tmp_path: Path):
    dry_config = _config(tmp_path, dry_run=True)
    source = _put_file(dry_config.inbox_dir, "receipt.txt", b"receipt 1200")
    dry_extractor = FakeFieldExtractor(result=FIELDS)
    dry_report = _pipeline(dry_config, dry_extractor).process_inbox()[0]
    assert dry_report.status == ReportStatus.PLANNED

    # Destination may change between dry-run and apply; only extracted fields are cached.
    dry_report.destination.parent.mkdir(parents=True)
    dry_report.destination.write_bytes(b"another file")
    apply_config = _config(tmp_path, dry_run=False)
    apply_extractor = FakeFieldExtractor(result=FIELDS)

    report = _pipeline(apply_config, apply_extractor).process_inbox()[0]

    assert report.status == ReportStatus.PLACED
    assert report.used_cached_fields
    assert apply_extractor.calls == 0
    assert report.destination.name == "20261228_領収書_テスト商店_2.txt"
    assert report.destination.exists()
    assert not source.exists()
    assert not list(apply_config.field_cache_dir.glob("*.json"))


def test_apply_is_idempotent_for_same_md5(tmp_path: Path):
    config = _config(tmp_path, dry_run=False)
    _put_file(config.inbox_dir, "receipt.txt", b"same content")
    pipeline = _pipeline(config, FakeFieldExtractor(result=FIELDS))
    pipeline.process_inbox()

    _put_file(config.inbox_dir, "receipt-again.txt", b"same content")
    extractor = FakeFieldExtractor(result=FIELDS)
    reports = _pipeline(config, extractor).process_inbox()

    assert [r.status for r in reports] == [ReportStatus.SKIPPED_PROCESSED]
    assert extractor.calls == 0
    assert len(Ledger(config.ledger_path).entries()) == 1


def test_apply_increments_index_for_same_day_same_store(tmp_path: Path):
    config = _config(tmp_path, dry_run=False)
    _put_file(config.inbox_dir, "a.txt", b"content a")
    _pipeline(config, FakeFieldExtractor(result=FIELDS)).process_inbox()
    _put_file(config.inbox_dir, "b.txt", b"content b")

    reports = _pipeline(config, FakeFieldExtractor(result=FIELDS)).process_inbox()
    assert reports[0].destination.name == "20261228_領収書_テスト商店_2.txt"


def test_too_new_file_is_skipped(tmp_path: Path):
    config = _config(tmp_path)
    path = config.inbox_dir / "fresh.txt"
    path.write_text("fresh", encoding="utf-8")
    extractor = FakeFieldExtractor(result=FIELDS)

    reports = _pipeline(config, extractor).process_inbox()
    assert [r.status for r in reports] == [ReportStatus.SKIPPED_TOO_NEW]
    assert extractor.calls == 0


def test_image_goes_to_review(tmp_path: Path):
    config = _config(tmp_path, dry_run=False)
    _put_file(config.inbox_dir, "photo.png", b"\x89PNG\r\n\x1a\n")
    extractor = FakeFieldExtractor(result=FIELDS)

    reports = _pipeline(config, extractor).process_inbox()
    assert reports[0].status == ReportStatus.MOVED_TO_REVIEW
    assert (config.review_dir / "photo.png").exists()
    assert extractor.calls == 0


def test_empty_pdf_text_layer_goes_to_review(tmp_path: Path):
    config = _config(tmp_path, dry_run=True)
    # 拡張子だけ PDF で中身が壊れているケース
    _put_file(config.inbox_dir, "broken.pdf", b"%PDF-1.4 broken")
    reports = _pipeline(config, FakeFieldExtractor(result=FIELDS)).process_inbox()
    assert reports[0].status == ReportStatus.NEEDS_REVIEW
    assert "PDF" in (reports[0].reason or "")


def test_invalid_fields_go_to_review(tmp_path: Path):
    config = _config(tmp_path)
    _put_file(config.inbox_dir, "receipt.txt", b"receipt")
    extractor = FakeFieldExtractor(error=FieldExtractionError("日付なし"))
    reports = _pipeline(config, extractor).process_inbox()
    assert reports[0].status == ReportStatus.NEEDS_REVIEW


def test_credit_card_statement_is_placed_with_kind_label(tmp_path: Path):
    config = _config(tmp_path, dry_run=True)
    _put_file(config.inbox_dir, "statement.txt", b"credit card statement")
    fields = ReceiptFields(
        date=date(2026, 12, 28),
        store="テストカード",
        amount=50000,
        kind=DocumentKind.CREDIT_CARD_STATEMENT,
    )
    reports = _pipeline(config, FakeFieldExtractor(result=fields)).process_inbox()
    assert reports[0].status == ReportStatus.PLANNED
    assert reports[0].destination.name == "20261228_クレジットカード明細_テストカード_1.txt"


def test_statement_is_placed_with_kind_label(tmp_path: Path):
    config = _config(tmp_path, dry_run=True)
    _put_file(config.inbox_dir, "statement.txt", b"bank statement")
    fields = ReceiptFields(
        date=date(2026, 12, 28),
        store="テスト銀行",
        amount=120000,
        kind=DocumentKind.STATEMENT,
    )
    reports = _pipeline(config, FakeFieldExtractor(result=fields)).process_inbox()
    assert reports[0].status == ReportStatus.PLANNED
    assert reports[0].destination.name == "20261228_明細書_テスト銀行_1.txt"


def test_non_target_document_goes_to_review(tmp_path: Path):
    config = _config(tmp_path, dry_run=False)
    _put_file(config.inbox_dir, "other.txt", b"just a memo")
    extractor = FakeFieldExtractor(error=NonTargetDocument("領収書・クレジットカード明細以外の書類です"))
    reports = _pipeline(config, extractor).process_inbox()
    assert reports[0].status == ReportStatus.MOVED_TO_REVIEW
    assert (config.review_dir / "other.txt").exists()


def test_llm_unavailable_defers_then_goes_to_review(tmp_path: Path):
    config = _config(tmp_path, dry_run=False, max_attempts=2)
    source = _put_file(config.inbox_dir, "receipt.txt", b"receipt")
    extractor = FakeFieldExtractor(error=LlmUnavailable("接続不可"))

    first = _pipeline(config, extractor).process_inbox()
    assert first[0].status == ReportStatus.DEFERRED
    assert source.exists()
    assert json.loads(config.failures_path.read_text())[list(json.loads(config.failures_path.read_text()))[0]] == 1

    second = _pipeline(config, extractor).process_inbox()
    assert second[0].status == ReportStatus.MOVED_TO_REVIEW
    assert (config.review_dir / "receipt.txt").exists()
    assert json.loads(config.failures_path.read_text()) == {}


def test_dry_run_does_not_increment_failure_count(tmp_path: Path):
    config = _config(tmp_path, dry_run=True, max_attempts=2)
    _put_file(config.inbox_dir, "receipt.txt", b"receipt")
    extractor = FakeFieldExtractor(error=LlmUnavailable("接続不可"))

    first = _pipeline(config, extractor).process_inbox()
    assert first[0].status == ReportStatus.DEFERRED
    assert not config.failures_path.exists()

    second = _pipeline(config, extractor).process_inbox()
    assert second[0].status == ReportStatus.DEFERRED
    assert "試行1/2" in (second[0].reason or "")
    assert not config.failures_path.exists()


def test_dry_run_predicts_review_at_max_attempts(tmp_path: Path):
    config = _config(tmp_path, dry_run=True, max_attempts=1)
    _put_file(config.inbox_dir, "receipt.txt", b"receipt")
    extractor = FakeFieldExtractor(error=LlmUnavailable("接続不可"))

    reports = _pipeline(config, extractor).process_inbox()
    assert reports[0].status == ReportStatus.NEEDS_REVIEW
    assert not config.failures_path.exists()


def test_collision_in_review_uses_unique_name(tmp_path: Path):
    config = _config(tmp_path, dry_run=False)
    config.review_dir.mkdir(parents=True)
    (config.review_dir / "photo.png").write_bytes(b"existing")
    _put_file(config.inbox_dir, "photo.png", b"\x89PNG\r\n\x1a\n")

    reports = _pipeline(config, FakeFieldExtractor(result=FIELDS)).process_inbox()
    assert reports[0].destination.name == "photo.1.png"


def test_progress_reports_each_pipeline_step(tmp_path: Path):
    config = _config(tmp_path, dry_run=True)
    _put_file(config.inbox_dir, "receipt.txt", b"receipt 1200")
    progress = RecordingProgress()

    _pipeline(config, FakeFieldExtractor(result=FIELDS), progress=progress).process_inbox()

    messages = progress.messages
    assert any("inbox をスキャン中" in m for m in messages)
    assert any("[1/1] receipt.txt" in m for m in messages)
    assert any("md5 を計算中" in m for m in messages)
    assert any("MIME: text/plain" in m for m in messages)
    assert any("テキスト抽出中" in m for m in messages)
    assert any("strata に項目抽出を依頼中" in m for m in messages)
    assert any("項目抽出完了" in m for m in messages)
    assert any("配置先:" in m for m in messages)
    stages = ["md5 を計算中", "MIME:", "テキスト抽出中", "strata に項目抽出を依頼中", "配置先:"]
    positions = [next(i for i, m in enumerate(messages) if stage in m) for stage in stages]
    assert positions == sorted(positions)


def test_progress_reports_cache_reuse_and_apply_move(tmp_path: Path):
    dry_config = _config(tmp_path, dry_run=True)
    _put_file(dry_config.inbox_dir, "receipt.txt", b"receipt 1200")
    _pipeline(dry_config, FakeFieldExtractor(result=FIELDS)).process_inbox()

    apply_config = _config(tmp_path, dry_run=False)
    progress = RecordingProgress()
    _pipeline(apply_config, FakeFieldExtractor(result=FIELDS), progress=progress).process_inbox()

    messages = progress.messages
    assert any("抽出項目キャッシュを再利用" in m for m in messages)
    assert any("ファイルを配置先へ移動中" in m for m in messages)
    assert any("配置と台帳への記録が完了" in m for m in messages)
