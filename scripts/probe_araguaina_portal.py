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


def _print_strings(label: str, source_url: str, text: str) -> list[str]:
    keywords = (
        "diario",
        "materia",
        "busca",
        "buscar",
        "pesquis",
        "edicao",
        "data",
        "arquivo",
        "pdf",
        "publico",
        "api",
    )
    strings: list[str] = []
    for candidate in re.findall(r"[\"']([^\"']{1,500})[\"']", text):
        compact = " ".join(unescape(candidate).split())
        lower = compact.lower()
        if any(keyword in lower for keyword in keywords):
            strings.append(compact)

    print(f"{label}_BEGIN")
    for item in _unique(strings)[:250]:
        print(f"{source_url} :: {item}")
    print(f"{label}_END")
    return _unique(strings)


def _discover_chunk_urls(index_text: str) -> list[str]:
    """Resolve imports do Vite a partir da raiz do site, não do arquivo /js/index.*.

    O bundle contém strings como ``js/diario-XYZ.js``. Resolver isso contra
    ``/js/index-XYZ.js`` criava incorretamente ``/js/js/...``.
    """
    chunks: list[str] = []
    for match in re.findall(r"(?:\./)?(?:js|assets)/[A-Za-z0-9_.-]+\.js", index_text):
        relative = match.removeprefix("./")
        url = urljoin(BASE_URL, relative)
        if _allowed_probe_host(url):
            chunks.append(url)
    return _unique(chunks)


def _http_call_contexts(text: str) -> list[str]:
    contexts: list[str] = []
    patterns = (
        r"\.(?:get|post|put|patch|delete)\s*\(",
        r"(?:axios|api|http|client)\.(?:get|post|put|patch|delete)\s*\(",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            start = max(0, match.start() - 300)
            end = min(len(text), match.start() + 900)
            snippet = " ".join(unescape(text[start:end]).split())
            if any(
                term in snippet.lower()
                for term in ("diario", "materia", "edicao", "arquivo", "pdf", "buscar", "data")
            ):
                contexts.append(snippet)
    return _unique(contexts)


def main() -> int:
    configure_system_trust_store()
    print(f"PORTAL: {BASE_URL}")
    print(f"API_BASE_HINT: {API_BASE_URL}")

    try:
        response = _fetch(BASE_URL)
    except Exception as exc:
        print("STATUS: ERROR")
        print(f"ERROR_TYPE: {type(exc).__name__}")
        print(f"ERROR: {exc}")
        return 1

    html = response.text
    print("STATUS: OK")
    print(f"HTTP_STATUS: {response.status_code}")
    print(f"FINAL_URL: {response.url}")
    print(f"HTML_BYTES: {len(response.content)}")

    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, flags=re.IGNORECASE | re.DOTALL)
    title = " ".join(unescape(title_match.group(1)).split()) if title_match else ""
    print(f"TITLE: {title}")

    scripts = _unique(
        [
            urljoin(response.url, unescape(value))
            for value in re.findall(
                r"src\s*=\s*[\"']([^\"']+\.js(?:\?[^\"']*)?)[\"']",
                html,
                flags=re.IGNORECASE,
            )
            if _allowed_probe_host(urljoin(response.url, unescape(value)))
        ]
    )

    print("ENTRY_SCRIPTS_BEGIN")
    for url in scripts:
        print(url)
    print("ENTRY_SCRIPTS_END")

    all_chunk_urls: list[str] = []

    for script_url in scripts[:20]:
        try:
            script_response = _fetch(script_url)
        except Exception as exc:
            print(f"SCRIPT_ERROR: {script_url} :: {type(exc).__name__}: {exc}")
            continue
        all_chunk_urls.extend(_discover_chunk_urls(script_response.text))
        _print_strings("ENTRY_HINTS", script_url, script_response.text)

    interesting_chunks = [
        url
        for url in _unique(all_chunk_urls)
        if any(term in url.lower() for term in ("diario", "busca", "docapi"))
    ]

    print("DISCOVERED_CHUNKS_BEGIN")
    for url in interesting_chunks:
        print(url)
    print("DISCOVERED_CHUNKS_END")

    api_route_hints: list[str] = []
    http_call_hints: list[str] = []

    for chunk_url in interesting_chunks[:20]:
        try:
            chunk_response = _fetch(chunk_url)
        except Exception as exc:
            print(f"CHUNK_ERROR: {chunk_url} :: {type(exc).__name__}: {exc}")
            continue

        text = chunk_response.text
        print(f"CHUNK_FETCHED: {chunk_url} :: HTTP {chunk_response.status_code} :: BYTES {len(chunk_response.content)}")
        _print_strings("CHUNK_HINTS", chunk_url, text)
        http_call_hints.extend(f"{chunk_url} :: {item}" for item in _http_call_contexts(text))

        route_candidates = re.findall(
            r"[\"']((?:/|publico/|diario[^\"']*/)[^\"']{0,220})[\"']",
            text,
            flags=re.IGNORECASE,
        )
        for route in route_candidates:
            compact = " ".join(unescape(route).split())
            if any(
                term in compact.lower()
                for term in ("diario", "materia", "busca", "edicao", "arquivo", "pdf")
            ):
                api_route_hints.append(compact)

    print("API_ROUTE_HINTS_BEGIN")
    for route in _unique(api_route_hints)[:250]:
        print(route)
    print("API_ROUTE_HINTS_END")

    print("HTTP_CALL_HINTS_BEGIN")
    for item in _unique(http_call_hints)[:120]:
        print(item)
    print("HTTP_CALL_HINTS_END")

    # A raiz retornar 500 não significa indisponibilidade: muitas APIs não têm
    # handler para GET /api/. O probe apenas registra o comportamento.
    try:
        api_response = _fetch(API_BASE_URL)
        print("API_ROOT_BEGIN")
        print(f"STATUS: {api_response.status_code}")
        print(f"FINAL_URL: {api_response.url}")
        print(f"CONTENT_TYPE: {api_response.headers.get('content-type', '')}")
        print(f"BODY_PREVIEW: {' '.join(api_response.text.split())[:1000]}")
        print("API_ROOT_END")
    except Exception as exc:
        print("API_ROOT_BEGIN")
        print(f"ERROR_TYPE: {type(exc).__name__}")
        print(f"ERROR: {exc}")
        print("API_ROOT_END")

    if interesting_chunks or api_route_hints or http_call_hints:
        print("PROBE_RESULT: API_STRUCTURE_HINTS_FOUND")
        return 0

    print("PROBE_RESULT: API_STRUCTURE_NOT_RESOLVED")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
