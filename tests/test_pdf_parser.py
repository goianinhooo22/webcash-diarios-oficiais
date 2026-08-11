import fitz

from app.parsers.pdf_parser import PDFParser


def _build_test_pdf() -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Joao Antonio da Silva - aposentadoria concedida")
    pdf_bytes = document.tobytes()
    document.close()
    return pdf_bytes


def test_pdf_parser_extracts_text_by_page() -> None:
    parser = PDFParser()
    pages = parser.extract_pages(_build_test_pdf())

    assert len(pages) == 1
    assert pages[0]["page"] == 1
    assert "Joao Antonio da Silva" in pages[0]["text"]
    assert parser.requires_ocr(_build_test_pdf()) is False
