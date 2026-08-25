from __future__ import annotations

import math
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import unescape
from typing import Any
from urllib.parse import urljoin

import requests

from app.core.exceptions import SourceStructureChangedError
from app.core.security import validate_url
from app.core.tls import configure_system_trust_store
from app.search_engine.config import SourceConfigDefinition
from app.search_engine.strategies import HttpStrategy, configured_timeout
from app.utils.names import normalize_name


def _parse_date(value: str) -> datetime:
    for date_format in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue
    raise ValueError(f"Invalid source date: {value}")


def _strip_html(value: str) -> str:
    without_code = re.sub(
        r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>",
        " ",
        value,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return "\n".join(
        line.strip()
        for line in unescape(re.sub(r"<[^>]+>", " ", without_code)).splitlines()
        if line.strip()
    )


def _nested(value: object, path: str) -> Any:
    current: Any = value
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


class ConfiguredPortalStrategy:
    """Platform behavior used by the central engine for configured portals."""

    remote_search_authoritative = True
    stop_after_first_success = True
    supports_query_variants = True

    def __init__(self, config: SourceConfigDefinition, http: HttpStrategy) -> None:
        self.config = config
        self.http = http
        self._download_urls: dict[str, str] = {}
        self._discovery_warning: str | None = None

    def search_remote(self, query: str, start_date: str, end_date: str) -> list[dict[str, object]]:
        raise NotImplementedError

    def list_editions(self, start_date: str, end_date: str) -> list[dict[str, object]]:
        raise NotImplementedError

    def load_candidate_text(self, raw: dict[str, object]) -> str | None:
        value = raw.get("content_text")
        return str(value) if value else None

    def resolve_download_url(self, edition_id: str) -> str:
        cached = self._download_urls.get(str(edition_id))
        if cached:
            return cached
        return self.config.build_download_url(edition_id)

    def get_discovery_warning(self) -> str | None:
        return self._discovery_warning

    def remember(self, item: dict[str, object]) -> dict[str, object]:
        edition_id = str(item.get("edition_id") or "").strip()
        file_url = str(item.get("file_url") or "").strip()
        if edition_id and file_url:
            self._download_urls[edition_id] = validate_url(file_url)
        return item


class NucleoGovPortalStrategy(ConfiguredPortalStrategy):
    def search_remote(self, query: str, start_date: str, end_date: str) -> list[dict[str, object]]:
        if not query.strip():
            return []
        start = _parse_date(start_date).date()
        end = _parse_date(end_date).date()
        endpoint = self.config.endpoint()
        per_page = int(self.config.request.get("per_page", 100))
        max_pages = int(self.config.request.get("max_pages", 20))
        page = 1
        results_by_edition: dict[str, dict[str, object]] = {}

        while page <= max_pages:
            response = self.http.execute(
                "GET",
                endpoint,
                parameters={
                    "search": query,
                    "situacao_diario": 2,
                    "per_page": per_page,
                    "page": page,
                },
                headers=dict(self.config.request.get("headers", {})),
                timeout=configured_timeout(self.config.request),
            )
            payload = response.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise SourceStructureChangedError("NucleoGov search did not return a paginated data list")
            for raw in payload["data"]:
                if not isinstance(raw, dict):
                    continue
                candidate = self._candidate(raw.get("diario"))
                if candidate is None:
                    continue
                publication_date = _parse_date(str(candidate["publication_date"])).date()
                edition_id = str(candidate["edition_id"])
                if not start <= publication_date <= end:
                    continue
                matter_text = self._matter_text(raw)
                existing = results_by_edition.get(edition_id)
                if existing is None:
                    if matter_text:
                        candidate["content_text"] = matter_text
                        candidate["content_page"] = "ATO"
                    results_by_edition[edition_id] = self.remember(candidate)
                elif matter_text:
                    previous = str(existing.get("content_text") or "")
                    if matter_text not in previous:
                        existing["content_text"] = "\n\n".join(
                            part for part in (previous, matter_text) if part
                        )
            last_page = int(payload.get("last_page") or 1)
            if page >= last_page:
                break
            page += 1
        return list(results_by_edition.values())

    def list_editions(self, start_date: str, end_date: str) -> list[dict[str, object]]:
        start = _parse_date(start_date)
        end = _parse_date(end_date)
        endpoint = self.config.endpoint(listing=True)
        results: list[dict[str, object]] = []
        seen: set[str] = set()
        current = start
        while current.date() <= end.date():
            response = self.http.execute(
                "GET",
                endpoint,
                parameters={
                    "data": current.strftime("%Y-%m-%d"),
                    "calendar": "true",
                    "situacao": 2,
                    "per_page": 100,
                },
                headers=dict(self.config.request.get("headers", {})),
                timeout=configured_timeout(self.config.request),
            )
            payload = response.json()
            items = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(items, list):
                raise SourceStructureChangedError("NucleoGov calendar did not return a data list")
            for raw in items:
                candidate = self._candidate(raw)
                if candidate is None:
                    continue
                edition_id = str(candidate["edition_id"])
                if edition_id not in seen:
                    seen.add(edition_id)
                    results.append(self.remember(candidate))
            current += timedelta(days=1)
        return results

    def resolve_download_url(self, edition_id: str) -> str:
        cached = self._download_urls.get(str(edition_id))
        if cached:
            return cached
        response = self.http.execute(
            "GET",
            urljoin(self.config.base_url.rstrip("/") + "/", f"api/diarios/{edition_id}"),
            parameters={},
            headers=dict(self.config.request.get("headers", {})),
            timeout=configured_timeout(self.config.request),
        )
        candidate = self._candidate(response.json())
        if candidate is None or not candidate.get("file_url"):
            raise SourceStructureChangedError("NucleoGov edition has no public PDF attachment")
        self.remember(candidate)
        return self._download_urls[str(edition_id)]

    def _candidate(self, raw: object) -> dict[str, object] | None:
        if not isinstance(raw, dict):
            return None
        edition_id = str(raw.get("id") or "").strip()
        publication_date = str(raw.get("data") or "").strip()
        media = raw.get("midias")
        file_url = ""
        if isinstance(media, list) and media and isinstance(media[0], dict):
            file_url = str(media[0].get("url") or "").strip()
        if not edition_id or not publication_date or not file_url:
            return None
        return {
            "edition_id": edition_id,
            "edition_number": str(raw.get("numeroAno") or raw.get("numero") or edition_id),
            "publication_date": publication_date,
            "original_url": urljoin(
                self.config.base_url.rstrip("/") + "/", f"diarios/lista/{edition_id}"
            ),
            "file_url": file_url,
        }

    @staticmethod
    def _matter_text(raw: dict[str, object]) -> str:
        return "\n".join(
            part
            for part in (
                _strip_html(str(raw.get("titulo") or "")),
                _strip_html(str(raw.get("texto") or "")),
            )
            if part
        )


class SjcPortalStrategy(ConfiguredPortalStrategy):
    def search_remote(self, query: str, start_date: str, end_date: str) -> list[dict[str, object]]:
        if not query.strip():
            return []
        start = _parse_date(start_date).strftime("%Y-%m-%d")
        end = _parse_date(end_date).strftime("%Y-%m-%d")
        max_pages = int(self.config.request.get("max_pages", 50))
        page_size = int(self.config.request.get("page_size", 10))
        page = 0
        total_pages = 1
        results: list[dict[str, object]] = []
        seen: set[str] = set()

        while page < min(total_pages, max_pages):
            path = self.config.search_path.format(page=page, start_date=start, end_date=end)
            endpoint = urljoin(self.config.base_url.rstrip("/") + "/", path.lstrip("/"))
            response = self.http.execute(
                "GET",
                endpoint,
                parameters={"1": "1", "q": f'"{query}"'},
                headers=dict(self.config.request.get("headers", {})),
                timeout=configured_timeout(self.config.request),
            )
            payload = response.json()
            hits = payload.get("hits") if isinstance(payload, dict) else None
            items = hits.get("hits") if isinstance(hits, dict) else None
            if not isinstance(items, list):
                raise SourceStructureChangedError("SJC search did not return hits.hits")
            raw_total = hits.get("total", 0)
            if isinstance(raw_total, dict):
                raw_total = raw_total.get("value", 0)
            total_pages = max(1, math.ceil(int(raw_total or 0) / page_size))
            for item in items:
                candidate = self._candidate(item, query=query)
                if candidate is None:
                    continue
                edition_id = str(candidate["edition_id"])
                if edition_id not in seen:
                    seen.add(edition_id)
                    results.append(self.remember(candidate))
                    continue
                if candidate.get("content_text"):
                    existing = next(
                        item for item in results if str(item.get("edition_id")) == edition_id
                    )
                    previous = str(existing.get("content_text") or "")
                    content = str(candidate["content_text"])
                    if content not in previous:
                        existing["content_text"] = "\n\n".join(
                            part for part in (previous, content) if part
                        )
                        previous_page = str(existing.get("content_page") or "")
                        content_page = str(candidate.get("content_page") or "")
                        existing["content_page"] = ", ".join(
                            dict.fromkeys(
                                page for page in (previous_page, content_page) if page
                            )
                        )
            page += 1
        return results

    def list_editions(self, start_date: str, end_date: str) -> list[dict[str, object]]:
        start = _parse_date(start_date)
        end = _parse_date(end_date)
        path_template = str(
            self.config.request.get(
                "date_lookup_path_template",
                "/apifront/portal/edicoes/edicoes_from_data/{date}.json",
            )
        )
        results: list[dict[str, object]] = []
        current = start
        while current.date() <= end.date():
            endpoint = urljoin(
                self.config.base_url.rstrip("/") + "/",
                path_template.format(date=current.strftime("%Y-%m-%d")).lstrip("/"),
            )
            response = self.http.execute(
                "GET",
                endpoint,
                parameters={},
                headers=dict(self.config.request.get("headers", {})),
                timeout=configured_timeout(self.config.request),
            )
            payload = response.json()
            items = payload.get("itens") if isinstance(payload, dict) else None
            if not isinstance(items, list):
                raise SourceStructureChangedError("SJC edition calendar did not return itens")
            for item in items:
                candidate = self._calendar_candidate(item)
                if candidate:
                    results.append(self.remember(candidate))
            current += timedelta(days=1)
        return results

    def _candidate(self, raw: object, *, query: str = "") -> dict[str, object] | None:
        if not isinstance(raw, dict):
            return None
        source = raw.get("_source")
        if not isinstance(source, dict):
            return None
        edition_id = str(source.get("edicao_id") or source.get("diario_id") or "").strip()
        publication_date = str(source.get("data") or "").strip()
        if not edition_id or not publication_date:
            return None
        label = str(raw.get("suplemento") or "")
        number = re.search(r"(\d[\d.]*)", label)
        candidate: dict[str, object] = {
            "edition_id": edition_id,
            "edition_number": number.group(1).replace(".", "") if number else edition_id,
            "publication_date": publication_date,
            "original_url": urljoin(
                self.config.base_url.rstrip("/") + "/",
                f"portal/visualizacoes/pdf/{edition_id}/",
            ),
            "file_url": self.config.build_download_url(edition_id),
        }
        content = _strip_html(str(source.get("conteudo") or ""))
        if content and query and normalize_name(query) in normalize_name(content):
            candidate["content_text"] = content
            candidate["content_page"] = str(source.get("pagina") or "ATO")
        return candidate

    def _calendar_candidate(self, raw: object) -> dict[str, object] | None:
        if not isinstance(raw, dict):
            return None
        edition_id = str(raw.get("id") or "").strip()
        if not edition_id:
            return None
        publication_date = str(raw.get("data") or "").strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", publication_date):
            publication_date = _parse_date(publication_date).strftime("%d/%m/%Y")
        return {
            "edition_id": edition_id,
            "edition_number": str(raw.get("numero") or edition_id),
            "publication_date": publication_date,
            "original_url": self.config.build_download_url(edition_id),
            "file_url": self.config.build_download_url(edition_id),
        }


class WordPressDiaryPortalStrategy(ConfiguredPortalStrategy):
    def search_remote(self, query: str, start_date: str, end_date: str) -> list[dict[str, object]]:
        return self._posts(query=query, start_date=start_date, end_date=end_date)

    def list_editions(self, start_date: str, end_date: str) -> list[dict[str, object]]:
        return self._posts(query="", start_date=start_date, end_date=end_date)

    def resolve_download_url(self, edition_id: str) -> str:
        cached = self._download_urls.get(str(edition_id))
        if cached:
            return cached
        endpoint = urljoin(
            self.config.base_url.rstrip("/") + "/",
            f"{self.config.search_path.strip('/')}/{edition_id}",
        )
        response = self.http.execute(
            "GET",
            endpoint,
            parameters={"_fields": "id,date,link,title,content"},
            headers=dict(self.config.request.get("headers", {})),
            timeout=configured_timeout(self.config.request),
        )
        candidate = self._candidate(response.json())
        if candidate is None or not candidate.get("file_url"):
            raise SourceStructureChangedError("WordPress edition has no public PDF")
        self.remember(candidate)
        return self._download_urls[str(edition_id)]

    def _posts(self, *, query: str, start_date: str, end_date: str) -> list[dict[str, object]]:
        self._discovery_warning = None
        endpoint = self.config.endpoint()
        per_page = int(self.config.request.get("per_page", 100))
        max_pages = int(self.config.request.get("max_pages", 20))
        start_date_value = _parse_date(start_date)
        end_date_value = _parse_date(end_date)
        inclusive_days = (end_date_value.date() - start_date_value.date()).days + 1
        start = start_date_value.strftime("%Y-%m-%dT00:00:00")
        end = end_date_value.strftime("%Y-%m-%dT23:59:59")
        max_pdf_fallback_days = int(self.config.request.get("max_pdf_fallback_days", 31))
        page = 1
        results: list[dict[str, object]] = []
        while page <= max_pages:
            params: dict[str, object] = {
                "categories": self.config.request["category_id"],
                "after": start,
                "before": end,
                "per_page": per_page,
                "page": page,
                "_fields": "id,date,link,title,content",
            }
            if query.strip():
                params["search"] = query
            response = self.http.execute(
                "GET",
                endpoint,
                parameters=params,
                headers=dict(self.config.request.get("headers", {})),
                timeout=configured_timeout(self.config.request),
            )
            payload = response.json()
            if not isinstance(payload, list):
                raise SourceStructureChangedError("WordPress search did not return a post list")
            for raw in payload:
                candidate = self._candidate(raw)
                if candidate:
                    if query.strip() and normalize_name(query) not in normalize_name(
                        str(candidate.get("content_text") or "")
                    ):
                        if inclusive_days > max_pdf_fallback_days:
                            self._discovery_warning = (
                                "Busca histórica de Guaraí cobriu os atos com texto oficial "
                                "indexável; PDFs sem texto HTML exigem indexação em lote."
                            )
                            continue
                        candidate.pop("content_text", None)
                    results.append(self.remember(candidate))
            total_pages = int(response.headers.get("X-WP-TotalPages", 1))
            if page >= max_pages and total_pages > page:
                self._discovery_warning = (
                    f"Busca de Guaraí atingiu o limite configurado de {max_pages} páginas; "
                    "o restante exige indexação em lote."
                )
            if page >= total_pages or len(payload) < per_page:
                break
            page += 1
        return results

    def _candidate(self, raw: object) -> dict[str, object] | None:
        if not isinstance(raw, dict):
            return None
        edition_id = str(raw.get("id") or "").strip()
        publication_date = str(raw.get("date") or "")[:10]
        title = str(_nested(raw, "title.rendered") or "")
        content = str(_nested(raw, "content.rendered") or "")
        link = str(raw.get("link") or "")
        file_match = re.search(r"href=[\"']([^\"']+\.pdf(?:\?[^\"']*)?)[\"']", content, re.IGNORECASE)
        number_match = re.search(r"Edi[cç][aã]o(?:\s+Ordin[aá]ria)?\s+([\d.]+)", title, re.IGNORECASE)
        if not edition_id or not publication_date or not link:
            return None
        return {
            "edition_id": edition_id,
            "edition_number": (
                number_match.group(1).replace(".", "") if number_match else edition_id
            ),
            "publication_date": publication_date,
            "original_url": link,
            "file_url": file_match.group(1) if file_match else link,
            "content_text": _strip_html(content),
        }


class SigpubPortalStrategy(ConfiguredPortalStrategy):
    def __init__(
        self,
        config: SourceConfigDefinition,
        http: HttpStrategy,
        session: requests.Session | None = None,
    ) -> None:
        super().__init__(config, http)
        self._session = session or requests.Session()

    def search_remote(self, query: str, start_date: str, end_date: str) -> list[dict[str, object]]:
        if not query.strip():
            return []
        start = _parse_date(start_date)
        end = _parse_date(end_date)
        if end.date() < start.date():
            raise ValueError("SIGPub end_date must be on or after start_date")
        max_range_days = max(1, int(self.config.request.get("max_range_days", 180)))
        token = self._load_search_token()
        current = start
        results: list[dict[str, object]] = []
        seen: set[str] = set()
        while current.date() <= end.date():
            window_end = min(current + timedelta(days=max_range_days - 1), end)
            for item in self._search_window(query, current, window_end, token):
                key = str(item.get("edition_id") or item.get("content_url") or "")
                if key and key not in seen:
                    seen.add(key)
                    results.append(item)
            current = window_end + timedelta(days=1)
        return results

    def _load_search_token(self) -> str:
        initial = self._request("GET", self.config.endpoint())
        token_match = re.search(
            r'name="busca_avancada\[_token\]"\s+value="([^"]+)"',
            initial.text,
            flags=re.IGNORECASE,
        )
        if not token_match:
            raise SourceStructureChangedError("SIGPub search token was not found")
        return token_match.group(1)

    def _search_window(
        self,
        query: str,
        start_date: datetime,
        end_date: datetime,
        token: str,
    ) -> list[dict[str, object]]:
        search_url = self.config.endpoint()
        params: dict[str, object] = {
            "busca_avancada[page]": 1,
            "busca_avancada[entidadeUsuaria]": self.config.request["entity_id"],
            "busca_avancada[nome_orgao]": "",
            "busca_avancada[titulo]": "",
            "busca_avancada[texto]": query,
            "busca_avancada[dataInicio]": start_date.strftime("%d/%m/%Y"),
            "busca_avancada[dataFim]": end_date.strftime("%d/%m/%Y"),
            "busca_avancada[Enviar]": "Pesquisar",
            "busca_avancada[_token]": token,
        }
        response = self._request("GET", search_url, params=params)
        results: list[dict[str, object]] = []
        seen_page_numbers: set[int] = {1}
        max_pages = int(self.config.request.get("max_pages", 20))

        for _ in range(max_pages):
            results.extend(self._parse_rows(response.text))
            next_page = self._next_page(response.text, seen_page_numbers)
            if not next_page:
                break
            next_url, page_number = next_page
            seen_page_numbers.add(page_number)
            response = self._request("GET", next_url)
        return results

    def preload_candidate_texts(self, items: list[dict[str, object]]) -> None:
        pending = [item for item in items if not str(item.get("content_text") or "").strip()]
        worker_count = min(
            len(pending),
            max(1, int(self.config.request.get("preload_content_workers", 1))),
        )
        if worker_count <= 1:
            return

        def load_copy(item: dict[str, object]) -> dict[str, object]:
            copied = dict(item)
            with requests.Session() as session:
                self._load_candidate_text(copied, session=session)
            return copied

        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = [executor.submit(load_copy, item) for item in pending]
            for item, future in zip(pending, futures):
                try:
                    item.update(future.result())
                except (requests.RequestException, ValueError, SourceStructureChangedError):
                    # SearchService tentará o carregamento normal e registrará a falha
                    # por candidato caso a repetição também não funcione.
                    continue

    def list_editions(self, start_date: str, end_date: str) -> list[dict[str, object]]:
        # SIGPub's filtered publication search is authoritative. A blank query
        # would enumerate every municipal act and is intentionally avoided.
        return []

    def load_candidate_text(self, raw: dict[str, object]) -> str | None:
        return self._load_candidate_text(raw, session=self._session)

    def _load_candidate_text(
        self,
        raw: dict[str, object],
        *,
        session: requests.Session,
    ) -> str | None:
        content_url = str(raw.get("content_url") or raw.get("original_url") or "")
        if not content_url:
            return None
        response = self._request("GET", content_url, session=session)
        final_url = validate_url(str(response.url))
        article_match = re.search(
            r'<div\s+id="materia"[^>]*>(.*?)(?:</article>|<script\b)',
            response.text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if not article_match:
            raise SourceStructureChangedError("SIGPub publication body was not found")
        content = _strip_html(article_match.group(1))
        edition_match = re.search(r"Edi[cç][aã]o\s+(\d+)", content, flags=re.IGNORECASE)
        if edition_match:
            raw["edition_number"] = edition_match.group(1)
        raw["original_url"] = final_url
        raw["file_url"] = final_url
        raw["content_text"] = content
        self._download_urls[str(raw.get("edition_id") or "")] = final_url
        return content

    def resolve_download_url(self, edition_id: str) -> str:
        cached = self._download_urls.get(str(edition_id))
        if not cached:
            raise SourceStructureChangedError("SIGPub publication URL is not loaded")
        return cached

    def _request(
        self,
        method: str,
        url: str,
        *,
        session: requests.Session | None = None,
        **kwargs: object,
    ) -> requests.Response:
        configure_system_trust_store()
        headers = dict(self.config.request.get("headers", {}))
        headers.update(dict(kwargs.pop("headers", {})))
        response = (session or self._session).request(
            method,
            validate_url(url),
            headers=headers,
            timeout=configured_timeout(self.config.request),
            **kwargs,
        )
        response.raise_for_status()
        return response

    def _parse_rows(self, html: str) -> list[dict[str, object]]:
        results: list[dict[str, object]] = []
        for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, flags=re.IGNORECASE | re.DOTALL):
            code_match = re.search(r'/arom/load/([A-F0-9]+)', row, flags=re.IGNORECASE)
            date_match = re.search(r"\b(\d{2})-(\d{2})-(\d{4})\b", _strip_html(row))
            if not code_match or not date_match:
                continue
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, flags=re.IGNORECASE | re.DOTALL)
            code = code_match.group(1).upper()
            content_url = urljoin(self.config.base_url.rstrip("/") + "/", f"arom/load/{code}")
            results.append(
                {
                    "edition_id": code,
                    "edition_number": code,
                    "publication_date": f"{date_match.group(1)}/{date_match.group(2)}/{date_match.group(3)}",
                    "title": _strip_html(cells[1]) if len(cells) > 1 else "",
                    "organization": _strip_html(cells[2]) if len(cells) > 2 else "",
                    "content_url": content_url,
                    "original_url": content_url,
                    "file_url": content_url,
                }
            )
        return results

    def _next_page(self, html: str, seen_pages: set[int]) -> tuple[str, int] | None:
        candidates: list[tuple[int, str]] = []
        for href, _label in re.findall(
            r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            html,
            flags=re.IGNORECASE | re.DOTALL,
        ):
            decoded = unescape(href)
            page_match = re.search(
                r"busca_avancada(?:%5B|\[)page(?:%5D|\])=(\d+)",
                decoded,
                flags=re.IGNORECASE,
            )
            if not page_match:
                continue
            page_number = int(page_match.group(1))
            if page_number in seen_pages:
                continue
            next_url = urljoin(self.config.base_url.rstrip("/") + "/", decoded)
            try:
                validate_url(next_url)
            except ValueError:
                continue
            candidates.append((page_number, next_url))
        if candidates:
            page_number, next_url = min(candidates)
            return next_url, page_number
        return None


PORTAL_BEHAVIORS = {
    "nucleogov_api": NucleoGovPortalStrategy,
    "sjc_portal": SjcPortalStrategy,
    "wordpress_diary": WordPressDiaryPortalStrategy,
    "sigpub_portal": SigpubPortalStrategy,
}


def build_portal_strategy(
    config: SourceConfigDefinition,
    http: HttpStrategy,
) -> ConfiguredPortalStrategy | None:
    strategy_type = PORTAL_BEHAVIORS.get(config.behavior)
    return strategy_type(config, http) if strategy_type else None
