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
        "https://impar.araguaina.to.gov.br/ato_aposentadoria_pensao/home",
        "https://impar.araguaina.to.gov.br/modulos/ato_aposentadoria_pensao/home.ajax.php",
    ),
    (
        "BENEFICIOS_CONCEDIDOS",
        "https://impar.araguaina.to.gov.br/beneficio_concedido/home",
        "https://impar.araguaina.to.gov.br/modulos/beneficio_concedido/home.ajax.php",
    ),
)


class SelectParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.options: dict[str, list[tuple[str, str]]] = {}
        self._select_name: str | None = None
        self._option_value: str | None = None
        self._option_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag.lower() == "select":
            self._select_name = attrs_dict.get("id") or attrs_dict.get("name")
            if self._select_name:
                self.options.setdefault(self._select_name, [])
        elif tag.lower() == "option" and self._select_name:
            self._option_value = attrs_dict.get("value") or ""
            self._option_parts = []

    def handle_data(self, data: str) -> None:
        if self._option_value is not None:
            self._option_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "option" and self._select_name and self._option_value is not None:
            text = " ".join("".join(self._option_parts).split())
            self.options[self._select_name].append((self._option_value, text))
            self._option_value = None
            self._option_parts = []
        elif tag.lower() == "select":
            self._select_name = None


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
                suffix = ", ".join(links)
                text = f"{text} [LINK: {suffix}]" if text else f"[LINK: {suffix}]"
            self._row_cells.append(text)
            self._in_cell = False
        elif tag == "tr" and self._in_row:
            if any(self._row_cells):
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


def _request(method: str, url: str, **kwargs: object) -> requests.Response:
    response = requests.request(
        method,
        _validate_impar_url(url),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
        },
        timeout=max(settings.adapter_timeout_seconds, 30),
        **kwargs,
    )
    response.raise_for_status()
    return response


def _data_rows(rows: list[list[str]]) -> list[list[str]]:
    output: list[list[str]] = []
    for row in rows:
        text = " ".join(row).casefold()
        first = row[0].casefold().strip() if row else ""
        if first in {"mês", "mes"}:
            continue
        if "nenhum registro encontrado" in text:
            continue
        output.append(row)
    return output


def _post_table(endpoint: str, year_value: str, month_value: str = "Todos") -> list[list[str]]:
    payload = {
        "pesquisa": "",
        "ano": year_value,
        "mes": month_value,
    }
    response = _request(
        "POST",
        endpoint,
        data={"pesquisa": json.dumps(payload, ensure_ascii=False)},
    )
    parser = TableParser()
    parser.feed(response.text)
    return _data_rows(parser.rows)


def main() -> int:
    configure_system_trust_store()
    total_rows = 0

    for label, page_url, endpoint in TARGETS:
        print(f"SOURCE_BEGIN: {label}")
        print(f"PAGE: {page_url}")
        print(f"ENDPOINT: {endpoint}")

        try:
            page_html = _request("GET", page_url).text
        except Exception as exc:
            print(f"PAGE_ERROR: {type(exc).__name__}: {exc}")
            print("SOURCE_END")
            continue

        select_parser = SelectParser()
        select_parser.feed(page_html)

        for select_name in ("ano", "mes"):
            print(f"SELECT_{select_name.upper()}_BEGIN")
            for value, text in select_parser.options.get(select_name, []):
                print(f"OPTION: value={value!r} text={text!r}")
            print(f"SELECT_{select_name.upper()}_END")

        year_options = [
            (value, text)
            for value, text in select_parser.options.get("ano", [])
            if text.strip().isdigit() and 2020 <= int(text.strip()) <= 2026
        ]

        print(f"YEAR_OPTIONS_DISCOVERED: {len(year_options)}")
        found = False
        for value, text in year_options:
            print(f"TRY_YEAR: text={text!r} value={value!r} month='Todos'")
            try:
                rows = _post_table(endpoint, value, "Todos")
            except Exception as exc:
                print(f"REQUEST_ERROR: {type(exc).__name__}: {exc}")
                continue

            print(f"DATA_ROWS: {len(rows)}")
            for index, row in enumerate(rows[:20], start=1):
                print(f"DATA_ROW_{index}: " + " | ".join(row))

            if rows:
                total_rows += len(rows)
                print(f"FIRST_YEAR_WITH_DATA: text={text!r} value={value!r}")
                found = True
                break

        print(f"SOURCE_HAS_DATA_ROWS: {found}")
        print("SOURCE_END")

    if total_rows == 0:
        print("RESULT: NO_DATA_WITH_YEAR_AND_MONTH_TODOS")
        return 2

    print(f"TOTAL_DATA_ROWS_DISCOVERED: {total_rows}")
    print("RESULT: IMPAR_REAL_TABLE_ROWS_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
