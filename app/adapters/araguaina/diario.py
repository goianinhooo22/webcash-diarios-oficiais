from __future__ import annotations

from datetime import datetime, UTC
from typing import Any
from urllib.parse import urlencode, urljoin, urlparse

import requests

from app.adapters.base import BaseDiarioAdapter
from app.core.config import settings
from app.core.exceptions import SourceStructureChangedError
from app.core.http_client import get as http_get
from app.core.security import validate_url
from app.core.tls import configure_system_trust_store


class AraguainaDiarioAdapter(BaseDiarioAdapter):
    base_url = "https://diariooficial.araguaina.to.gov.br"
    api_base_url = "https://api-araguaina.barcodigital.com.br/api"
    storage_base_url = "https://api-araguaina.barcodigital.com.br/arquivo/"
    search_path = "/publico/site-institucional/busca"
    calendar_path = "/publico/diario/calendario"
    user_agent = "WebCash-DiariosOficiais/0.3.1 (+auditoria de publicacoes oficiais)"

    def get_source_info(self) -> dict[str, object]:
        return {
            "id": "ARAGUAINA_DIARIO",
            "code": "ARAGUAINA_DIARIO",
            "name": "Diário Oficial do Município de Araguaína",
            "city": "Araguaína",
            "state": "TO",
            "entity_type": "DIARY",
            "official_url": self.base_url,
            "adapter_name": "AraguainaDiarioAdapter",
            "active": True,
            "status": "ACTIVE",
        }

    def get_health(self) -> dict[str, object]:
        started_at = datetime.now(UTC)
        try:
            response = self._request_json(self._build_search_url("diario"))
            structure_valid = isinstance(response, dict) and "diarios" in response
            elapsed_ms = (datetime.now(UTC) - started_at).total_seconds() * 1000
            return {
                "status": "OK" if structure_valid else "ERROR",
                "last_checked_at": datetime.now(UTC).isoformat(),
                "last_success": datetime.now(UTC).isoformat() if structure_valid else None,
                "last_failure": None if structure_valid else "Resposta da busca de Araguaína sem bloco 'diarios'",
                "consecutive_failures": 0 if structure_valid else 1,
                "response_time": round(elapsed_ms, 2),
                "structure_valid": structure_valid,
                "tls_verification": "system_trust_store",
            }
        except (requests.RequestException, ValueError, SourceStructureChangedError) as exc:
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
        if html_text is not None:
            raise SourceStructureChangedError("Fixture HTML não é suportada pelo adapter JSON de Araguaína")

        start = self._parse_date(start_date)
        end = self._parse_date(end_date)
        if end.date() < start.date():
            raise ValueError("Araguaína end_date must be on or after start_date")

        results: list[dict[str, object]] = []
        seen: set[str] = set()

        year = start.year
        month = start.month
        while (year, month) <= (end.year, end.month):
            payload = self._request_json(self._build_calendar_url(month, year))
            for item in self._calendar_items(payload):
                parsed = self._parse_diario_item(item)
                if parsed is None:
                    continue

                publication_date = parsed["publication_date"]
                assert isinstance(publication_date, datetime)
                if not (start.date() <= publication_date.date() <= end.date()):
                    continue

                dedupe_key = str(parsed.get("edition_id") or "").strip()
                if not dedupe_key:
                    dedupe_key = (
                        f"{parsed.get('edition_number')}|"
                        f"{publication_date.date().isoformat()}|"
                        f"{parsed.get('source_record_id')}"
                    )
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                results.append(parsed)

            if month == 12:
                year += 1
                month = 1
            else:
                month += 1

        results.sort(
            key=lambda item: (
                item.get("publication_date") or datetime.min,
                str(item.get("edition_number") or ""),
            )
        )
        return results

    def get_edition_metadata(self, edition_id: str) -> dict[str, object]:
        return {
            "id": str(edition_id),
            "download_url": str(edition_id),
        }

    def download_edition(self, edition_id: str) -> bytes:
        url = str(edition_id).strip()
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or host not in {
            "api-araguaina.barcodigital.com.br",
            "diariooficial.araguaina.to.gov.br",
            "araguaina.to.gov.br",
        }:
            raise ValueError("Invalid Araguaína diary PDF URL")
        if not parsed.path.lower().endswith(".pdf"):
            raise ValueError("Invalid Araguaína diary PDF URL")
        return self._download_pdf(url)

    def extract_publication_urls(self, edition_id: str) -> list[str]:
        url = str(edition_id).strip()
        try:
            validate_url(url)
        except ValueError:
            return []
        return [url] if urlparse(url).path.lower().endswith(".pdf") else []

    def search_remote(
        self,
        query: str,
        start_date: str,
        end_date: str,
        html_text: str | None = None,
    ) -> list[dict[str, object]]:
        if html_text is not None:
            raise SourceStructureChangedError("Fixture HTML não é suportada pelo adapter JSON de Araguaína")

        payload = self._request_json(self._build_search_url(query))
        if not isinstance(payload, dict) or "diarios" not in payload:
            raise SourceStructureChangedError("Resposta da busca de Araguaína sem bloco 'diarios'")

        diarios = payload.get("diarios") or []
        if not isinstance(diarios, list):
            raise SourceStructureChangedError("Campo 'diarios' da busca de Araguaína não é uma lista")

        start = self._parse_date(start_date)
        end = self._parse_date(end_date)
        results: list[dict[str, object]] = []

        for item in diarios:
            if not isinstance(item, dict):
                continue
            parsed = self._parse_diario_item(item)
            if parsed is None:
                continue
            publication_date = parsed["publication_date"]
            assert isinstance(publication_date, datetime)
            if start.date() <= publication_date.date() <= end.date():
                results.append(parsed)

        return results

    def normalize_metadata(self, raw: dict[str, object]) -> dict[str, object]:
        publication_date = raw.get("publication_date")
        if isinstance(publication_date, str) and publication_date:
            publication_date = self._parse_date(publication_date)

        return {
            "edition_number": str(raw.get("edition_number") or "").strip(),
            "publication_date": publication_date,
            "original_url": raw.get("original_url"),
            "file_url": raw.get("file_url"),
            "edition_id": raw.get("edition_id"),
        }

    def _calendar_items(self, payload: Any) -> list[dict[str, Any]]:
        # O frontend oficial usa o retorno como mapa por YYYY-MM-DD:
        # diarios["2026-08-05"] -> [edicoes daquele dia].
        # Em APIs PHP/Laravel, um mapa vazio pode ser serializado como [].
        if payload == []:
            return []
        if not isinstance(payload, dict):
            raise SourceStructureChangedError(
                "Resposta do calendário de Araguaína não é um mapa por data"
            )

        items: list[dict[str, Any]] = []
        for date_key, day_editions in payload.items():
            try:
                date_from_key = self._parse_date(str(date_key))
            except ValueError as exc:
                raise SourceStructureChangedError(
                    f"Calendário de Araguaína retornou chave de data inválida: {date_key}"
                ) from exc

            if day_editions in (None, []):
                continue
            if not isinstance(day_editions, list):
                raise SourceStructureChangedError(
                    f"Calendário de Araguaína retornou edições inválidas para {date_key}"
                )

            for raw_item in day_editions:
                if not isinstance(raw_item, dict):
                    raise SourceStructureChangedError(
                        f"Calendário de Araguaína retornou item inválido para {date_key}"
                    )
                item = dict(raw_item)
                if self._first_value(
                    item,
                    "data_publicacao",
                    "data",
                    "publicado_em",
                    "created_at",
                    "data_edicao",
                ) is None:
                    item["data"] = date_from_key.strftime("%Y-%m-%d")
                items.append(item)

        return items

    def _parse_diario_item(self, item: dict[str, Any]) -> dict[str, object] | None:
        edition_number = self._first_value(item, "edicao", "numero_edicao", "numero", "edition")
        date_value = self._first_value(
            item,
            "data_publicacao",
            "data",
            "publicado_em",
            "created_at",
            "data_edicao",
        )
        if edition_number is None or date_value is None:
            return None

        try:
            publication_date = self._parse_date(str(date_value))
        except ValueError:
            return None

        file_url = self._extract_file_url(item)
        if not file_url:
            return None

        edition_number_text = str(edition_number).strip()
        entry_id = self._first_value(item, "id", "uuid")
        original_url = (
            f"{self.base_url}/diario-oficial/visualizar/{edition_number_text}?id={entry_id}"
            if entry_id is not None
            else self.base_url
        )
        return {
            "edition_number": edition_number_text,
            "publication_date": publication_date,
            "edition_id": file_url,
            "original_url": original_url,
            "file_url": file_url,
            "source_record_id": str(entry_id) if entry_id is not None else None,
        }

    def _extract_file_url(self, item: dict[str, Any]) -> str | None:
        # Contrato observado no frontend atual: o campo `url` retornado pela API
        # é um caminho lógico e a aplicação abre `urlArmazenamento + url`, onde
        # urlArmazenamento = https://api-araguaina.barcodigital.com.br/arquivo/.
        raw_api_url = item.get("url")
        if isinstance(raw_api_url, str) and raw_api_url.strip():
            candidate = raw_api_url.strip().lstrip("/")
            if candidate.lower().endswith(".pdf"):
                return f"{self.storage_base_url}{candidate}"

        direct = self._first_value(
            item,
            "arquivo",
            "arquivo_url",
            "url_arquivo",
            "pdf",
            "pdf_url",
            "url_pdf",
            "file_url",
        )
        candidates: list[str] = []
        if isinstance(direct, str):
            candidates.append(direct)
        elif isinstance(direct, dict):
            for key in ("url", "src", "path", "caminho", "arquivo"):
                value = direct.get(key)
                if isinstance(value, str):
                    candidates.append(value)

        for key, value in item.items():
            if key == "url":
                continue
            if isinstance(value, str) and any(term in key.lower() for term in ("arquivo", "pdf")):
                candidates.append(value)

        for candidate in candidates:
            candidate = candidate.strip()
            if not candidate:
                continue
            if candidate.startswith("//"):
                absolute = f"https:{candidate}"
            elif candidate.startswith(("http://", "https://")):
                absolute = candidate
            else:
                absolute = urljoin(f"{self.base_url}/", candidate)

            parsed = urlparse(absolute)
            host = (parsed.hostname or "").lower()
            if (
                parsed.scheme == "https"
                and host in {
                    "api-araguaina.barcodigital.com.br",
                    "araguaina.to.gov.br",
                    "diariooficial.araguaina.to.gov.br",
                }
                and parsed.path.lower().endswith(".pdf")
            ):
                return absolute
        return None

    @staticmethod
    def _first_value(item: dict[str, Any], *keys: str) -> Any:
        for key in keys:
            if key in item and item[key] not in (None, ""):
                return item[key]
        return None

    def _build_search_url(self, query: str) -> str:
        return f"{self.api_base_url}{self.search_path}?{urlencode({'termo': query})}"

    def _build_calendar_url(self, month: int, year: int) -> str:
        return (
            f"{self.api_base_url}{self.calendar_path}?"
            f"{urlencode({'mes': f'{month:02d}', 'ano': year})}"
        )

    def _request_json(self, url: str) -> Any:
        configure_system_trust_store()
        response = http_get(
            validate_url(url),
            headers={"User-Agent": self.user_agent, "Accept": "application/json"},
            timeout=max(settings.adapter_timeout_seconds, 30),
        )
        response.raise_for_status()
        try:
            return response.json()
        except ValueError as exc:
            raise SourceStructureChangedError("A API de Araguaína não retornou JSON válido") from exc

    def _download_pdf(self, url: str) -> bytes:
        configure_system_trust_store()
        response = http_get(
            validate_url(url),
            headers={"User-Agent": self.user_agent},
            timeout=max(settings.adapter_timeout_seconds, 30),
        )
        response.raise_for_status()
        if not response.content.startswith(b"%PDF"):
            raise SourceStructureChangedError("O download de Araguaína não retornou um PDF válido")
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
        raise ValueError(f"Invalid Araguaína publication date: {value}")
