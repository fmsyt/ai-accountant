"""PDF のテキスト層抽出（OCR は行わない）。"""

from __future__ import annotations

from pathlib import Path

from ai_accountant.models import ExtractedText
from pypdf import PdfReader
from pypdf.errors import PdfReadError


class PdfTextExtractor:
    name = "pdf-text"

    def extract(self, path: Path) -> ExtractedText:
        try:
            reader = PdfReader(str(path))
            if reader.is_encrypted:
                return ExtractedText.failure("PDFが暗号化されています")
            chunks = [(page.extract_text() or "") for page in reader.pages]
        except PdfReadError as exc:
            return ExtractedText.failure(f"PDFを読み込めません: {exc}")
        except Exception as exc:  # noqa: BLE001 - 破損PDFの想定外例外を要確認へ回す
            return ExtractedText.failure(f"PDFの読み込みに失敗: {exc}")

        text = "\n".join(chunk.strip() for chunk in chunks if chunk.strip()).strip()
        if not text:
            return ExtractedText.failure("テキスト層が空です（OCRは未対応）")
        return ExtractedText.success(text)
