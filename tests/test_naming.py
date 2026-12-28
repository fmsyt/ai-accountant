from datetime import date
from pathlib import Path

from ai_accountant.models import DocumentKind, ReceiptFields
from ai_accountant.naming import (
    base_stem,
    destination_for,
    extension_for,
    sanitize_store_name,
    unique_path_in,
)


def test_sanitize_store_name_removes_unsafe_characters():
    assert sanitize_store_name("../東京/居酒屋 太郎:1号店") == "東京居酒屋_太郎1号店"
    assert sanitize_store_name('a\\b/c:d*e?f"g<h>i|j') == "abcdefghij"
    assert sanitize_store_name("   ") == "不明"


def test_sanitize_store_name_truncates_and_normalizes():
    assert sanitize_store_name("カフェ　ＡＢＣ") == "カフェ_ABC"
    long_name = "あ" * 100
    assert len(sanitize_store_name(long_name, max_length=10)) == 10


def test_destination_uses_year_and_increments_index(tmp_path: Path):
    fields = ReceiptFields(date=date(2026, 12, 28), store="テスト商店", amount=1200)
    first = destination_for(tmp_path, fields, ".pdf")
    assert first == tmp_path / "2026" / "20261228_領収書_テスト商店_1.pdf"

    first.parent.mkdir(parents=True)
    first.write_bytes(b"x")
    second = destination_for(tmp_path, fields, ".pdf")
    assert second == tmp_path / "2026" / "20261228_領収書_テスト商店_2.pdf"

    reserved = {second}
    third = destination_for(tmp_path, fields, ".pdf", reserved=reserved)
    assert third == tmp_path / "2026" / "20261228_領収書_テスト商店_3.pdf"


def test_extension_falls_back_to_mime(tmp_path: Path):
    assert extension_for(tmp_path / "receipt.PDF", "application/pdf") == ".pdf"
    assert extension_for(tmp_path / "plain", "text/plain") == ".txt"
    assert extension_for(tmp_path / "weird", "application/octet-stream") == ".bin"


def test_unique_path_in_adds_suffix(tmp_path: Path):
    (tmp_path / "a.txt").write_text("x")
    assert unique_path_in(tmp_path, "a.txt").name == "a.1.txt"
    assert unique_path_in(tmp_path, "b.txt").name == "b.txt"


def test_base_stem_has_no_amount():
    fields = ReceiptFields(date=date(2026, 1, 2), store="店", amount=9999)
    assert base_stem(fields) == "20260102_領収書_店"


def test_base_stem_uses_document_kind_label():
    fields = ReceiptFields(
        date=date(2026, 1, 2),
        store="テストカード",
        amount=9999,
        kind=DocumentKind.CREDIT_CARD_STATEMENT,
    )
    assert base_stem(fields) == "20260102_クレジットカード明細_テストカード"


def test_base_stem_uses_statement_label():
    fields = ReceiptFields(
        date=date(2026, 1, 2),
        store="テスト銀行",
        amount=9999,
        kind=DocumentKind.STATEMENT,
    )
    assert base_stem(fields) == "20260102_明細書_テスト銀行"
