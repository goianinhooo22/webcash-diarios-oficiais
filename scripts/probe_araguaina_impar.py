from __future__ import annotations

import json
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import settings
from app.core.tls import configure_system_trust_store


BASE_URL = "https://impar.araguaina.to.gov.br/"
USER_AGENT = "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"
TARGETS = (
    (
        "ATOS_APOSENTADORIA_PENSAO",
        "https://impar.araguaina.to.gov.br/modulos/ato_aposentadoria_pensao/home.ajax.php",
    ),
    (
        "BENEFICIOS_CONCEDIDOS",
        "https://impar.araguaina.to.gov.br/modulos/beneficio_concedido/home.ajax.php",
    ),
)
YEARS = tuple(str(year) for year in range(2026, 2019, -1))


class TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._in_row = False
        self._in_cell = False
        self._cell_parts: list[str] = []
        self._cell_links: list[str] = []
        self._row_cells: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "tr":
            self._in_row = True
            self._row_cells = []
        elif tag in {"td", "th"} and self._in_row:
            self._in_cell = True
            self._cell_parts = []
            self._cell_links = []
        elif tag == "a" and self._in_cell:
            href = dict(attrs).get("href")
            if href:
                self._cell_links.append(urljoin(BASE_URL, href))

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"td", "th"} and self._in_row and self._in_cell:
            text = " ".join("".join(self._cell_parts).split())
            links = list(dict.fromkeys(self._cell_links))
            if links:
                link_text = ", ".join(links)
                text = f"{text} [LINK: {link_text}]" if text else f"[LINK: {link_text}]"
            self._row_cells.append(text)
            self._cell_parts = []
            self._cell_links = []
            self._in_cell = False
        elif tag == "tr" and self._in_row:
            if any(cell for cell in self._row_cells):
                self.rows.append(self._row_cells[:])
            self._in_row = False
            self._in_cell = False
            self._row_cells = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell_parts.append(data)


def _validate_impar_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in {
        "impar.araguaina.to.gov.br",
        "www.impar.araguaina.to.gov.br",
    }:
        raise ValueError(f"URL fora do host oficial do IMPAR: {url}")
    return url


def _post_table(url: str, year: str) -> str:
    pesquisa = {
        "pesquisa": "",
        "ano": year,
        "mes": "",
    }
    response = requests.post(
        _validate_impar_url(url),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
        },
        data={"pesquisa": json.dumps(pesquisa, ensure_ascii=False)},
        timeout=max(settings.adapter_timeout_seconds, 30),
    )
    response.raise_for_status()
    return response.text


def _is_header_row(row: list[str]) -> bool:
    normalized = [cell.casefold().strip() for cell in row]
    return bool(normalized) and normalized[0] in {"mês", "mes"}


def _is_empty_message_row(row: list[str]) -> bool:
    text = " ".join(row).casefold()
    return "nenhum registro encontrado" in text


def _data_rows(rows: list[list[str]]) -> list[list[str]]:
    return [
        row
        for row in rows
        if not _is_header_row(row) and not _is_empty_message_row(row)
    ]


def main() -> int:
    configure_system_trust_store()
    total_data_rows = 0

    for label, endpoint in TARGETS:
        print(f"SOURCE_BEGIN: {label}")
        print(f"ENDPOINT: {endpoint}")
        source_has_rows = False

        for year in YEARS:
            print(f"YEAR: {year}")
            try:
                html = _post_table(endpoint, year)
            except Exception as exc:
                print(f"REQUEST_ERROR: {type(exc).__name__}: {exc}")
                continue

            print(f"HTML_BYTES: {len(html.encode('utf-8'))}")
            parser = TableParser()
            parser.feed(html)
            data_rows = _data_rows(parser.rows)
            print(f"PARSED_ROWS: {len(parser.rows)}")
            print(f"DATA_ROWS: {len(data_rows)}")

            for index, row in enumerate(data_rows[:25], start=1):
                print(f"DATA_ROW_{index}: " + " | ".join(row))

            if data_rows:
                source_has_rows = True
                total_data_rows += len(data_rows)
                print(f"FIRST_YEAR_WITH_DATA: {year}")
                break

        print(f"SOURCE_HAS_DATA_ROWS: {source_has_rows}")
        print("SOURCE_END")

    if total_data_rows == 0:
        print("RESULT: NO_REAL_TABLE_ROWS_FOUND_2020_2026")
        return 2

    print(f"TOTAL_DATA_ROWS_DISCOVERED: {total_data_rows}")
    print("RESULT: IMPAR_REAL_TABLE_ROWS_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
