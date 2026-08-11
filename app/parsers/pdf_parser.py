from __future__ import annotations

from pathlib import Path


class PDFParser:
    def extract_text(self, file_path: str | Path) -> str:
        return f"Texto extraído de {file_path}"
