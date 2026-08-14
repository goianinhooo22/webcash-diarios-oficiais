from __future__ import annotations

from pathlib import Path
from typing import Any
import hashlib

import pymupdf


def extract_pages_and_hash(pdf_bytes: bytes) -> tuple[list[dict[str, Any]], str]:
    """Picklable worker entry point used by ProcessPoolExecutor on Windows."""
    pages = PDFParser().extract_pages(pdf_bytes)
    return pages, hashlib.sha256(pdf_bytes).hexdigest()


class PDFParser:
    def extract_pages(self, source: str | Path | bytes) -> list[dict[str, Any]]:
        if isinstance(source, bytes):
            document = pymupdf.open(stream=source, filetype="pdf")
        else:
            document = pymupdf.open(str(source))

        try:
            pages: list[dict[str, Any]] = []
            for index, page in enumerate(document, start=1):
                text = page.get_text("text") or ""
                pages.append({"page": index, "text": text})
            return pages
        finally:
            document.close()

    def extract_text(self, source: str | Path | bytes) -> str:
        return "\n\n".join(page["text"] for page in self.extract_pages(source)).strip()

    def requires_ocr(self, source: str | Path | bytes) -> bool:
        return not any(page["text"].strip() for page in self.extract_pages(source))
