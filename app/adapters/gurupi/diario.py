from __future__ import annotations

import re
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import requests

from app.adapters.base import BaseDiarioAdapter
from app.core.config import settings
from app.core.exceptions import SourceStructureChangedError
from app.core.security import validate_url
from app.core.tls import configure_system_trust_store


class _GurupiCardsParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.cards: list[dict[str, object]] = []
        self._capturing = False
        self._depth = 0
        self._publication_id: str | None = None
        self._text_parts: list[str] = []
        self._links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key: value for key, value in attrs if value is not None}
        if self._capturing:
            self._depth += 1

        wire_key = attrs_dict.get("wire:key")
        if not self._capturing and tag.lower() == "div" and wire_key and wire_key.isdigit():
            self._capturing = True
            self._depth = 0
            self._publication_id = wire_key
            self._text_parts = []
            self._links = []

        if self._capturing and tag.lower() == "a" and attrs_dict.get("href"):
            self._links.append(urljoin(self.base_url, attrs_dict["href"]))

    def handle_endtag(self, tag: str) -> None:
        if not self._capturing:
            return

        if self._depth == 0 and tag.lower() == "div":
            self.cards.append(
                {
                    "publication_id": self._publication_id,
                    "text": " ".join("".join(self._text_parts).split()),
                    "links": list(dict.fromkeys(self._links)),
                }
            )
            self._capturing = False
            self._publication_id = None
            self._text_parts = []
            self._links = []
            return

        self._depth -= 1

    def handle_data(self, data: str) -> None:
        if self._capturing:
            self._text_parts.append(data)


