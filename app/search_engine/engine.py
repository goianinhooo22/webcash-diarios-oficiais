from __future__ import annotations

from datetime import datetime
from time import perf_counter
from urllib.parse import urlencode

import requests

from app.adapters.base import BaseDiarioAdapter
from app.search_engine.config import SourceConfigDefinition
from app.search_engine.portals import build_portal_strategy
from app.search_engine.strategies import (
    HtmlStrategy, HttpStrategy, JsonStrategy, PdfStrategy, configured_timeout, render_values,
)


class DynamicSearchEngine(BaseDiarioAdapter):
    def __init__(
        self,
        config: SourceConfigDefinition,
        *,
        http: HttpStrategy | None = None,
        pdf: PdfStrategy | None = None,
        exceptional_adapter: BaseDiarioAdapter | None = None,
    ) -> None:
        config.assert_valid()
        self.config = config
        self._http = http or HttpStrategy()
        self._pdf = pdf or PdfStrategy()
        self._exceptional = exceptional_adapter
        self._portal = build_portal_strategy(config, self._http)
        delegate = self._portal or self._exceptional
        self.remote_search_authoritative = bool(
            config.request.get(
                "remote_search_authoritative",
                getattr(delegate, "remote_search_authoritative", False),
            )
        )
        self.stop_after_first_success = bool(
            config.request.get(
                "stop_after_first_success",
                getattr(delegate, "stop_after_first_success", False),
            )
        )
        self.supports_query_variants = bool(
            config.request.get(
                "supports_query_variants",
                getattr(delegate, "supports_query_variants", True),
            )
        )
        self.local_fallback_only = bool(
            config.request.get(
                "local_fallback_only",
                getattr(delegate, "local_fallback_only", False),
            )
        )
        self.max_remote_range_days = config.request.get(
            "max_remote_range_days",
            getattr(delegate, "max_remote_range_days", None),
        )
        if config.behavior != "generic" and exceptional_adapter is None and self._portal is None:
            raise ValueError(f"Behavior {config.behavior} requires an exceptional adapter")

    def get_source_info(self) -> dict[str, object]:
        return {
            "id": self.config.source_id,
            "code": self.config.source_id,
            "name": self.config.name,
            "city": self.config.city,
            "state": self.config.state,
            "entity_type": self.config.entity_type,
            "official_url": self.config.base_url,
            # Compatibility: callers and persisted rows already use this name.
            "adapter_name": self.config.legacy_adapter_name,
            "active": self.config.enabled,
            "status": "ACTIVE" if self.config.enabled else "INACTIVE",
            "engine": "dynamic",
            "config_version": self.config.version,
            "behavior": self.config.behavior,
        }

    def search_remote(self, query: str, start_date: str, end_date: str, html_text: str | None = None) -> list[dict[str, object]]:
        if self._exceptional is not None:
            return self._exceptional.search_remote(query, start_date, end_date, html_text=html_text)
        if self._portal is not None:
            return self._portal.search_remote(query, start_date, end_date)
        return self._query({"query": query, "start_date": start_date, "end_date": end_date}, listing=False, raw=html_text)

    def list_editions(self, start_date: str, end_date: str, html_text: str | None = None) -> list[dict[str, object]]:
        if self._exceptional is not None:
            return self._exceptional.list_editions(start_date, end_date, html_text=html_text)
        if self._portal is not None:
            return self._portal.list_editions(start_date, end_date)
        return self._query({"query": "", "start_date": start_date, "end_date": end_date}, listing=True, raw=html_text)

    def _query(self, context: dict[str, object], *, listing: bool, raw: str | None) -> list[dict[str, object]]:
        context = self._format_context_dates(context)
        params_key = "list_params" if listing else "search_params"
        params = render_values(dict(self.config.request.get(params_key, {})), context)
        endpoint = self.config.endpoint(listing=listing)
        if raw is None:
            response = self._http.execute(
                self.config.transport,
                endpoint,
                parameters=params,
                headers=dict(self.config.request.get("headers", {})),
                timeout=configured_timeout(self.config.request),
            )
            raw_payload: object = response.json() if self.config.parser.upper() == "JSON" else response.text
        else:
            raw_payload = raw

        if self.config.parser.upper() == "JSON":
            if isinstance(raw_payload, str):
                import json
                raw_payload = json.loads(raw_payload)
            parsed = JsonStrategy().parse(raw_payload, self.config.parsing)
        else:
            parsed = HtmlStrategy().parse(str(raw_payload), self.config.parsing)

        query_url = endpoint
        if self.config.transport.upper() == "GET" and params:
            query_url = f"{endpoint}?{urlencode(params)}"
        return [self._enrich(item, query_url) for item in parsed]

    def _format_context_dates(self, context: dict[str, object]) -> dict[str, object]:
        formats = list(self.config.request.get("date_input_formats", []))
        output = self.config.request.get("date_output_format")
        if not formats or not output:
            return context
        converted = dict(context)
        for key in ("start_date", "end_date"):
            raw = str(context[key])
            for date_format in formats:
                try:
                    converted[key] = datetime.strptime(raw, str(date_format)).strftime(str(output))
                    break
                except ValueError:
                    continue
            else:
                raise ValueError(f"Invalid configured date: {raw}")
        return converted

    def _enrich(self, item: dict[str, object], original_url: str) -> dict[str, object]:
        edition_id = str(item.get("edition_id") or "")
        return {
            **item,
            "original_url": item.get("original_url") or original_url,
            "file_url": item.get("file_url") or self.config.build_download_url(edition_id),
        }

    def normalize_metadata(self, raw: dict[str, object]) -> dict[str, object]:
        if self._exceptional is not None:
            return self._exceptional.normalize_metadata(raw)
        publication_date = raw.get("publication_date")
        if isinstance(publication_date, str) and publication_date:
            publication_date = datetime.strptime(publication_date, str(self.config.normalization.get("date_format", "%d/%m/%Y")))
        return {
            "edition_number": str(raw.get("edition_number") or "").strip(),
            "publication_date": publication_date,
            "original_url": raw.get("original_url"),
            "file_url": raw.get("file_url"),
            "edition_id": str(raw.get("edition_id") or "").strip(),
        }

    def get_edition_metadata(self, edition_id: str) -> dict[str, object]:
        if self._exceptional is not None:
            return self._exceptional.get_edition_metadata(edition_id)
        return {"id": edition_id, "download_url": self._resolve_download_url(edition_id)}

    def download_edition(self, edition_id: str) -> bytes:
        if self._exceptional is not None:
            return self._exceptional.download_edition(edition_id)
        return self._pdf.download(
            self._resolve_download_url(edition_id),
            headers=dict(self.config.request.get("headers", {})),
            timeout=max(30, configured_timeout(self.config.request)),
        )

    def extract_publication_urls(self, edition_id: str) -> list[str]:
        if self._exceptional is not None:
            return self._exceptional.extract_publication_urls(edition_id)
        return [self._resolve_download_url(edition_id)]

    def load_candidate_text(self, raw: dict[str, object]) -> str | None:
        if self._exceptional is not None:
            return self._exceptional.load_candidate_text(raw)
        if self._portal is not None:
            return self._portal.load_candidate_text(raw)
        return None

    def get_discovery_warning(self) -> str | None:
        delegate = self._portal or self._exceptional
        loader = getattr(delegate, "get_discovery_warning", None)
        if not callable(loader):
            return None
        return str(loader() or "").strip() or None

    def preload_candidate_texts(self, items: list[dict[str, object]]) -> None:
        delegate = self._portal or self._exceptional
        preloader = getattr(delegate, "preload_candidate_texts", None)
        if callable(preloader):
            preloader(items)

    def _resolve_download_url(self, edition_id: str) -> str:
        if self._portal is not None:
            return self._portal.resolve_download_url(edition_id)
        return self.config.build_download_url(edition_id)

    def validate_connection(self) -> bool:
        return self.get_health()["status"] == "OK"

    def get_health(self) -> dict[str, object]:
        if self._exceptional is not None:
            return {
                **self._exceptional.get_health(),
                "engine": "dynamic",
                "config_version": self.config.version,
                "behavior": self.config.behavior,
            }
        started = perf_counter()
        checked_at = datetime.utcnow().isoformat()
        try:
            response = self._http.execute(
                "GET", self.config.base_url, parameters={},
                headers=dict(self.config.request.get("headers", {})),
                timeout=configured_timeout(self.config.request),
            )
            valid = bool(response.content)
            return {
                "status": "OK" if valid else "ERROR", "last_checked_at": checked_at,
                "last_success": checked_at if valid else None,
                "last_failure": None if valid else "Empty source response",
                "consecutive_failures": 0 if valid else 1,
                "response_time": round((perf_counter() - started) * 1000, 2),
                "structure_valid": valid, "tls_verification": "system_trust_store",
                "engine": "dynamic", "config_version": self.config.version,
            }
        except (requests.RequestException, ValueError) as exc:
            return {
                "status": "ERROR", "last_checked_at": checked_at, "last_success": None,
                "last_failure": str(exc), "consecutive_failures": 1, "response_time": None,
                "structure_valid": False, "tls_verification": "system_trust_store",
                "engine": "dynamic", "config_version": self.config.version,
            }
