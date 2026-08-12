from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import requests

ROOT_HOST = "acessoainformacao.gurupiprev.to.gov.br"
PAGES = (
    "https://gurupiprev.to.gov.br/",
    "https://acessoainformacao.gurupiprev.to.gov.br/cidadao/legislacao/portarias",
    "https://acessoainformacao.gurupiprev.to.gov.br/cidadao/outras_informacoes/acesso_automatizado",
)
USER_AGENT = "WebCash-DiariosOficiais/0.2 (+auditoria de fontes publicas)"
KEYWORDS = (
    "api",
    "ajax",
    "portaria",
    "legislacao",
    "documento",
    "arquivo",
    "download",
    "aposentadoria",
    "pensao",
    "pensão",
)


class PublicHTMLParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.links: list[str] = []
        self.forms: list[dict[str, object]] = []
        self._current_form: dict[str, object] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key.lower(): value for key, value in attrs if value is not None}
        tag = tag.lower()

        if tag in {"a", "script", "link", "form"}:
            value = attrs_dict.get("href") or attrs_dict.get("src") or attrs_dict.get("action")
            if value:
                self.links.append(urljoin(self.base_url, value))

        if tag == "form":
            self._current_form = {
                "action": urljoin(self.base_url, attrs_dict.get("action") or self.base_url),
                "method": (attrs_dict.get("method") or "GET").upper(),
                "fields": [],
            }
            self.forms.append(self._current_form)

        if tag in {"input", "select", "textarea"} and self._current_form is not None:
            name = attrs_dict.get("name")
            if name:
                fields = self._current_form["fields"]
                assert isinstance(fields, list)
                fields.append(name)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "form":
            self._current_form = None


def _interesting_urls(html: str, base_url: str, parsed_links: list[str]) -> list[str]:
    candidates = list(parsed_links)
    candidates.extend(
        urljoin(base_url, match)
        for match in re.findall(
            r"(?i)[\"']((?:https?://|/)[^\"'<>\s]{3,})[\"']",
            html,
        )
    )

    result: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        candidate = candidate.replace("&amp;", "&")
        parsed = urlparse(candidate)
        if parsed.scheme not in {"http", "https"}:
            continue
        hostname = (parsed.hostname or "").lower()
        if hostname not in {"gurupiprev.to.gov.br", ROOT_HOST}:
            continue
        lower = candidate.lower()
        if not any(keyword in lower for keyword in KEYWORDS):
            continue
        if candidate in seen:
            continue
        seen.add(candidate)
        result.append(candidate)
    return sorted(result)


def _probe(url: str) -> None:
    print("PAGE_BEGIN")
    print(f"URL: {url}")
    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            },
            timeout=30,
            allow_redirects=True,
        )
    except requests.RequestException as exc:
        print("STATUS: REQUEST_ERROR")
        print(f"ERROR_TYPE: {type(exc).__name__}")
        print(f"ERROR: {exc}")
        print("PAGE_END")
        return

    print(f"STATUS_CODE: {response.status_code}")
    print(f"FINAL_URL: {response.url}")
    print(f"CONTENT_TYPE: {response.headers.get('Content-Type', '')}")
    print(f"BYTES: {len(response.content)}")

    # Não tenta contornar bloqueios. Registra o status e encerra a análise da rota.
    if response.status_code in {401, 403, 429}:
        print("ACCESS_STATUS: PUBLIC_REQUEST_BLOCKED_OR_RATE_LIMITED")
        print("BYPASS_ATTEMPTED: False")
        print("PAGE_END")
        return

    try:
        response.raise_for_status()
    except requests.RequestException as exc:
        print("ACCESS_STATUS: HTTP_ERROR")
        print(f"ERROR: {exc}")
        print("PAGE_END")
        return

    content_type = (response.headers.get("Content-Type") or "").lower()
    if "json" in content_type:
        print("ACCESS_STATUS: PUBLIC_JSON")
        print("BODY_SAMPLE_BEGIN")
        print(response.text[:5000])
        print("BODY_SAMPLE_END")
        print("PAGE_END")
        return

    parser = PublicHTMLParser(response.url)
    parser.feed(response.text)
    interesting = _interesting_urls(response.text, response.url, parser.links)

    print("ACCESS_STATUS: PUBLIC_HTML")
    print(f"FORMS: {len(parser.forms)}")
    for index, form in enumerate(parser.forms, start=1):
        print(f"FORM_{index}: {form}")

    print(f"INTERESTING_URLS: {len(interesting)}")
    for index, item in enumerate(interesting, start=1):
        print(f"URL_{index}: {item}")

    api_markers = sorted(
        set(
            match
            for match in re.findall(
                r"(?i)(?:/api/[a-z0-9_./?=&%-]+|/ajax/[a-z0-9_./?=&%-]+|wp-json/[a-z0-9_./?=&%-]+)",
                response.text,
            )
        )
    )
    print(f"API_MARKERS: {len(api_markers)}")
    for index, marker in enumerate(api_markers, start=1):
        print(f"API_MARKER_{index}: {marker}")

    text = " ".join(response.text.split()).lower()
    print(f"MENTIONS_APOSENTADORIA: {'aposentadoria' in text}")
    print(f"MENTIONS_PENSAO: {'pensão' in text or 'pensao' in text}")
    print("PAGE_END")


def main() -> int:
    print("TARGET: GURUPI_PREV_TRANSPARENCY")
    print("MODE: PUBLIC_READ_ONLY_PROBE")
    print("BYPASS_ATTEMPTED: False")
    for page in PAGES:
        _probe(page)
    print("RESULT: GURUPIPREV_PUBLIC_SURFACE_PROBED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
