from __future__ import annotations

import re
from datetime import datetime, UTC
from html import unescape
from urllib.parse import urlencode

import requests

from app.adapters.base import BaseDiarioAdapter
from app.core.config import settings
from app.core.exceptions import SourceStructureChangedError
from app.core.http_client import get as http_get
from app.core.security import validate_url
from app.core.tls import configure_system_trust_store


class TocantinsDOEAdapter(BaseDiarioAdapter):
    base_url = "https://diariooficial.to.gov.br"
    download_base_url = "https://doe.to.gov.br"
    search_path = "/busca"
    user_agent = "WebCash-DiariosOficiais/0.3.2 (+auditoria de publicacoes oficiais)"

    _DOWNLOAD_RE = re.compile(
        r"(?:https?://doe\.to\.gov\.br)?/diario/(\d+)/download",
        flags=re.IGNORECASE,
    )

    def get_source_info(self) -> dict[str, object]:
        return {
            "id": "TOCANTINS_DOE",
            "code": "TOCANTINS_DOE",
            "name": "Diário Oficial do Estado do Tocantins",
            "city": "Palmas",
            "state": "TO",
            "entity_type": "DIARY",
            "official_url": self.base_url,
            "adapter_name": "TocantinsDOEAdapter",
            "active": True,
            "status": "ACTIVE",
        }

    def get_health(self) -> dict[str, object]:
        started_at = datetime.now(UTC)
        try:
            html = self._fetch_url(self.base_url)
            structure_valid = (
                "Diário Oficial" in html
                or "Diario Oficial" in html
            ) and ("Por texto" in html or "/busca" in html)
            elapsed_ms = (datetime.now(UTC) - started_at).total_seconds() * 1000
            return {
                "status": "OK" if structure_valid else "ERROR",
                "last_checked_at": datetime.now(UTC).isoformat(),
                "last_success": datetime.now(UTC).isoformat() if structure_valid else None,
                "last_failure": None if structure_valid else "Estrutura principal do DOE não reconhecida",
                "consecutive_failures": 0 if structure_valid else 1,
                "response_time": round(elapsed_ms, 2),
                "structure_valid": structure_valid,
                "tls_verification": "system_trust_store",
            }
        except requests.RequestException as exc:
            return {
                "status": "ERROR",
                "last_checked_at": datetime.now(UTC).isoformat(),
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
        params = {
            "por": "texto",
            "texto": "",
            "data-inicial": self._to_iso_date(start_date),
            "data-final": self._to_iso_date(end_date),
        }
        return self._fetch_search_results(params, html_text=html_text)

    def get_edition_metadata(self, edition_id: str) -> dict[str, object]:
        return {
            "id": edition_id,
            "download_url": self._build_download_url(edition_id),
        }

    def download_edition(self, edition_id: str) -> bytes:
        configure_system_trust_store()
        url = self._build_download_url(edition_id)
        response = http_get(
            validate_url(url),
            headers={"User-Agent": self.user_agent},
            timeout=max(settings.adapter_timeout_seconds, 30),
        )
        response.raise_for_status()
        if not response.content.startswith(b"%PDF"):
            raise SourceStructureChangedError("O download do DOE Tocantins não retornou um PDF válido")
        return response.content

    def extract_publication_urls(self, edition_id: str) -> list[str]:
        return [self._build_download_url(edition_id)]

    def search_remote(
        self,
        query: str,
        start_date: str,
        end_date: str,
        html_text: str | None = None,
    ) -> list[dict[str, object]]:
        params = {
            "por": "texto",
            "texto": query,
            "data-inicial": self._to_iso_date(start_date),
            "data-final": self._to_iso_date(end_date),
        }
        return self._fetch_search_results(params, html_text=html_text)

    def normalize_metadata(self, raw: dict[str, object]) -> dict[str, object]:
        publication_date = raw.get("publication_date")
        if isinstance(publication_date, str) and publication_date:
            publication_date = datetime.strptime(publication_date, "%d/%m/%Y")

        return {
            "edition_number": str(raw.get("edition_number") or "").strip(),
            "publication_date": publication_date,
            "original_url": raw.get("original_url"),
            "file_url": raw.get("file_url"),
            # O ID interno do DOE é diferente do número público da edição.
            "edition_id": raw.get("edition_id"),
        }

    def _fetch_search_results(
        self,
        params: dict[str, str],
        html_text: str | None = None,
    ) -> list[dict[str, object]]:
        search_url = self._build_search_url(params)
        html = html_text if html_text is not None else self._fetch_url(search_url)

        results = self._parse_result_rows(html, search_url)
        if results:
            return results

        normalized = " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split()).lower()
        if "resultados da busca" in normalized:
            return []

        raise SourceStructureChangedError(
            "A página de pesquisa do DOE Tocantins não contém tabela reconhecível de resultados"
        )

    def _parse_result_rows(self, html: str, search_url: str) -> list[dict[str, object]]:
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, flags=re.IGNORECASE | re.DOTALL)
        results: list[dict[str, object]] = []

        for row in rows:
            download_match = self._DOWNLOAD_RE.search(row)
            if not download_match:
                continue

            row_text = " ".join(unescape(re.sub(r"<[^>]+>", " ", row)).split())
            edition_match = re.search(r"N[ºo°]?\s*([0-9]{3,6})", row_text, flags=re.IGNORECASE)
            date_match = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", row_text)
            if not edition_match or not date_match:
                continue

            internal_id = download_match.group(1)
            results.append(
                {
                    "edition_number": edition_match.group(1),
                    "publication_date": date_match.group(1),
                    "edition_id": internal_id,
                    "original_url": search_url,
                    "file_url": self._build_download_url(internal_id),
                }
            )

        return results

    def _build_search_url(self, params: dict[str, str]) -> str:
        return f"{self.base_url}{self.search_path}?{urlencode(params)}"

    def _build_download_url(self, edition_id: str) -> str:
        if not str(edition_id).isdigit():
            raise ValueError("Invalid Tocantins DOE internal edition id")
        return f"{self.download_base_url}/diario/{edition_id}/download"

    @staticmethod
    def _to_iso_date(value: str) -> str:
        text = str(value).strip()
        for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
        raise ValueError(f"Invalid DOE Tocantins date: {value}")

    def _fetch_url(self, url: str) -> str:
        configure_system_trust_store()
        response = http_get(
            validate_url(url),
            headers={"User-Agent": self.user_agent},
            timeout=settings.adapter_timeout_seconds,
        )
        response.raise_for_status()
        return response.text
