from __future__ import annotations

import re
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


BASE_URL = "https://diariooficial.gurupi.to.gov.br"
LIST_URL = f"{BASE_URL}/diarios-oficiais"
USER_AGENT = "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"
ALLOWED_HOSTS = {"diariooficial.gurupi.to.gov.br"}


class CardParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.cards: list[dict[str, object]] = []
        self._capture_depth: int | None = None
        self._depth = 0
        self._current: dict[str, object] | None = None
        self._text_parts: list[str] = []
        self._links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key: value for key, value in attrs if value is not None}
        if self._capture_depth is not None:
            self._depth += 1

        wire_key = attrs_dict.get("wire:key")
        if self._capture_depth is None and tag.lower() == "div" and wire_key and wire_key.isdigit():
            self._capture_depth = 0
            self._depth = 0
            self._current = {"publication_id": wire_key}
            self._text_parts = []
            self._links = []

        if self._capture_depth is not None and tag.lower() == "a" and attrs_dict.get("href"):
            self._links.append(urljoin(self.base_url, attrs_dict["href"]))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._capture_depth is not None and tag.lower() == "a":
            attrs_dict = {key: value for key, value in attrs if value is not None}
            if attrs_dict.get("href"):
                self._links.append(urljoin(self.base_url, attrs_dict["href"]))

    def handle_endtag(self, tag: str) -> None:
        if self._capture_depth is None:
            return

        if self._depth == 0 and tag.lower() == "div":
            text = " ".join("".join(self._text_parts).split())
            links = list(dict.fromkeys(self._links))
            if self._current is not None:
                self._current["text"] = text
                self._current["links"] = links
                self.cards.append(self._current)
            self._capture_depth = None
            self._current = None
            self._text_parts = []
            self._links = []
            return

        self._depth -= 1

    def handle_data(self, data: str) -> None:
        if self._capture_depth is not None:
            self._text_parts.append(data)


def _validate_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in ALLOWED_HOSTS:
        raise ValueError(f"URL fora do host oficial permitido: {url}")
    return url


def _get(url: str) -> requests.Response:
    response = requests.get(
        _validate_url(url),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
        },
        timeout=max(settings.adapter_timeout_seconds, 30),
        allow_redirects=True,
    )
    response.raise_for_status()
    return response


def _extract_dates(text: str) -> list[str]:
    patterns = (
        r"\b\d{2}/\d{2}/\d{4}\b",
        r"\b\d{2}-\d{2}-\d{4}\b",
        r"\b\d{4}-\d{2}-\d{2}\b",
    )
    found: list[str] = []
    for pattern in patterns:
        found.extend(re.findall(pattern, text))
    return list(dict.fromkeys(found))


def _extract_edition_numbers(text: str) -> list[str]:
    patterns = (
        r"(?:Edi[cç][aã]o|N[º°o.]?|n[º°o.]?)\s*[:#-]?\s*(\d{1,6})",
        r"\bDOMG[-_ ]?(\d{1,8})\b",
    )
    values: list[str] = []
    for pattern in patterns:
        values.extend(re.findall(pattern, text, flags=re.IGNORECASE))
    return list(dict.fromkeys(values))


def _publication_link(card: dict[str, object]) -> str | None:
    publication_id = str(card.get("publication_id") or "")
    for link in card.get("links", []):
        text = str(link)
        if f"/publicacoes/{publication_id}/visualizar" in text:
            return text
    return None


def main() -> int:
    configure_system_trust_store()
    total_cards = 0

    for page in (1, 2, 3):
        url = LIST_URL if page == 1 else f"{LIST_URL}?page={page}"
        print(f"PAGE_BEGIN: {page}")
        print(f"URL: {url}")
        try:
            response = _get(url)
        except Exception as exc:
            print(f"REQUEST_ERROR: {type(exc).__name__}: {exc}")
            print("PAGE_END")
            continue

        parser = CardParser(response.url)
        parser.feed(response.text)
        print(f"CARDS: {len(parser.cards)}")
        total_cards += len(parser.cards)

        for index, card in enumerate(parser.cards, start=1):
            text = str(card.get("text") or "")
            publication_id = str(card.get("publication_id") or "")
            dates = _extract_dates(text)
            editions = _extract_edition_numbers(text)
            link = _publication_link(card)

            print(f"CARD_{index}_BEGIN")
            print(f"PUBLICATION_ID: {publication_id}")
            print(f"PUBLICATION_URL: {link}")
            print(f"DATES: {dates}")
            print(f"EDITION_NUMBERS: {editions}")
            print(f"TEXT: {text[:1800]}")
            print(f"CARD_{index}_END")

        print("PAGE_END")

    if total_cards == 0:
        print("RESULT: NO_GURUPI_CARDS_PARSED")
        return 2

    print(f"TOTAL_CARDS: {total_cards}")
    print("RESULT: GURUPI_CARD_METADATA_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
