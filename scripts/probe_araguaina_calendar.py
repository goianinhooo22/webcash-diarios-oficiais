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
USER_AGENT = "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"
ROUTE_MARKERS = (
    "/diario-oficial",
    "/diario-oficial/buscar-diarios",
    "/diario-oficial/buscar-materias",
    "/diario-oficial/visualizar/",
)


def _allowed(url: str) -> bool:
    return (urlparse(url).hostname or "").lower() == "diariooficial.araguaina.to.gov.br"


def _fetch(url: str) -> str:
    response = requests.get(
        validate_url(url),
        headers={"User-Agent": USER_AGENT},
        timeout=max(settings.adapter_timeout_seconds, 30),
    )
    response.raise_for_status()
    return response.text


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _discover_diary_lazy_chunks(entry_text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for marker in ROUTE_MARKERS:
        start = 0
        while True:
            index = entry_text.find(marker, start)
            if index < 0:
                break
            before = max(0, index - 1800)
            after = min(len(entry_text), index + 2600)
            context = entry_text[before:after]
            for filename in re.findall(r'import\("\./([A-Za-z0-9_.-]+\.js)"\)', context):
                found[filename] = urljoin(BASE_URL, f"js/{filename}")
            start = index + len(marker)
    return found


def _api_calls(text: str, filename: str) -> list[str]:
    calls: list[str] = []
    for match in re.finditer(r"\.\s*(get|post)\s*\(", text, flags=re.IGNORECASE):
        start = max(0, match.start() - 240)
        end = min(len(text), match.start() + 900)
        snippet = " ".join(unescape(text[start:end]).split())
        low = snippet.lower()
        if any(term in low for term in ("diario", "edicao", "data", "mes", "ano", "calend", "publico/")):
            calls.append(f"{filename} :: {snippet}")
    return _unique(calls)


def _route_strings(text: str, filename: str) -> list[str]:
    routes: list[str] = []
    for value in re.findall(r"[\"']([^\"']{1,260})[\"']", text):
        compact = " ".join(unescape(value).split())
        low = compact.lower()
        if any(term in low for term in ("diario", "edicao", "calend")) and (
            compact.startswith("/") or compact.startswith("publico/")
        ):
            routes.append(f"{filename} :: {compact}")
    return _unique(routes)


def _param_contexts(text: str, filename: str) -> list[str]:
    contexts: list[str] = []
    for term in ("mes", "ano", "data_inicio", "data_fim", "dataInicial", "dataFinal", "page", "per_page"):
        start = 0
        lower = text.lower()
        needle = term.lower()
        while True:
            index = lower.find(needle, start)
            if index < 0:
                break
            left = max(0, index - 220)
            right = min(len(text), index + 480)
            snippet = " ".join(unescape(text[left:right]).split())
            low = snippet.lower()
            if any(token in low for token in ("params", ".get(", ".post(", "/publico/", "diario")):
                contexts.append(f"{filename} :: {term} :: {snippet}")
            start = index + len(needle)
    return _unique(contexts)


def main() -> int:
    configure_system_trust_store()
    print(f"PORTAL: {BASE_URL}")

    try:
        home = _fetch(BASE_URL)
    except Exception as exc:
        print(f"HOME_ERROR: {type(exc).__name__}: {exc}")
        return 1

    entry_urls = _unique(
        [
            urljoin(BASE_URL, unescape(src))
            for src in re.findall(
                r"src\s*=\s*[\"']([^\"']+\.js(?:\?[^\"']*)?)[\"']",
                home,
                flags=re.IGNORECASE,
            )
            if _allowed(urljoin(BASE_URL, unescape(src)))
        ]
    )

    lazy_chunks: dict[str, str] = {}
    for entry_url in entry_urls:
        try:
            entry_text = _fetch(entry_url)
        except Exception as exc:
            print(f"ENTRY_ERROR: {entry_url} :: {type(exc).__name__}: {exc}")
            continue
        lazy_chunks.update(_discover_diary_lazy_chunks(entry_text))

    print("DIARY_LAZY_CHUNKS_BEGIN")
    for name, url in sorted(lazy_chunks.items()):
        print(f"{name} :: {url}")
    print("DIARY_LAZY_CHUNKS_END")

    module_texts: dict[str, str] = {}
    for name, url in lazy_chunks.items():
        try:
            module_texts[name] = _fetch(url)
        except Exception as exc:
            print(f"CHUNK_ERROR: {name} :: {type(exc).__name__}: {exc}")

    print("API_CALLS_BEGIN")
    api_calls: list[str] = []
    for name, text in module_texts.items():
        api_calls.extend(_api_calls(text, name))
    for item in _unique(api_calls)[:40]:
        print(item)
    print("API_CALLS_END")

    print("PARAM_CONTEXTS_BEGIN")
    params: list[str] = []
    for name, text in module_texts.items():
        params.extend(_param_contexts(text, name))
    for item in _unique(params)[:40]:
        print(item)
    print("PARAM_CONTEXTS_END")

    print("ROUTE_STRINGS_BEGIN")
    routes: list[str] = []
    for name, text in module_texts.items():
        routes.extend(_route_strings(text, name))
    for item in _unique(routes)[:40]:
        print(item)
    print("ROUTE_STRINGS_END")

    if not module_texts:
        print("RESULT: NO_DIARY_LAZY_MODULES_FETCHED")
        return 2

    print("RESULT: FOCUSED_DIARY_LAZY_MODULES_ANALYZED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
