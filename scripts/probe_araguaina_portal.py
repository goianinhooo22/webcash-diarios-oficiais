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


def _same_official_host(url: str) -> bool:
    return (urlparse(url).hostname or "").lower() == "diariooficial.araguaina.to.gov.br"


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


def main() -> int:
    configure_system_trust_store()
    print(f"PORTAL: {BASE_URL}")

    try:
        response = _fetch(BASE_URL)
    except Exception as exc:
        print(f"STATUS: ERROR")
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

    hrefs = [
        urljoin(response.url, unescape(value))
        for value in re.findall(r"href\s*=\s*[\"']([^\"']+)[\"']", html, flags=re.IGNORECASE)
    ]
    scripts = [
        urljoin(response.url, unescape(value))
        for value in re.findall(r"src\s*=\s*[\"']([^\"']+\.js(?:\?[^\"']*)?)[\"']", html, flags=re.IGNORECASE)
    ]
    forms = [
        urljoin(response.url, unescape(value or ""))
        for value in re.findall(r"<form\b[^>]*action\s*=\s*[\"']([^\"']*)[\"']", html, flags=re.IGNORECASE)
    ]

    official_links = _unique([url for url in hrefs if _same_official_host(url)])
    official_scripts = _unique([url for url in scripts if _same_official_host(url)])
    official_forms = _unique([url for url in forms if _same_official_host(url)])

    interesting_patterns = (
        "diario",
        "arquivo",
        "pesquis",
        "busca",
        "edicao",
        "public",
        "calend",
        "ajax",
        "api",
    )
    interesting_links = [
        url for url in official_links
        if any(pattern in url.lower() for pattern in interesting_patterns)
    ]
    interesting_forms = [
        url for url in official_forms
        if any(pattern in url.lower() for pattern in interesting_patterns)
    ]

    print("INTERESTING_LINKS_BEGIN")
    for url in interesting_links[:80]:
        print(url)
    print("INTERESTING_LINKS_END")

    print("FORMS_BEGIN")
    for url in interesting_forms[:40]:
        print(url)
    print("FORMS_END")

    print("SCRIPTS_BEGIN")
    for url in official_scripts[:40]:
        print(url)
    print("SCRIPTS_END")

    discovered_strings: list[str] = []
    for script_url in official_scripts[:20]:
        try:
            script_response = _fetch(script_url)
        except Exception as exc:
            print(f"SCRIPT_ERROR: {script_url} :: {type(exc).__name__}: {exc}")
            continue

        text = script_response.text
        candidates = re.findall(
            r"[\"']([^\"']*(?:diario|arquivo|pesquis|busca|edicao|public|calend|ajax|api)[^\"']*)[\"']",
            text,
            flags=re.IGNORECASE,
        )
        for candidate in candidates:
            compact = " ".join(unescape(candidate).split())
            if compact and len(compact) <= 300:
                discovered_strings.append(f"{script_url} :: {compact}")

    print("SCRIPT_ENDPOINT_HINTS_BEGIN")
    for item in _unique(discovered_strings)[:120]:
        print(item)
    print("SCRIPT_ENDPOINT_HINTS_END")

    pdf_links = [url for url in official_links if "/arquivo/diariooficial/pdf/" in url.lower()]
    print("PDF_LINKS_BEGIN")
    for url in pdf_links[:40]:
        print(url)
    print("PDF_LINKS_END")

    visual_links = [url for url in official_links if "/diario-oficial/visualizar/" in url.lower()]
    print("VISUAL_LINKS_BEGIN")
    for url in visual_links[:40]:
        print(url)
    print("VISUAL_LINKS_END")

    if interesting_links or interesting_forms or discovered_strings or pdf_links or visual_links:
        print("PROBE_RESULT: STRUCTURE_HINTS_FOUND")
        return 0

    print("PROBE_RESULT: NO_STRUCTURE_HINTS_FOUND")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
