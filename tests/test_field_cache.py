from datetime import date
from pathlib import Path

import pytest

from ai_accountant.field_cache import FieldCache
from ai_accountant.models import DocumentKind, ReceiptFields

MD5 = "d41d8cd98f00b204e9800998ecf8427e"
FIELDS = ReceiptFields(date=date(2026, 12, 28), store="テスト商店", amount=1200)


def test_put_stores_one_json_file_named_by_md5(tmp_path: Path):
    cache = FieldCache(tmp_path / "field_cache")
    cache.put(MD5, FIELDS)

    path = tmp_path / "field_cache" / f"{MD5}.json"
    assert path.exists()
    assert [p.name for p in path.parent.iterdir()] == [f"{MD5}.json"]
    assert cache.get(MD5) == FIELDS


def test_remove_deletes_only_target_file(tmp_path: Path):
    cache = FieldCache(tmp_path / "field_cache")
    other_md5 = "0" * 32
    cache.put(MD5, FIELDS)
    cache.put(other_md5, FIELDS)

    cache.remove(MD5)

    assert cache.get(MD5) is None
    assert cache.get(other_md5) == FIELDS


def test_get_returns_none_for_broken_content(tmp_path: Path):
    cache = FieldCache(tmp_path)
    path = tmp_path / f"{MD5}.json"
    path.write_text('{"date":"bad","store":"","amount":"x"}', encoding="utf-8")
    assert cache.get(MD5) is None


def test_get_returns_none_without_kind(tmp_path: Path):
    cache = FieldCache(tmp_path)
    path = tmp_path / f"{MD5}.json"
    path.write_text('{"date":"2026-12-28","store":"店","amount":1200}', encoding="utf-8")
    assert cache.get(MD5) is None


def test_round_trips_document_kind(tmp_path: Path):
    cache = FieldCache(tmp_path)
    fields = ReceiptFields(
        date=date(2026, 12, 28),
        store="テストカード",
        amount=50000,
        kind=DocumentKind.CREDIT_CARD_STATEMENT,
    )
    cache.put(MD5, fields)
    assert cache.get(MD5) == fields


def test_rejects_non_md5_names(tmp_path: Path):
    cache = FieldCache(tmp_path)
    with pytest.raises(ValueError):
        cache.get("../escape")
