from __future__ import annotations


class TextParser:
    def normalize(self, text: str) -> str:
        return " ".join(text.split())
