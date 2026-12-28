from datetime import date

import pytest

from ai_accountant.llm.fields import (
    FieldExtractionError,
    parse_amount,
    parse_date,
    parse_fields_json,
)


def test_parse_fields_json_plain():
    fields = parse_fields_json('{"date":"2026-12-28","store":"テスト商店","amount":1200}')
    assert fields == type(fields)(date=date(2026, 12, 28), store="テスト商店", amount=1200)


def test_parse_fields_json_with_code_fence_and_japanese_date():
    content = '```json\n{"date":"2026年12月28日","store":"店","amount":"¥1,200"}\n```'
    fields = parse_fields_json(content)
    assert fields.date == date(2026, 12, 28)
    assert fields.amount == 1200


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        '{"date":"2026-02-30","store":"店","amount":1}',
        '{"date":"2026-01-01","store":"","amount":1}',
        '{"date":"2026-01-01","store":"店","amount":-1}',
        '{"date":"2026-01-01","store":"店","amount":null}',
        '{"date":null,"store":"店","amount":1}',
    ],
)
def test_parse_fields_json_rejects_invalid(content):
    with pytest.raises(FieldExtractionError):
        parse_fields_json(content)


def test_parse_date_supports_slashes():
    assert parse_date("2026/1/5") == date(2026, 1, 5)


def test_parse_amount_variants():
    assert parse_amount(1000) == 1000
    assert parse_amount(1000.0) == 1000
    assert parse_amount("１，０００円") == 1000
    assert parse_amount("¥1,200") == 1200
    with pytest.raises(FieldExtractionError):
        parse_amount(True)
