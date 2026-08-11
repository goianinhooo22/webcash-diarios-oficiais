from __future__ import annotations

from html.parser import HTMLParser


class SimpleHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_table = False
        self._current_row: list[str] = []
        self.rows: list[list[str]] = []
        self._current_tag: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._in_table = True
        if tag in {"tr", "td", "th"}:
            self._current_tag = tag
            self._current_row.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag == "tr" and self._current_row:
            self.rows.append(self._current_row)
            self._current_row = []
        if tag == "table":
            self._in_table = False
        if tag in {"tr", "td", "th"}:
            self._current_tag = None

    def handle_data(self, data: str) -> None:
        if self._current_tag and self._current_row:
            self._current_row[-1] += data.strip()
