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
from app.core.tls import configure_system_trust_store


BASE_URL = "https://impar.araguaina.to.gov.br/"
PAGES = (
    "ato_aposentadoria_pensao/home",
    "beneficio_concedido/home",
)
USER_AGENT = "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"
KEYWORDS = (
    "ato_aposentadoria_pensao",
    "beneficio_concedido",
    "aposentadoria",
    "pensao",
    "pensão",
    "beneficio",
    "benefício",
    "datatable",
    "ajax",
    "ano",
    "mes",
    "mês",
)


def _validate_impar_url(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in {
        "impar.araguaina.to.gov.br",
        "www.impar.araguaina.to.gov.br",
    }:
        raise ValueError(f"URL fora do host oficial do IMPAR: {url}")
    return url


def _fetch(url: str) -> str:
    response = requests.get(
        _validate_impar_url(url),
        headers={"User-Agent": USER_AGENT},
        timeout=max(settings.adapter_timeout_seconds, 30),
    )
    response.raise_for_status()
    return response.text


def _compact(text: str) -> str:
    return " ".join(unescape(text).split())


def _script_urls(html: str, page_url: str) -> list[str]:
    urls: list[str] = []
    for src in re.findall(r'<script[^>]+src=["\']([^"\']+)["\']', html, flags=re.IGNORECASE):
        absolute = urljoin(page_url, unescape(src))
        try:
            _validate_impar_url(absolute)
        except ValueError:
            continue
        if absolute not in urls:
            urls.append(absolute)
    return urls


def _form_contexts(html: str) -> list[str]:
    contexts: list[str] = []
    for match in re.finditer(r"<form\b[^>]*>", html, flags=re.IGNORECASE):
        start = match.start()
        end_match = re.search(r"</form\s*>", html[match.end():], flags=re.IGNORECASE)
        end = match.end() + (end_match.end() if end_match else 1800)
        snippet = _compact(html[start:min(len(html), end)])
        low = snippet.lower()
        if any(keyword.lower() in low for keyword in KEYWORDS):
            contexts.append(snippet[:3000])
    return list(dict.fromkeys(contexts))


def _interesting_contexts(text: str, label: str) -> list[str]:
    contexts: list[str] = []
    patterns = (
        r"\$\.ajax\s*\(",
        r"\$\.get\s*\(",
        r"\$\.post\s*\(",
        r'''ajax\s*:\s*["']''',
        r'''url\s*:\s*["']''',
        r"fetch\s*\(",
        r"DataTable\s*\(",
        r"datatable\s*\(",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, text, flags=re.IGNORECASE):
            start = max(0, match.start() - 500)
            end = min(len(text), match.start() + 2200)
            snippet = _compact(text[start:end])
            low = snippet.lower()
            if any(keyword.lower() in low for keyword in KEYWORDS):
                contexts.append(f"{label} :: {snippet}")
    return list(dict.fromkeys(contexts))


def _route_strings(text: str, label: str) -> list[str]:
    routes: list[str] = []
    for value in re.findall(r'["\']([^"\']{2,320})["\']', text):
        compact = _compact(value)
        low = compact.lower()
        if any(keyword.lower() in low for keyword in KEYWORDS) and (
            compact.startswith("/")
            or compact.startswith("http")
            or "home" in low
            or "listar" in low
            or "pesquisar" in low
            or "buscar" in low
        ):
            routes.append(f"{label} :: {compact}")
    return list(dict.fromkeys(routes))


def main() -> int:
    configure_system_trust_store()
    fetched_any = False

    for relative in PAGES:
        page_url = urljoin(BASE_URL, relative)
        print(f"PAGE_BEGIN: {page_url}")
        try:
            html = _fetch(page_url)
        except Exception as exc:
            print(f"PAGE_ERROR: {type(exc).__name__}: {exc}")
            print("PAGE_END")
            continue

        fetched_any = True
        print(f"PAGE_BYTES: {len(html.encode('utf-8'))}")

        print("FORMS_BEGIN")
        forms = _form_contexts(html)
        for item in forms[:8]:
            print(item)
        print("FORMS_END")

        scripts = _script_urls(html, page_url)
        print("SCRIPTS_BEGIN")
        for script_url in scripts:
            print(script_url)
        print("SCRIPTS_END")

        all_contexts: list[str] = []
        all_routes: list[str] = []
        all_contexts.extend(_interesting_contexts(html, "INLINE_HTML"))
        all_routes.extend(_route_strings(html, "INLINE_HTML"))

        for script_url in scripts:
            try:
                script_text = _fetch(script_url)
            except Exception as exc:
                print(f"SCRIPT_ERROR: {script_url} :: {type(exc).__name__}: {exc}")
                continue
            label = Path(urlparse(script_url).path).name or script_url
            all_contexts.extend(_interesting_contexts(script_text, label))
            all_routes.extend(_route_strings(script_text, label))

        print("HTTP_CONTEXTS_BEGIN")
        for item in list(dict.fromkeys(all_contexts))[:40]:
            print(item)
        print("HTTP_CONTEXTS_END")

        print("ROUTE_STRINGS_BEGIN")
        for item in list(dict.fromkeys(all_routes))[:40]:
            print(item)
        print("ROUTE_STRINGS_END")
        print("PAGE_END")

    if not fetched_any:
        print("RESULT: IMPAR_PAGES_NOT_FETCHED")
        return 1

    print("RESULT: IMPAR_TABLE_HINTS_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
