from __future__ import annotations

import json
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import settings
from app.core.tls import configure_system_trust_store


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
YEARS = ("2026", "2025")


class TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._in_row = False
        self._in_cell = False
        self._cell_parts: list[str] = []
        self._row_cells: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "tr":
            self._in_row = True
            self._row_cells = []
        elif tag in {"td", "th"} and self._in_row:
            self._in_cell = True
            self._cell_parts = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"td", "th"} and self._in_row and self._in_cell:
            self._row_cells.append(" ".join("".join(self._cell_parts).split()))
            self._cell_parts = []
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


def main() -> int:
    configure_system_trust_store()
    total_rows = 0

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
            print(f"TABLE_ROWS: {len(parser.rows)}")

            for index, row in enumerate(parser.rows[:25], start=1):
                print(f"ROW_{index}: " + " | ".join(row))

            if parser.rows:
                source_has_rows = True
                total_rows += len(parser.rows)
                break

        print(f"SOURCE_HAS_ROWS: {source_has_rows}")
        print("SOURCE_END")

    if total_rows == 0:
        print("RESULT: NO_TABLE_ROWS_RETURNED")
        return 2

    print(f"TOTAL_ROWS_DISCOVERED: {total_rows}")
    print("RESULT: IMPAR_TABLE_ROWS_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
