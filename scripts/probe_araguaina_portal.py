from __future__ import annotations

import re
import sys
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import settings
from app.core.security import validate_url
from app.core.tls import configure_system_trust_store


BASE_URL = "https://diariooficial.araguaina.to.gov.br/"
API_BASE_URL = "https://api-araguaina.barcodigital.com.br/api/"
USER_AGENT = "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"
TARGET_CHUNK_TERMS = ("diario", "busca", "docapi")


def _allowed_probe_host(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host in {
        "diariooficial.araguaina.to.gov.br",
        "api-araguaina.barcodigital.com.br",
    }


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _fetch(url: str) -> requests.Response:
    response = requests.get(
        validate_url(url),
        headers={"User-Agent": USER_AGENT},
        timeout=max(settings.adapter_timeout_seconds, 30),
    )
    response.raise_for_status()
    return response


def _discover_chunk_urls(index_text: str) -> list[str]:
    chunks: list[str] = []
    for match in re.findall(r"(?:\./)?(?:js|assets)/[A-Za-z0-9_.-]+\.js", index_text):
        relative = match.removeprefix("./")
        url = urljoin(BASE_URL, relative)
        filename = Path(urlparse(url).path).name.lower()
        if _allowed_probe_host(url) and any(term in filename for term in TARGET_CHUNK_TERMS):
            chunks.append(url)
    return _unique(chunks)


def _quoted_strings(text: str) -> list[str]:
    values: list[str] = []
    for candidate in re.findall(r"[\"']([^\"']{1,350})[\"']", text):
        compact = " ".join(unescape(candidate).split())
        lower = compact.lower()
        if any(
            term in lower
            for term in (
                "diario",
                "materia",
                "edicao",
                "buscar",
                "busca",
                "arquivo",
                "pdf",
                "publico/",
            )
        ):
            values.append(compact)
    return _unique(values)


def _route_hints(text: str) -> list[str]:
    routes: list[str] = []
    for candidate in re.findall(r"[\"']([^\"']{1,250})[\"']", text):
        compact = " ".join(unescape(candidate).split())
        lower = compact.lower()
        if not any(term in lower for term in ("diario", "materia", "edicao", "arquivo", "pdf")):
            continue
        if compact.startswith(("/", "publico/", "diario", "materia")):
            routes.append(compact)
    return _unique(routes)


def _http_call_contexts(text: str) -> list[str]:
    contexts: list[str] = []
    for match in re.finditer(r"\.(get|post|put|patch|delete)\s*\(", text, flags=re.IGNORECASE):
        start = max(0, match.start() - 180)
        end = min(len(text), match.start() + 550)
        snippet = " ".join(unescape(text[start:end]).split())
        lower = snippet.lower()
        if any(term in lower for term in ("diario", "materia", "edicao", "arquivo", "pdf")):
            contexts.append(snippet)
    return _unique(contexts)


def main() -> int:
    configure_system_trust_store()
    print(f"PORTAL: {BASE_URL}")
    print(f"API_BASE_HINT: {API_BASE_URL}")

    try:
        home = _fetch(BASE_URL)
    except Exception as exc:
        print("STATUS: ERROR")
        print(f"ERROR_TYPE: {type(exc).__name__}")
        print(f"ERROR: {exc}")
        return 1

    print("STATUS: OK")
    print(f"HTTP_STATUS: {home.status_code}")

    entry_scripts = _unique(
        [
            urljoin(home.url, unescape(value))
            for value in re.findall(
                r"src\s*=\s*[\"']([^\"']+\.js(?:\?[^\"']*)?)[\"']",
                home.text,
                flags=re.IGNORECASE,
            )
            if _allowed_probe_host(urljoin(home.url, unescape(value)))
        ]
    )

    target_chunks: list[str] = []
    for script_url in entry_scripts:
        try:
            entry = _fetch(script_url)
        except Exception as exc:
            print(f"ENTRY_ERROR: {script_url} :: {type(exc).__name__}: {exc}")
            continue
        target_chunks.extend(_discover_chunk_urls(entry.text))

    target_chunks = _unique(target_chunks)
    print("TARGET_CHUNKS_BEGIN")
    for url in target_chunks:
        print(url)
    print("TARGET_CHUNKS_END")

    all_routes: list[str] = []
    all_calls: list[str] = []
    all_strings: list[str] = []

    for chunk_url in target_chunks:
        try:
            response = _fetch(chunk_url)
        except Exception as exc:
            print(f"CHUNK_ERROR: {chunk_url} :: {type(exc).__name__}: {exc}")
            continue

        print(f"CHUNK_OK: {Path(urlparse(chunk_url).path).name} :: {len(response.content)} bytes")
        for value in _quoted_strings(response.text):
            all_strings.append(f"{Path(urlparse(chunk_url).path).name} :: {value}")
        for route in _route_hints(response.text):
            all_routes.append(f"{Path(urlparse(chunk_url).path).name} :: {route}")
        for call in _http_call_contexts(response.text):
            all_calls.append(f"{Path(urlparse(chunk_url).path).name} :: {call}")

    print("USEFUL_STRINGS_BEGIN")
    for item in _unique(all_strings)[:80]:
        print(item)
    print("USEFUL_STRINGS_END")

    print("API_ROUTE_HINTS_BEGIN")
    for item in _unique(all_routes)[:80]:
        print(item)
    print("API_ROUTE_HINTS_END")

    print("HTTP_CALL_HINTS_BEGIN")
    for item in _unique(all_calls)[:30]:
        print(item)
    print("HTTP_CALL_HINTS_END")

    print("NOTE: GET /api/ pode retornar 500 sem indicar falha das rotas específicas.")
    print("PROBE_RESULT: FOCUSED_API_HINTS_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
