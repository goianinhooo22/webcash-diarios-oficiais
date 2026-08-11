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


def _fetch(url: str) -> str:
    response = requests.get(
        validate_url(url),
        headers={"User-Agent": USER_AGENT},
        timeout=max(settings.adapter_timeout_seconds, 30),
    )
    response.raise_for_status()
    return response.text


def _context(text: str, needle: str, before: int = 700, after: int = 1400) -> str | None:
    index = text.lower().find(needle.lower())
    if index < 0:
        return None
    start = max(0, index - before)
    end = min(len(text), index + after)
    return " ".join(unescape(text[start:end]).split())


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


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
            urljoin(BASE_URL, match)
            for match in re.findall(
                r"src\s*=\s*[\"']([^\"']+\.js(?:\?[^\"']*)?)[\"']",
                home,
                flags=re.IGNORECASE,
            )
        ]
    )

    discovered: dict[str, str] = {}
    entry_texts: list[str] = []
    for entry_url in entry_urls:
        try:
            text = _fetch(entry_url)
        except Exception as exc:
            print(f"ENTRY_ERROR: {entry_url} :: {type(exc).__name__}: {exc}")
            continue
        entry_texts.append(text)
        for rel in re.findall(r"(?:\./)?js/[A-Za-z0-9_.-]+\.js", text):
            url = urljoin(BASE_URL, rel.removeprefix("./"))
            filename = Path(urlparse(url).path).name
            low = filename.lower()
            if "diario-" in low or "busca-" in low or "docapi-" in low:
                discovered[filename] = url

    print("TARGETS_BEGIN")
    for name, url in discovered.items():
        print(f"{name} :: {url}")
    print("TARGETS_END")

    module_texts: dict[str, str] = {}
    for name, url in discovered.items():
        try:
            module_texts[name] = _fetch(url)
        except Exception as exc:
            print(f"MODULE_ERROR: {name} :: {type(exc).__name__}: {exc}")

    print("DIARIO_MODULE_BEGIN")
    for name, text in module_texts.items():
        if "diario-" in name.lower():
            print(f"FILE: {name}")
            print(" ".join(unescape(text).split()))
    print("DIARIO_MODULE_END")

    print("STORAGE_CONTEXTS_BEGIN")
    needles = (
        "urlArmazenamento",
        "getFileSrc",
        "armazenamento",
        "storage",
        "getfilesrc",
    )
    for name, text in module_texts.items():
        for needle in needles:
            context = _context(text, needle)
            if context:
                print(f"{name} :: {needle} :: {context}")
    for index, text in enumerate(entry_texts, start=1):
        for needle in needles:
            context = _context(text, needle)
            if context:
                print(f"ENTRY_{index} :: {needle} :: {context}")
    print("STORAGE_CONTEXTS_END")

    all_text = "\n".join(entry_texts + list(module_texts.values()))
    urls = _unique(
        re.findall(r"https?://[^\"'\\\s,)]+", all_text, flags=re.IGNORECASE)
    )
    print("ABSOLUTE_URLS_BEGIN")
    for url in urls[:100]:
        print(url)
    print("ABSOLUTE_URLS_END")

    host_like = _unique(
        re.findall(
            r"(?:[A-Za-z0-9-]+\.)+(?:com\.br|gov\.br|com|net|org)(?:/[A-Za-z0-9_./{}?=&%-]*)?",
            all_text,
            flags=re.IGNORECASE,
        )
    )
    print("HOST_HINTS_BEGIN")
    for value in host_like[:100]:
        print(value)
    print("HOST_HINTS_END")

    print("RESULT: STORAGE_RESOLUTION_HINTS_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
