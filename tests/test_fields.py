from datetime import date

import pytest

from ai_accountant.llm.fields import (
    FieldExtractionError,
    NonTargetDocument,
    parse_amount,
    parse_date,
    parse_fields_json,
    parse_kind,
)
from ai_accountant.models import DocumentKind


def test_parse_fields_json_plain():
    fields = parse_fields_json(
        '{"kind":"receipt","date":"2026-12-28","store":"テスト商店","amount":1200}'
    )
    assert fields == type(fields)(
        date=date(2026, 12, 28),
        store="テスト商店",
        amount=1200,
        kind=DocumentKind.RECEIPT,
    )


def test_parse_fields_json_with_code_fence_and_japanese_date():
    content = (
        '```json\n{"kind":"credit_card_statement","date":"2026年12月28日",'
        '"store":"テストカード","amount":"¥1,200"}\n```'
    )
    fields = parse_fields_json(content)
    assert fields.date == date(2026, 12, 28)
    assert fields.amount == 1200
    assert fields.kind is DocumentKind.CREDIT_CARD_STATEMENT


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        '{"kind":"receipt","date":"2026-02-30","store":"店","amount":1}',
        '{"kind":"receipt","date":"2026-01-01","store":"","amount":1}',
        '{"kind":"receipt","date":"2026-01-01","store":"店","amount":-1}',
        '{"kind":"receipt","date":"2026-01-01","store":"店","amount":null}',
        '{"kind":"receipt","date":null,"store":"店","amount":1}',
        '{"date":"2026-01-01","store":"店","amount":1}',
        '{"kind":"unknown","date":"2026-01-01","store":"店","amount":1}',
    ],
)
def test_parse_fields_json_rejects_invalid(content):
    with pytest.raises(FieldExtractionError):
        parse_fields_json(content)


def test_parse_fields_json_raises_non_target_for_other():
    content = '{"kind":"other","date":null,"store":null,"amount":null}'
    with pytest.raises(NonTargetDocument):
        parse_fields_json(content)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("receipt", DocumentKind.RECEIPT),
        ("領収書", DocumentKind.RECEIPT),
        ("credit_card_statement", DocumentKind.CREDIT_CARD_STATEMENT),
        ("credit card statement", DocumentKind.CREDIT_CARD_STATEMENT),
        ("クレジットカード明細", DocumentKind.CREDIT_CARD_STATEMENT),
        ("statement", DocumentKind.STATEMENT),
        ("普通の明細書", DocumentKind.STATEMENT),
        ("明細書", DocumentKind.STATEMENT),
        ("other", DocumentKind.OTHER),
    ],
)
def test_parse_kind_aliases(raw, expected):
    assert parse_kind(raw) is expected


def test_parse_date_supports_slashes():
    assert parse_date("2026/1/5") == date(2026, 1, 5)


def test_parse_amount_variants():
    assert parse_amount(1000) == 1000
    assert parse_amount(1000.0) == 1000
    assert parse_amount("１，０００円") == 1000
    assert parse_amount("¥1,200") == 1200
    with pytest.raises(FieldExtractionError):
        parse_amount(True)