class GurupiDiarioAdapter(BaseDiarioAdapter):
    base_url = "https://diariooficial.gurupi.to.gov.br"
    list_path = "/diarios-oficiais"
    user_agent = "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"
    max_listing_pages = 500
    supports_query_variants = False
    local_fallback_only = True

    def get_source_info(self) -> dict[str, object]:
        return {
            "id": "GURUPI_DIARIO",
            "code": "GURUPI_DIARIO",
            "name": "Diário Oficial do Município de Gurupi",
            "city": "Gurupi",
            "state": "TO",
            "entity_type": "DIARY",
            "official_url": self.base_url,
            "adapter_name": "GurupiDiarioAdapter",
            "active": True,
            "status": "ACTIVE",
        }

    def get_health(self) -> dict[str, object]:
        started_at = datetime.utcnow()
        try:
            response = self._get_html(self._listing_url(1))
            cards = self._parse_cards(response.text)
            structure_valid = bool(cards)
            elapsed_ms = (datetime.utcnow() - started_at).total_seconds() * 1000
            return {
                "status": "OK" if structure_valid else "ERROR",
                "last_checked_at": datetime.utcnow().isoformat(),
                "last_success": datetime.utcnow().isoformat() if structure_valid else None,
                "last_failure": None if structure_valid else "Página de Gurupi sem cards de publicações",
                "consecutive_failures": 0 if structure_valid else 1,
                "response_time": round(elapsed_ms, 2),
                "structure_valid": structure_valid,
                "tls_verification": "system_trust_store",
            }
        except (requests.RequestException, ValueError, SourceStructureChangedError) as exc:
            return {
                "status": "ERROR",
                "last_checked_at": datetime.utcnow().isoformat(),
                "last_success": None,
                "last_failure": str(exc),
                "consecutive_failures": 1,
                "response_time": None,
                "structure_valid": False,
                "tls_verification": "system_trust_store",
            }

    def validate_connection(self) -> bool:
        health = self.get_health()
        return health.get("status") == "OK" and health.get("structure_valid") is True

    def list_editions(
        self,
        start_date: str,
        end_date: str,
        html_text: str | None = None,
    ) -> list[dict[str, object]]:
        start = self._parse_date(start_date)
        end = self._parse_date(end_date)
        if end.date() < start.date():
            raise ValueError("Gurupi end_date must be on or after start_date")

        if html_text is not None:
            parsed = self._parse_cards(html_text)
            return self._filter_range(parsed, start, end)

        results: list[dict[str, object]] = []
        seen: set[str] = set()

        for page in range(1, self.max_listing_pages + 1):
            response = self._get_html(self._listing_url(page))
            cards = self._parse_cards(response.text)
            if not cards:
                if page == 1:
                    raise SourceStructureChangedError("Página de Gurupi sem cards de publicações")
                break

            dated_cards = [item for item in cards if isinstance(item.get("publication_date"), datetime)]
            if not dated_cards:
                raise SourceStructureChangedError("Cards de Gurupi sem datas de publicação válidas")

            for item in dated_cards:
                publication_date = item["publication_date"]
                assert isinstance(publication_date, datetime)
                if start.date() <= publication_date.date() <= end.date():
                    key = str(item.get("edition_id") or item.get("original_url") or "")
                    if key and key not in seen:
                        seen.add(key)
                        results.append(item)

            oldest = min(item["publication_date"] for item in dated_cards)
            assert isinstance(oldest, datetime)
            if oldest.date() < start.date():
                break

        results.sort(key=lambda item: (item.get("publication_date") or datetime.min, str(item.get("edition_number") or "")))
        return results

    def get_edition_metadata(self, edition_id: str) -> dict[str, object]:
        publication_id = self._validate_publication_id(edition_id)
        original_url = self._publication_url(publication_id)
        pdf_url = self._resolve_pdf_url(original_url)
        return {
            "id": publication_id,
            "publication_id": publication_id,
            "original_url": original_url,
            "download_url": pdf_url,
        }

    def download_edition(self, edition_id: str) -> bytes:
        publication_id = self._validate_publication_id(edition_id)
        pdf_url = self._resolve_pdf_url(self._publication_url(publication_id))
        return self._download_pdf(pdf_url)

    def extract_publication_urls(self, edition_id: str) -> list[str]:
        try:
            publication_id = self._validate_publication_id(edition_id)
        except ValueError:
            return []
        return [self._publication_url(publication_id)]

    def search_remote(
        self,
        query: str,
        start_date: str,
        end_date: str,
        html_text: str | None = None,
    ) -> list[dict[str, object]]:
        # O parâmetro ?search= é ignorado pelo portal atual; a pesquisa textual
        # é Livewire. Não simulamos o estado do componente no adapter. O serviço
        # usa list_editions como fallback local para janelas curtas e confirma o
        # nome diretamente no texto do PDF.
        return []

    def normalize_metadata(self, raw: dict[str, object]) -> dict[str, object]:
        publication_date = raw.get("publication_date")
        if isinstance(publication_date, str) and publication_date:
            publication_date = self._parse_date(publication_date)

        return {
            "edition_number": str(raw.get("edition_number") or "").strip(),
            "publication_date": publication_date,
            "original_url": raw.get("original_url"),
            "file_url": raw.get("file_url"),
            "edition_id": str(raw.get("edition_id") or "").strip(),
        }

    def _parse_cards(self, html_text: str) -> list[dict[str, object]]:
        parser = _GurupiCardsParser(self.base_url)
        parser.feed(html_text)
        parsed: list[dict[str, object]] = []

        for card in parser.cards:
            publication_id = str(card.get("publication_id") or "").strip()
            text = str(card.get("text") or "")
            links = [str(link) for link in card.get("links", [])]
            if not publication_id or not text:
                continue

            edition_match = re.search(r"Edi[cç][aã]o\s+\S+\s+N[º°o.]?\s*(\d{1,7})", text, flags=re.IGNORECASE)
            date_match = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", text)
            if not edition_match or not date_match:
                continue

            try:
                publication_date = self._parse_date(date_match.group(1))
            except ValueError:
                continue

            original_url = next(
                (
                    link
                    for link in links
                    if f"/publicacoes/{publication_id}/visualizar" in link
                ),
                self._publication_url(publication_id),
            )
            parsed.append(
                {
                    "edition_number": edition_match.group(1),
                    "publication_date": publication_date,
                    "edition_id": publication_id,
                    "original_url": original_url,
                    "file_url": None,
                    "source_record_id": publication_id,
                }
            )

        return parsed

    @staticmethod
    def _filter_range(
        items: list[dict[str, object]],
        start: datetime,
        end: datetime,
    ) -> list[dict[str, object]]:
        return [
            item
            for item in items
            if isinstance(item.get("publication_date"), datetime)
            and start.date() <= item["publication_date"].date() <= end.date()
        ]

    def _listing_url(self, page: int) -> str:
        if page <= 1:
            return f"{self.base_url}{self.list_path}"
        return f"{self.base_url}{self.list_path}?page={page}"

    def _publication_url(self, publication_id: str) -> str:
        return f"{self.base_url}/publicacoes/{publication_id}/visualizar"

    @staticmethod
    def _validate_publication_id(edition_id: str) -> str:
        value = str(edition_id).strip()
        if not value.isdigit():
            raise ValueError("Invalid Gurupi publication id")
        return value

    def _get_html(self, url: str) -> requests.Response:
        configure_system_trust_store()
        response = requests.get(
            validate_url(url),
            headers={"User-Agent": self.user_agent, "Accept": "text/html,application/xhtml+xml"},
            timeout=max(settings.adapter_timeout_seconds, 30),
        )
        response.raise_for_status()
        return response

    def _resolve_pdf_url(self, publication_url: str) -> str:
        configure_system_trust_store()
        current_url = validate_url(publication_url)

        for _ in range(5):
            parsed = urlparse(current_url)
            if parsed.path.lower().endswith(".pdf"):
                if parsed.hostname != "diariooficial.gurupi.to.gov.br":
                    raise ValueError("Invalid Gurupi diary PDF URL")
                return current_url
            response = requests.get(
                current_url,
                headers={"User-Agent": self.user_agent},
                timeout=max(settings.adapter_timeout_seconds, 30),
                allow_redirects=False,
            )
            if 300 <= response.status_code < 400:
                location = response.headers.get("Location")
                if not location:
                    raise SourceStructureChangedError("Redirect de Gurupi sem cabeçalho Location")
                next_url = urljoin(current_url, location)
                current_url = validate_url(next_url)
                continue

            response.raise_for_status()
            raise SourceStructureChangedError("Visualização de Gurupi não resolveu para PDF oficial")

        raise SourceStructureChangedError("Excesso de redirects ao resolver PDF de Gurupi")

    def _download_pdf(self, url: str) -> bytes:
        parsed = urlparse(validate_url(url))
        if parsed.hostname != "diariooficial.gurupi.to.gov.br" or not parsed.path.lower().endswith(".pdf"):
            raise ValueError("Invalid Gurupi diary PDF URL")

        configure_system_trust_store()
        response = requests.get(
            url,
            headers={"User-Agent": self.user_agent},
            timeout=max(settings.adapter_timeout_seconds, 30),
        )
        response.raise_for_status()
        if not response.content.startswith(b"%PDF"):
            raise SourceStructureChangedError("O download de Gurupi não retornou um PDF válido")
        return response.content

    @staticmethod
    def _parse_date(value: str) -> datetime:
        text = str(value).strip()
        if "T" in text:
            try:
                return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
            except ValueError:
                pass
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
        raise ValueError(f"Invalid Gurupi publication date: {value}")
