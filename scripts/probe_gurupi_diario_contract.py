from __future__ import annotations

import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import settings
from app.core.tls import configure_system_trust_store


BASE_URL = "https://diariooficial.gurupi.to.gov.br"
LIST_URL = f"{BASE_URL}/diarios-oficiais"
KNOWN_PUBLICATION_URL = f"{BASE_URL}/publicacoes/1548/visualizar"
USER_AGENT = "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"
ALLOWED_HOSTS = {"diariooficial.gurupi.to.gov.br"}


class HtmlProbeParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.links: list[str] = []
        self.scripts: list[str] = []
        self.frames: list[str] = []
        self.objects: list[str] = []
        self.embeds: list[str] = []
        self.wire_snapshots: list[str] = []
        self.attrs: list[tuple[str, str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attrs_dict = {key: value for key, value in attrs if value is not None}

        href = attrs_dict.get("href")
        src = attrs_dict.get("src")
        data = attrs_dict.get("data")

        if tag == "a" and href:
            self.links.append(urljoin(self.base_url, href))
        if tag == "script" and src:
            self.scripts.append(urljoin(self.base_url, src))
        if tag == "iframe" and src:
            self.frames.append(urljoin(self.base_url, src))
        if tag == "object" and data:
            self.objects.append(urljoin(self.base_url, data))
        if tag == "embed" and src:
            self.embeds.append(urljoin(self.base_url, src))

        for key, value in attrs_dict.items():
            key_lower = key.lower()
            value_lower = value.lower()
            if key_lower == "wire:snapshot":
                self.wire_snapshots.append(value)
            if (
                key_lower.startswith("wire:")
                or ".pdf" in value_lower
                or "download" in value_lower
                or "/storage/" in value_lower
                or "/publicacoes/" in value_lower
            ):
                self.attrs.append((tag, key, value))


def _validate_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in ALLOWED_HOSTS:
        raise ValueError(f"URL fora do host oficial permitido: {url}")
    return url


def _get(session: requests.Session, url: str) -> requests.Response:
    response = session.get(
        _validate_url(url),
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/javascript,*/*;q=0.8",
        },
        timeout=max(settings.adapter_timeout_seconds, 30),
        allow_redirects=True,
    )
    response.raise_for_status()
    return response


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def _publication_ids(links: list[str]) -> list[str]:
    ids: list[str] = []
    for link in links:
        match = re.search(r"/publicacoes/(\d+)/visualizar", link)
        if match:
            ids.append(match.group(1))
    return list(dict.fromkeys(ids))


def _extract_pdf_hints(body: str, parser: HtmlProbeParser) -> list[str]:
    hints: list[str] = []
    candidates = parser.links + parser.frames + parser.objects + parser.embeds
    for value in candidates:
        lowered = value.lower()
        if ".pdf" in lowered or "download" in lowered or "/storage/" in lowered:
            hints.append(value)

    decoded = html.unescape(body)
    patterns = (
        r'https://diariooficial\.gurupi\.to\.gov\.br/[^"\'<>\s]+\.pdf[^"\'<>\s]*',
        r'/[^"\'<>\s]+\.pdf[^"\'<>\s]*',
        r'https://diariooficial\.gurupi\.to\.gov\.br/[^"\'<>\s]*download[^"\'<>\s]*',
        r'/[^"\'<>\s]*download[^"\'<>\s]*',
        r'/storage/[^"\'<>\s]+',
    )
    for pattern in patterns:
        for match in re.findall(pattern, decoded, flags=re.IGNORECASE):
            hints.append(urljoin(BASE_URL, match))
    return _unique(hints)


def _snapshot_summary(raw_snapshot: str) -> None:
    decoded = html.unescape(raw_snapshot)
    try:
        payload = json.loads(decoded)
    except json.JSONDecodeError:
        print("SNAPSHOT_JSON: INVALID")
        return
    print("SNAPSHOT_JSON: OK")
    memo = payload.get("memo", {}) if isinstance(payload, dict) else {}
    data = payload.get("data", {}) if isinstance(payload, dict) else {}
    print(f"SNAPSHOT_COMPONENT: {memo.get('name')}")
    print(f"SNAPSHOT_ID: {memo.get('id')}")
    if isinstance(data, dict):
        for key in ("search", "editionNum", "startDate", "endDate", "selectedType", "selectedYear", "perPage", "paginators"):
            print(f"SNAPSHOT_{key}: {data.get(key)!r}")


def _probe_page(session: requests.Session, label: str, url: str) -> tuple[str, HtmlProbeParser]:
    print(f"PAGE_BEGIN: {label}")
    print(f"URL: {url}")
    response = _get(session, url)
    print(f"STATUS: {response.status_code}")
    print(f"FINAL_URL: {response.url}")
    print(f"BYTES: {len(response.content)}")

    parser = HtmlProbeParser(response.url)
    parser.feed(response.text)
    ids = _publication_ids(parser.links)
    print(f"PUBLICATION_IDS_COUNT: {len(ids)}")
    print("PUBLICATION_IDS: " + ",".join(ids[:20]))

    pagination = []
    for link in _unique(parser.links):
        parsed = urlparse(link)
        qs = parse_qs(parsed.query)
        if "page" in qs:
            pagination.append(link)
    print(f"PAGINATION_LINKS: {len(pagination)}")
    for index, link in enumerate(pagination[:15], start=1):
        print(f"PAGINATION_{index}: {link}")

    print(f"WIRE_SNAPSHOTS: {len(parser.wire_snapshots)}")
    if parser.wire_snapshots:
        _snapshot_summary(parser.wire_snapshots[0])

    print("PAGE_END")
    return response.text, parser


def _probe_assets(session: requests.Session, scripts: list[str]) -> None:
    interesting = [
        script
        for script in _unique(scripts)
        if any(marker in script for marker in ("publication-diary", "official-diary-filter", "livewire"))
    ]
    for index, script in enumerate(interesting[:6], start=1):
        print(f"ASSET_BEGIN: {index}")
        print(f"ASSET_URL: {script}")
        try:
            response = _get(session, script)
        except Exception as exc:
            print(f"ASSET_ERROR: {type(exc).__name__}: {exc}")
            print("ASSET_END")
            continue
        body = response.text
        print(f"ASSET_BYTES: {len(response.content)}")
        for keyword in ("/livewire/update", "fetch(", "axios", "download", ".pdf", "/storage/", "publicacoes/"):
            match = re.search(re.escape(keyword), body, flags=re.IGNORECASE)
            if not match:
                continue
            start = max(0, match.start() - 300)
            end = min(len(body), match.end() + 900)
            snippet = re.sub(r"\s+", " ", body[start:end])
            print(f"ASSET_SNIPPET_{keyword.upper().replace('/', '_')}: {snippet[:1400]}")
        print("ASSET_END")


def main() -> int:
    configure_system_trust_store()
    session = requests.Session()

    try:
        list_body, list_parser = _probe_page(session, "LIST_PAGE_1", LIST_URL)
        page2_body, page2_parser = _probe_page(session, "LIST_PAGE_2", f"{LIST_URL}?page=2")
        viewer_body, viewer_parser = _probe_page(session, "PUBLICATION_1548", KNOWN_PUBLICATION_URL)
    except Exception as exc:
        print(f"RESULT: REQUEST_FAILED {type(exc).__name__}: {exc}")
        return 2

    ids1 = _publication_ids(list_parser.links)
    ids2 = _publication_ids(page2_parser.links)
    print(f"PAGE_1_FIRST_ID: {ids1[0] if ids1 else None}")
    print(f"PAGE_2_FIRST_ID: {ids2[0] if ids2 else None}")
    print(f"GET_PAGINATION_CHANGES_RESULTS: {bool(ids1 and ids2 and ids1 != ids2)}")

    pdf_hints = _extract_pdf_hints(viewer_body, viewer_parser)
    print(f"VIEWER_PDF_HINTS: {len(pdf_hints)}")
    for index, hint in enumerate(pdf_hints[:30], start=1):
        print(f"PDF_HINT_{index}: {hint}")

    search_probe_url = f"{LIST_URL}?search=aposentadoria"
    try:
        _, search_parser = _probe_page(session, "QUERY_PARAM_SEARCH", search_probe_url)
        search_ids = _publication_ids(search_parser.links)
        print(f"QUERY_PARAM_SEARCH_CHANGED_RESULTS: {bool(ids1 and search_ids and ids1 != search_ids)}")
    except Exception as exc:
        print(f"QUERY_PARAM_SEARCH_ERROR: {type(exc).__name__}: {exc}")

    _probe_assets(session, list_parser.scripts + viewer_parser.scripts)

    print("RESULT: GURUPI_DIARIO_CONTRACT_HINTS_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
