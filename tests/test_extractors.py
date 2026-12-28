from pathlib import Path

from ai_accountant.extractors.registry import select_extractor


def _simple_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    ).encode()
    return bytes(out)


def test_pdf_extractor_reads_text_layer(tmp_path: Path):
    path = tmp_path / "receipt.pdf"
    path.write_bytes(_simple_pdf("Total 1200"))
    result = select_extractor("application/pdf").extract(path)
    assert result.ok
    assert "Total 1200" in (result.text or "")


def test_pdf_extractor_reports_empty_text_layer(tmp_path: Path):
    path = tmp_path / "empty.pdf"
    path.write_bytes(_simple_pdf(""))
    result = select_extractor("application/pdf").extract(path)
    assert not result.ok
    assert "テキスト層" in (result.reason or "")


def test_plain_text_extractor(tmp_path: Path):
    path = tmp_path / "note.txt"
    path.write_text("レシート 100円", encoding="utf-8")
    result = select_extractor("text/plain").extract(path)
    assert result.ok and result.text == "レシート 100円"


def test_html_extractor_skips_script(tmp_path: Path):
    path = tmp_path / "note.html"
    path.write_text("<html><body><script>bad()</script><p>店名 2026-01-01</p></body></html>")
    result = select_extractor("text/html").extract(path)
    assert result.ok
    assert "bad()" not in (result.text or "")
    assert "店名" in (result.text or "")


def test_image_extractor_is_placeholder(tmp_path: Path):
    path = tmp_path / "photo.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n")
    result = select_extractor("image/png").extract(path)
    assert not result.ok
    assert "未対応" in (result.reason or "")


def test_unsupported_extractor(tmp_path: Path):
    path = tmp_path / "data.zip"
    path.write_bytes(b"PK\x03\x04")
    result = select_extractor("application/zip").extract(path)
    assert not result.ok
    assert "application/zip" in (result.reason or "")
