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
INTEREST_TERMS = (
    "calendario",
    "calendário",
    "diarioscalendario",
    "getdiarios",
    "setdiarios",
    "mes",
    "ano",
    "diario-oficial",
    "diariooficial",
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


def _contexts(text: str, filename: str) -> list[str]:
    found: list[str] = []
    lower = text.lower()
    for term in INTEREST_TERMS:
        start_at = 0
        while True:
            index = lower.find(term.lower(), start_at)
            if index < 0:
                break
            start = max(0, index - 450)
            end = min(len(text), index + 1200)
            snippet = " ".join(unescape(text[start:end]).split())
            if any(token in snippet.lower() for token in (".get(", ".post(", "/publico/", "/diario", "calend")):
                found.append(f"{filename} :: {term} :: {snippet}")
            start_at = index + max(1, len(term))
    return _unique(found)


def _api_call_contexts(text: str, filename: str) -> list[str]:
    found: list[str] = []
    for match in re.finditer(r"\.(get|post)\s*\(", text, flags=re.IGNORECASE):
        start = max(0, match.start() - 350)
        end = min(len(text), match.start() + 1100)
        snippet = " ".join(unescape(text[start:end]).split())
        low = snippet.lower()
        if any(term in low for term in ("diario", "calend", "mes", "ano", "edicao")):
            found.append(f"{filename} :: {snippet}")
    return _unique(found)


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

    entry_texts: dict[str, str] = {}
    chunk_urls: dict[str, str] = {}

    for entry_url in entry_urls:
        try:
            text = _fetch(entry_url)
        except Exception as exc:
            print(f"ENTRY_ERROR: {entry_url} :: {type(exc).__name__}: {exc}")
            continue
        entry_name = Path(urlparse(entry_url).path).name
        entry_texts[entry_name] = text

        for rel in re.findall(r"(?:\./)?js/[A-Za-z0-9_.-]+\.js", text):
            rel = rel.removeprefix("./")
            url = urljoin(BASE_URL, rel)
            filename = Path(urlparse(url).path).name
            low = filename.lower()
            if any(term in low for term in ("calend", "diario", "busca", "docapi")):
                chunk_urls[filename] = url

    print("CANDIDATE_CHUNKS_BEGIN")
    for name, url in sorted(chunk_urls.items()):
        print(f"{name} :: {url}")
    print("CANDIDATE_CHUNKS_END")

    module_texts: dict[str, str] = {}
    for name, url in chunk_urls.items():
        try:
            module_texts[name] = _fetch(url)
        except Exception as exc:
            print(f"CHUNK_ERROR: {name} :: {type(exc).__name__}: {exc}")

    print("CALENDAR_CONTEXTS_BEGIN")
    contexts: list[str] = []
    for name, text in {**entry_texts, **module_texts}.items():
        contexts.extend(_contexts(text, name))
    for value in _unique(contexts)[:80]:
        print(value)
    print("CALENDAR_CONTEXTS_END")

    print("API_CALL_CONTEXTS_BEGIN")
    calls: list[str] = []
    for name, text in {**entry_texts, **module_texts}.items():
        calls.extend(_api_call_contexts(text, name))
    for value in _unique(calls)[:60]:
        print(value)
    print("API_CALL_CONTEXTS_END")

    all_text = "\n".join(list(entry_texts.values()) + list(module_texts.values()))
    routes = _unique(
        [
            " ".join(unescape(value).split())
            for value in re.findall(r"[\"']([^\"']{1,240})[\"']", all_text)
            if any(term in value.lower() for term in ("diario", "calend"))
            and ("/" in value or "publico" in value.lower())
        ]
    )
    print("ROUTE_HINTS_BEGIN")
    for route in routes[:80]:
        print(route)
    print("ROUTE_HINTS_END")

    print("RESULT: CALENDAR_API_HINTS_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
