from pathlib import Path

from ai_accountant.mime import Route, detect_mime, route_mime


def test_detect_pdf_by_signature(tmp_path: Path):
    path = tmp_path / "no-extension"
    path.write_bytes(b"%PDF-1.4\n...")
    assert detect_mime(path) == "application/pdf"


def test_detect_image_by_signature(tmp_path: Path):
    path = tmp_path / "photo.txt"
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
    assert detect_mime(path) == "image/png"


def test_detect_falls_back_to_extension(tmp_path: Path):
    path = tmp_path / "note.txt"
    path.write_text("hello", encoding="utf-8")
    assert detect_mime(path) == "text/plain"


def test_route_mime():
    assert route_mime("application/pdf") is Route.PDF
    assert route_mime("text/plain") is Route.PLAIN_TEXT
    assert route_mime("text/html") is Route.HTML
    assert route_mime("image/jpeg") is Route.IMAGE
    assert route_mime("application/zip") is Route.UNSUPPORTED
