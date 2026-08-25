from __future__ import annotations

import re
from html import unescape
from typing import Any

import requests

from app.core.config import settings
from app.core.exceptions import SourceStructureChangedError
from app.core.security import validate_url
from app.core.tls import configure_system_trust_store


def render_values(values: dict[str, object], context: dict[str, object]) -> dict[str, object]:
    return {
        key: value.format_map(context) if isinstance(value, str) else value
        for key, value in values.items()
    }


class HttpStrategy:
    def execute(
        self, method: str, url: str, *, parameters: dict[str, object], headers: dict[str, str], timeout: int
    ) -> requests.Response:
        configure_system_trust_store()
        kwargs: dict[str, object] = {
            "headers": headers,
            "timeout": timeout,
        }
        kwargs["params" if method.upper() == "GET" else "data"] = parameters
        response = requests.request(method.upper(), validate_url(url), **kwargs)
        response.raise_for_status()
        return response


class HtmlStrategy:
    def parse(self, html: str, config: dict[str, object]) -> list[dict[str, object]]:
        plain = unescape(re.sub(r"<[^>]+>", " ", html))
        zero_results = any(
            re.search(str(pattern), plain, flags=re.IGNORECASE)
            for pattern in config.get("no_results_patterns", [])
        )
        if zero_results and config.get("zero_results_first", False):
            return []

        rows = re.findall(str(config["row_pattern"]), html, flags=re.IGNORECASE | re.DOTALL)
        results: list[dict[str, object]] = []
        for row in rows:
            edition_id_match = re.search(str(config["edition_id_pattern"]), row, flags=re.IGNORECASE)
            row_text = " ".join(unescape(re.sub(r"<[^>]+>", " ", row)).split())
            date_match = re.search(str(config["date_pattern"]), row_text, flags=re.IGNORECASE)
            if not edition_id_match or not date_match:
                continue
            edition_id = edition_id_match.group(1)
            before_date = row_text.split(date_match.group(1), 1)[0]
            numbers = re.findall(str(config["edition_number_pattern"]), before_date, flags=re.IGNORECASE)
            numbers = [value for value in numbers if value != edition_id]
            if not numbers:
                continue
            results.append({
                "edition_id": edition_id,
                "edition_number": numbers[-1],
                "publication_date": date_match.group(1),
            })
        if results:
            return results
        if zero_results:
            return []
        raise SourceStructureChangedError(
            "Configured HTML source has neither recognized rows nor an explicit zero-results marker"
        )


class JsonStrategy:
    def parse(self, payload: object, config: dict[str, object]) -> list[dict[str, object]]:
        items = self._path(payload, str(config["items_path"]))
        if not isinstance(items, list):
            raise SourceStructureChangedError("Configured JSON items_path did not resolve to a list")
        fields = dict(config.get("fields", {}))
        results: list[dict[str, object]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            normalized = {target: self._path(item, str(path)) for target, path in fields.items()}
            if normalized.get("edition_id"):
                results.append(normalized)
        return results

    @staticmethod
    def _path(value: object, path: str) -> Any:
        current: Any = value
        for part in path.split("."):
            if not part:
                continue
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
        return current


class PdfStrategy:
    def download(self, url: str, *, headers: dict[str, str], timeout: int) -> bytes:
        configure_system_trust_store()
        response = requests.get(validate_url(url), headers=headers, timeout=timeout)
        response.raise_for_status()
        if not response.content.startswith(b"%PDF"):
            raise SourceStructureChangedError("Configured download did not return a PDF")
        return response.content


def configured_timeout(request_config: dict[str, object]) -> int:
    raw = int(request_config.get("timeout", settings.adapter_timeout_seconds))
    return max(1, min(raw, 120))
