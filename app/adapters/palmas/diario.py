from __future__ import annotations

import re
from datetime import datetime, UTC
from html import unescape
from urllib.parse import quote, urlencode

import requests

from app.adapters.base import BaseDiarioAdapter
from app.core.config import settings
from app.core.exceptions import SourceStructureChangedError
from app.core.http_client import get as http_get
from app.core.security import validate_url
from app.core.tls import configure_system_trust_store


class PalmasAdapter(BaseDiarioAdapter):
    base_url = "https://diariooficial.palmas.to.gov.br"
    search_path = "/resultado-pesquisa/"
    download_path_template = "/download/diario/{edition_id}/"
    user_agent = "WebCash-DiariosOficiais/0.3.2 (+auditoria de publicacoes oficiais)"

    NO_RESULTS_PATTERNS = (
        r"nenhum\s+registro\s+encontrado",
        r"nenhum\s+resultado",
        r"nenhuma\s+ocorr[eê]ncia",
        r"\b0\s+resultados?\b",
        r"sem\s+resultados",
    )

    def get_source_info(self) -> dict[str, object]:
        """Metadados da fonte física, não de um órgão/escopo pesquisável."""
        return {
            "id": "PALMAS_DIARIO",
            "code": "PALMAS_DIARIO",
            "name": "Diário Oficial do Município de Palmas",
            "city": "Palmas",
            "state": "TO",
            "entity_type": "DIARY",
            "official_url": self.base_url,
            "adapter_name": "PalmasAdapter",
            "active": True,
            "status": "ACTIVE",
        }

    def get_health(self) -> dict[str, object]:
        started_at = datetime.now(UTC)
        try:
            html = self._fetch_url(self.base_url)
            elapsed_ms = (datetime.now(UTC) - started_at).total_seconds() * 1000
            return {
                "status": "OK" if html else "UNKNOWN",
                "last_checked_at": datetime.now(UTC).isoformat(),
                "last_success": datetime.now(UTC).isoformat(),
                "last_failure": None,
                "consecutive_failures": 0,
                "response_time": round(elapsed_ms, 2),
                "structure_valid": True,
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
        try:
            html = self._fetch_url(self.base_url)
        except requests.RequestException:
            return False
        return "Diário Oficial" in html or "Diario Oficial" in html or "resultado-pesquisa" in html

    def list_editions(self, start_date: str, end_date: str, html_text: str | None = None) -> list[dict[str, object]]:
        query = {
            "opcao": "datas",
            "dt_inicial": start_date,
            "dt_final": end_date,
        }
        return self._fetch_search_results(query, html_text=html_text)

    def get_edition_metadata(self, edition_id: str) -> dict[str, object]:
        return {"id": edition_id, "download_url": self._build_download_url(edition_id)}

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
            raise SourceStructureChangedError("O download de Palmas não retornou um PDF válido")
        return response.content

    def extract_publication_urls(self, edition_id: str) -> list[str]:
        return [self._build_download_url(edition_id)]

    def search_remote(self, query: str, start_date: str, end_date: str, html_text: str | None = None) -> list[dict[str, object]]:
        params = {
            "opcao": "texto",
            "texto": query,
            "dt_inicial": start_date,
            "dt_final": end_date,
        }
        return self._fetch_search_results(params, html_text=html_text)

    def normalize_metadata(self, raw: dict[str, object]) -> dict[str, object]:
        edition_number = str(raw.get("edition_number", "")).strip()
        publication_date = raw.get("publication_date")
        if isinstance(publication_date, str) and publication_date:
            publication_date = datetime.strptime(publication_date, "%d/%m/%Y")

        return {
            "edition_number": edition_number,
            "publication_date": publication_date,
            "original_url": raw.get("original_url"),
            "file_url": raw.get("file_url"),
            "edition_id": raw.get("edition_id"),
        }

    def _fetch_search_results(self, params: dict[str, str], html_text: str | None = None) -> list[dict[str, object]]:
        html = html_text if html_text is not None else self._fetch_url(self._build_search_url(params))

        normalized_html = unescape(re.sub(r"<[^>]+>", " ", html))
        if any(re.search(pattern, normalized_html, re.IGNORECASE) for pattern in self.NO_RESULTS_PATTERNS):
            return []

        results = self._parse_result_rows(html, params)
        if results:
            return results

        raise SourceStructureChangedError(
            "A página de pesquisa de Palmas não contém resultados reconhecíveis nem mensagem de zero resultados"
        )

    def _parse_result_rows(self, html: str, params: dict[str, str]) -> list[dict[str, object]]:
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, flags=re.IGNORECASE | re.DOTALL)
        results: list[dict[str, object]] = []

        for row in rows:
            download_match = re.search(r"/download/diario/(\d+)/", row, flags=re.IGNORECASE)
            if not download_match:
                continue

            row_text = unescape(re.sub(r"<[^>]+>", " ", row))
            row_text = re.sub(r"\s+", " ", row_text).strip()
            date_match = re.search(r"\b(\d{2}/\d{2}/\d{4})\b", row_text)
            if not date_match:
                continue

            edition_id = download_match.group(1)
            edition_number = self._extract_edition_number(row_text, date_match.group(1), edition_id)
            if not edition_number:
                continue

            results.append(
                {
                    "edition_number": edition_number,
                    "publication_date": date_match.group(1),
                    "edition_id": edition_id,
                    "original_url": self._build_search_url(params),
                    "file_url": self._build_download_url(edition_id),
                }
            )

        return results

    @staticmethod
    def _extract_edition_number(row_text: str, publication_date: str, edition_id: str) -> str | None:
        text_before_date = row_text.split(publication_date, 1)[0]
        candidates = re.findall(r"(?<!\d)(\d{3,6})(?!\d)", text_before_date)
        candidates = [candidate for candidate in candidates if candidate != edition_id]
        return candidates[-1] if candidates else None

    def _build_search_url(self, params: dict[str, str]) -> str:
        return f"{self.base_url}{self.search_path}?{urlencode(params)}"

    def _build_download_url(self, edition_id: str) -> str:
        return f"{self.base_url}{self.download_path_template.format(edition_id=quote(str(edition_id)))}"

    def _fetch_url(self, url: str) -> str:
        configure_system_trust_store()
        response = http_get(
            validate_url(url),
            headers={"User-Agent": self.user_agent},
            timeout=settings.adapter_timeout_seconds,
        )
        response.raise_for_status()
        return response.text
