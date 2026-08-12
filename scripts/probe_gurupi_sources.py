from __future__ import annotations

import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import settings
from app.core.tls import configure_system_trust_store


USER_AGENT = "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"
TARGETS = (
    (
        "GURUPI_DIARIO",
        "https://diariooficial.gurupi.to.gov.br/diarios-oficiais",
    ),
    (
        "GURUPI_PREV",
        "https://gurupiprev.to.gov.br/",
    ),
    (
        "GURUPI_PREV_API_INFO",
        "https://acessoainformacao.gurupiprev.to.gov.br/cidadao/outras_informacoes/acesso_automatizado",
    ),
    (
        "GURUPI_PREV_PORTARIAS",
        "https://acessoainformacao.gurupiprev.to.gov.br/cidadao/legislacao/portarias",
    ),
)
ALLOWED_HOSTS = {
    "diariooficial.gurupi.to.gov.br",
    "gurupi.to.gov.br",
    "www.gurupi.to.gov.br",
    "gurupiprev.to.gov.br",
    "www.gurupiprev.to.gov.br",
    "acessoainformacao.gurupiprev.to.gov.br",
}
KEYWORDS = (
    "livewire",
    "wire:model",
    "wire:snapshot",
    "wire:initial-data",
    "/api/",
    "api/",
    "publicacoes",
    "diarios-oficiais",
    "storage/diario-oficial",
    ".pdf",
    "calendar",
    "calendario",
    "download",
    "search",
    "pesquisa",
)


class SourceParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.scripts: list[str] = []
        self.links: list[str] = []
        self.forms: list[tuple[str, str]] = []
        self.wire_snapshots: list[str] = []
        self.attributes: list[tuple[str, str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key: value for key, value in attrs if value is not None}
        tag_lower = tag.lower()

        if tag_lower == "script" and attrs_dict.get("src"):
            self.scripts.append(urljoin(self.base_url, attrs_dict["src"]))

        if tag_lower == "a" and attrs_dict.get("href"):
            self.links.append(urljoin(self.base_url, attrs_dict["href"]))

        if tag_lower == "form":
            method = attrs_dict.get("method", "GET").upper()
            action = urljoin(self.base_url, attrs_dict.get("action", self.base_url))
            self.forms.append((method, action))

        for key, value in attrs_dict.items():
            key_lower = key.lower()
            value_lower = value.lower()
            if key_lower == "wire:snapshot":
                self.wire_snapshots.append(value)
            if (
                key_lower.startswith("wire:")
                or "livewire" in value_lower
                or "api" in value_lower
                or "publicacoes" in value_lower
                or ".pdf" in value_lower
                or "download" in value_lower
            ):
                self.attributes.append((tag_lower, key, value))


def _validate_url(url: str) -> str:
    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or hostname not in ALLOWED_HOSTS:
        raise ValueError(f"URL fora dos hosts oficiais permitidos: {url}")
    return url


def _get(url: str) -> requests.Response:
    response = requests.get(
        _validate_url(url),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        },
        timeout=max(settings.adapter_timeout_seconds, 30),
        allow_redirects=True,
    )
    response.raise_for_status()
    return response


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def _print_snapshot(raw_snapshot: str, index: int) -> None:
    print(f"WIRE_SNAPSHOT_{index}_BEGIN")
    decoded = html.unescape(raw_snapshot)
    try:
        payload = json.loads(decoded)
    except json.JSONDecodeError:
        print(f"WIRE_SNAPSHOT_RAW: {decoded[:2500]}")
        print(f"WIRE_SNAPSHOT_{index}_END")
        return

    memo = payload.get("memo") if isinstance(payload, dict) else None
    data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(memo, dict):
        print(f"COMPONENT_NAME: {memo.get('name')}")
        print(f"COMPONENT_PATH: {memo.get('path')}")
        print(f"COMPONENT_METHOD: {memo.get('method')}")
    if isinstance(data, dict):
        print("DATA_KEYS: " + ", ".join(sorted(str(key) for key in data.keys())))
        for key, value in list(data.items())[:30]:
            text = repr(value)
            if len(text) > 500:
                text = text[:500] + "..."
            print(f"DATA_{key}: {text}")
    print(f"WIRE_SNAPSHOT_{index}_END")


def _print_keyword_snippets(body: str) -> None:
    compact = re.sub(r"\s+", " ", body)
    printed: set[str] = set()
    for keyword in KEYWORDS:
        match = re.search(re.escape(keyword), compact, flags=re.IGNORECASE)
        if not match:
            continue
        start = max(0, match.start() - 350)
        end = min(len(compact), match.end() + 700)
        snippet = compact[start:end]
        signature = snippet[:180]
        if signature in printed:
            continue
        printed.add(signature)
        print(f"SNIPPET_{keyword.upper().replace('/', '_')}: {snippet}")


def _interesting_links(links: list[str]) -> list[str]:
    markers = (
        "publicacoes",
        "diarios-oficiais",
        "storage",
        ".pdf",
        "download",
        "api",
        "portaria",
        "aposent",
        "pens",
        "automatizado",
    )
    output: list[str] = []
    for link in links:
        lowered = link.lower()
        if any(marker in lowered for marker in markers):
            output.append(link)
    return _unique(output)


def main() -> int:
    configure_system_trust_store()
    successful = 0

    for label, url in TARGETS:
        print(f"SOURCE_BEGIN: {label}")
        print(f"URL: {url}")
        try:
            response = _get(url)
        except Exception as exc:
            print(f"REQUEST_ERROR: {type(exc).__name__}: {exc}")
            print("SOURCE_END")
            continue

        successful += 1
        body = response.text
        print(f"STATUS: {response.status_code}")
        print(f"FINAL_URL: {response.url}")
        print(f"CONTENT_TYPE: {response.headers.get('content-type')}")
        print(f"HTML_BYTES: {len(response.content)}")

        parser = SourceParser(response.url)
        parser.feed(body)

        scripts = _unique(parser.scripts)
        links = _interesting_links(parser.links)
        print(f"SCRIPTS: {len(scripts)}")
        for index, script in enumerate(scripts[:30], start=1):
            print(f"SCRIPT_{index}: {script}")

        print(f"FORMS: {len(parser.forms)}")
        for index, (method, action) in enumerate(parser.forms[:20], start=1):
            print(f"FORM_{index}: {method} {action}")

        print(f"INTERESTING_LINKS: {len(links)}")
        for index, link in enumerate(links[:50], start=1):
            print(f"LINK_{index}: {link}")

        print(f"INTERESTING_ATTRIBUTES: {len(parser.attributes)}")
        for index, (tag, key, value) in enumerate(parser.attributes[:40], start=1):
            clean_value = " ".join(value.split())
            if len(clean_value) > 800:
                clean_value = clean_value[:800] + "..."
            print(f"ATTR_{index}: <{tag}> {key}={clean_value!r}")

        print(f"WIRE_SNAPSHOTS: {len(parser.wire_snapshots)}")
        for index, snapshot in enumerate(parser.wire_snapshots[:5], start=1):
            _print_snapshot(snapshot, index)

        _print_keyword_snippets(body)
        print("SOURCE_END")

    if successful == 0:
        print("RESULT: ALL_GURUPI_SOURCE_PROBES_FAILED")
        return 2

    print(f"SUCCESSFUL_SOURCES: {successful}/{len(TARGETS)}")
    print("RESULT: GURUPI_SOURCE_HINTS_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
