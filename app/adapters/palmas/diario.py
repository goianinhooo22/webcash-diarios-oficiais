from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import quote, urlencode

import requests
from app.adapters.base import BaseDiarioAdapter
from app.core.exceptions import SourceStructureChangedError
from app.core.security import validate_url


class PalmasAdapter(BaseDiarioAdapter):
    base_url = "https://diariooficial.palmas.to.gov.br"
    search_path = "/resultado-pesquisa/"
    download_path_template = "/download/diario/{edition_id}/"

    def get_source_info(self) -> dict[str, object]:
        return {
            "id": "PALMAS_PREF",
            "code": "PALMAS_PREF",
            "name": "Prefeitura de Palmas",
            "city": "Palmas",
            "state": "TO",
            "entity_type": "PREF",
            "official_url": self.base_url,
            "adapter_name": "PalmasAdapter",
            "active": True,
            "status": "ACTIVE",
        }

    def get_health(self) -> dict[str, object]:
        started_at = datetime.utcnow()
        try:
            html = self._fetch_url(self.base_url, timeout=20)
            elapsed_ms = (datetime.utcnow() - started_at).total_seconds() * 1000
            return {
                "status": "OK" if html else "UNKNOWN",
                "last_checked_at": datetime.utcnow().isoformat(),
                "last_success": datetime.utcnow().isoformat(),
                "last_failure": None,
                "consecutive_failures": 0,
                "response_time": round(elapsed_ms, 2),
                "structure_valid": True,
            }
        except requests.RequestException as exc:
            return {
                "status": "ERROR",
                "last_checked_at": datetime.utcnow().isoformat(),
                "last_success": None,
                "last_failure": str(exc),
                "consecutive_failures": 1,
                "response_time": None,
                "structure_valid": False,
            }

    def validate_connection(self) -> bool:
        try:
            html = self._fetch_url(self.base_url, timeout=20)
        except requests.RequestException:
            return False
        return "Diário Oficial de Palmas" in html or "resultado-pesquisa" in html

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
        url = self._build_download_url(edition_id)
        response = requests.get(validate_url(url), headers={"User-Agent": "Mozilla/5.0"}, timeout=60, verify=False)
        response.raise_for_status()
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
        if isinstance(publication_date, str):
            publication_date = datetime.strptime(publication_date, "%d/%m/%Y")

        return {
            "edition_number": edition_number,
            "publication_date": publication_date,
            "original_url": raw.get("original_url"),
            "file_url": raw.get("file_url"),
            "edition_id": raw.get("edition_id"),
        }

    def _fetch_search_results(self, params: dict[str, str], html_text: str | None = None) -> list[dict[str, object]]:
        if html_text is None:
            url = f"{self.base_url}{self.search_path}?{urlencode(params)}"
            html = self._fetch_url(url, timeout=20)
        else:
            html = html_text

        if re.search(r"(nenhum resultado|nenhuma ocorrencia|0 resultados|sem resultados)", html, re.IGNORECASE):
            return []

        matches = re.findall(
            r"<td[^>]*>\s*(\d{4})\s*</td>\s*<td[^>]*>\s*(\d{2}/\d{2}/\d{4})\s*</td>",
            html,
            re.IGNORECASE,
        )
        if not matches:
            matches = re.findall(r"(?<!\d)(\d{4})(?:[^0-9]{0,20})(\d{2}/\d{2}/\d{4})", html)

        if not matches:
            raise SourceStructureChangedError("A estrutura da página de pesquisa de Palmas mudou")

        download_ids = re.findall(r"/download/diario/(\d+)/", html)
        results: list[dict[str, object]] = []
        for index, (edition_number, publication_date) in enumerate(matches):
            edition_id = download_ids[index] if index < len(download_ids) else None
            results.append(
                {
                    "edition_number": edition_number,
                    "publication_date": publication_date,
                    "edition_id": edition_id,
                    "original_url": self._build_search_url(params),
                    "file_url": self._build_download_url(edition_id) if edition_id else None,
                }
            )
        return results

    def _build_search_url(self, params: dict[str, str]) -> str:
        return f"{self.base_url}{self.search_path}?{urlencode(params)}"

    def _build_download_url(self, edition_id: str) -> str:
        return f"{self.base_url}{self.download_path_template.format(edition_id=quote(edition_id))}"

    def _fetch_url(self, url: str, timeout: int) -> str:
        response = requests.get(validate_url(url), headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout, verify=False)
        response.raise_for_status()
        return response.text
