"""strata に日付・店名・金額の抽出だけを依頼し、JSON を検証する。"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from typing import Any, Protocol

from ai_accountant.llm.client import ChatClient
from ai_accountant.models import DocumentKind, ReceiptFields

SYSTEM_PROMPT = """\
あなたは領収書・レシート・明細書から情報を抽出するアシスタントです。
入力テキストに書かれている内容だけを根拠に、次の4項目を JSON オブジェクトで返してください。
キーは kind, date, store, amount の4つだけにしてください。
- kind: 書類の種類。receipt（領収書・レシート）、credit_card_statement（クレジットカード明細）、
  statement（クレジットカード以外の普通の明細書。銀行口座明細、利用明細、公共料金の明細など）、
  other（それ以外）のいずれか
- date: 領収日付を YYYY-MM-DD 形式で
  - credit_card_statement の場合は明細の締め日または発行日
  - statement の場合は明細の発行日または対象期間の末日
- store: 店名（文字列）
  - credit_card_statement の場合はカード会社名
  - statement の場合は明細の発行元（銀行名・事業者名など）
- amount: 合計金額（円、整数。記号やカンマは付けない）
  - credit_card_statement の場合は合計請求金額
  - statement の場合は明細で代表的な合計金額（請求額・利用額など）
- other の場合は date, store, amount を null にしてよい
判断できない項目は null にしてください。説明文は付けず JSON だけを出力してください。
"""

MAX_TEXT_LENGTH = 12000
MAX_AMOUNT = 1_000_000_000
_JSON_BLOCK = re.compile(r"\{.*\}", re.DOTALL)
_DATE_PATTERNS = (
    re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})"),
    re.compile(r"(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日"),
)


class FieldExtractionError(ValueError):
    """LLM 応答を領収書項目として解釈できなかったとき（要確認行き）。"""


class NonTargetDocument(ValueError):
    """領収書・クレジットカード明細以外の書類と判定されたとき（要確認行き）。"""


class ReceiptFieldExtractor(Protocol):
    def extract(self, text: str) -> ReceiptFields: ...


def build_user_prompt(text: str) -> str:
    clipped = text[:MAX_TEXT_LENGTH]
    return f"次のテキストから領収書の項目を抽出してください。\n\n---\n{clipped}\n---"


_KIND_ALIASES = {
    "receipt": DocumentKind.RECEIPT,
    "領収書": DocumentKind.RECEIPT,
    "レシート": DocumentKind.RECEIPT,
    "credit_card_statement": DocumentKind.CREDIT_CARD_STATEMENT,
    "creditcardstatement": DocumentKind.CREDIT_CARD_STATEMENT,
    "credit_card": DocumentKind.CREDIT_CARD_STATEMENT,
    "card_statement": DocumentKind.CREDIT_CARD_STATEMENT,
    "クレジットカード明細": DocumentKind.CREDIT_CARD_STATEMENT,
    "クレジットカード明細書": DocumentKind.CREDIT_CARD_STATEMENT,
    "カード明細": DocumentKind.CREDIT_CARD_STATEMENT,
    "statement": DocumentKind.STATEMENT,
    "bank_statement": DocumentKind.STATEMENT,
    "明細書": DocumentKind.STATEMENT,
    "普通の明細書": DocumentKind.STATEMENT,
    "利用明細": DocumentKind.STATEMENT,
    "other": DocumentKind.OTHER,
    "その他": DocumentKind.OTHER,
    "対象外": DocumentKind.OTHER,
}


def parse_kind(value: Any) -> DocumentKind:
    if not isinstance(value, str):
        raise FieldExtractionError("書類の種類が文字列ではありません")
    normalized = re.sub(r"[\s\-]+", "_", value.strip().lower()).strip("_")
    aliases = normalized.replace("_", "")
    kind = _KIND_ALIASES.get(normalized) or _KIND_ALIASES.get(aliases)
    if kind is None:
        raise FieldExtractionError(f"書類の種類を解釈できません: {value!r}")
    return kind


def parse_date(value: Any) -> date:
    if not isinstance(value, str):
        raise FieldExtractionError("日付が文字列ではありません")
    text = value.strip()
    for pattern in _DATE_PATTERNS:
        match = pattern.search(text)
        if match:
            year, month, day = (int(part) for part in match.groups())
            try:
                parsed = date(year, month, day)
            except ValueError as exc:
                raise FieldExtractionError(f"日付が不正です: {value!r}") from exc
            if not 1900 <= parsed.year <= 2100:
                raise FieldExtractionError(f"日付が範囲外です: {value!r}")
            return parsed
    raise FieldExtractionError(f"日付を解釈できません: {value!r}")


def parse_amount(value: Any) -> int:
    if isinstance(value, bool):
        raise FieldExtractionError("金額が不正です")
    if isinstance(value, int):
        amount = value
    elif isinstance(value, float) and value.is_integer():
        amount = int(value)
    elif isinstance(value, str):
        normalized = unicodedata.normalize("NFKC", value)
        cleaned = re.sub(r"[¥,，\s円]", "", normalized)
        if not re.fullmatch(r"-?\d+", cleaned):
            raise FieldExtractionError(f"金額を解釈できません: {value!r}")
        amount = int(cleaned)
    else:
        raise FieldExtractionError("金額が不正です")
    if amount < 0 or amount > MAX_AMOUNT:
        raise FieldExtractionError(f"金額が範囲外です: {amount}")
    return amount


def parse_store(value: Any) -> str:
    if not isinstance(value, str):
        raise FieldExtractionError("店名が文字列ではありません")
    store = value.strip()
    if not store:
        raise FieldExtractionError("店名が空です")
    if len(store) > 200:
        raise FieldExtractionError("店名が長すぎます")
    return store


def parse_fields_json(content: str) -> ReceiptFields:
    match = _JSON_BLOCK.search(content)
    if not match:
        raise FieldExtractionError("LLM の応答に JSON が含まれていません")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise FieldExtractionError(f"LLM の応答を JSON として解釈できません: {exc}") from exc
    if not isinstance(data, dict):
        raise FieldExtractionError("LLM の応答が JSON オブジェクトではありません")
    kind = parse_kind(data.get("kind"))
    if kind is DocumentKind.OTHER:
        raise NonTargetDocument("領収書・クレジットカード明細以外の書類です")
    return ReceiptFields(
        date=parse_date(data.get("date")),
        store=parse_store(data.get("store")),
        amount=parse_amount(data.get("amount")),
        kind=kind,
    )


class StrataFieldExtractor:
    """strata クライアントとパーサを組み合わせた抽出工程。"""

    def __init__(self, client: ChatClient) -> None:
        self._client = client

    def extract(self, text: str) -> ReceiptFields:
        content = self._client.complete(SYSTEM_PROMPT, build_user_prompt(text))
        return parse_fields_json(content)
