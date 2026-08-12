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
TARGET_MODULE = "Show-CN0VpK8K.js"
TARGET_LOCAL_ALIAS = "j"


def _fetch(url: str) -> str:
    response = requests.get(
        validate_url(url),
        headers={"User-Agent": USER_AGENT},
        timeout=max(settings.adapter_timeout_seconds, 30),
    )
    response.raise_for_status()
    return response.text


def _compact(text: str) -> str:
    return " ".join(unescape(text).split())


def _imports(text: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    pattern = re.compile(r'import\{([^}]*)\}from["\']\.\/([^"\']+\.js)["\'];?')
    for match in pattern.finditer(text):
        found.append((match.group(1), match.group(2)))
    return found


def _resolve_imported_name(specifiers: str, local_alias: str) -> str | None:
    for raw in specifiers.split(","):
        token = raw.strip()
        if not token:
            continue
        parts = re.split(r"\s+as\s+", token)
        if len(parts) == 2:
            exported_name, local_name = parts[0].strip(), parts[1].strip()
        else:
            exported_name = local_name = token
        if local_name == local_alias:
            return exported_name
    return None


def _resolve_dependency_local_name(text: str, exported_name: str) -> str | None:
    export_matches = list(re.finditer(r'export\{([^}]*)\}', text))
    for match in export_matches:
        for raw in match.group(1).split(","):
            token = raw.strip()
            if not token:
                continue
            parts = re.split(r"\s+as\s+", token)
            if len(parts) == 2:
                local_name, public_name = parts[0].strip(), parts[1].strip()
            else:
                local_name = public_name = token
            if public_name == exported_name:
                return local_name
    return None


def _contexts_for_symbol(text: str, symbol: str) -> list[str]:
    contexts: list[str] = []
    patterns = [
        rf"(?:const|let|var)\s+{re.escape(symbol)}\s*=",
        rf"{re.escape(symbol)}\s*=\s*async",
        rf"async\s+function\s+{re.escape(symbol)}\s*\(",
        rf"function\s+{re.escape(symbol)}\s*\(",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            start = max(0, match.start() - 250)
            end = min(len(text), match.start() + 2200)
            contexts.append(_compact(text[start:end]))
    return list(dict.fromkeys(contexts))


def _http_contexts(text: str) -> list[str]:
    contexts: list[str] = []
    for match in re.finditer(r"\.\s*(get|post)\s*\(", text, flags=re.IGNORECASE):
        start = max(0, match.start() - 350)
        end = min(len(text), match.start() + 1600)
        snippet = _compact(text[start:end])
        low = snippet.lower()
        if any(term in low for term in ("diario", "calend", "mes", "ano", "edicao", "publico/")):
            contexts.append(snippet)
    return list(dict.fromkeys(contexts))


def main() -> int:
    configure_system_trust_store()
    target_url = urljoin(BASE_URL, f"js/{TARGET_MODULE}")
    print(f"TARGET_MODULE: {target_url}")

    try:
        target_text = _fetch(target_url)
    except Exception as exc:
        print(f"TARGET_ERROR: {type(exc).__name__}: {exc}")
        return 1

    imports = _imports(target_text)
    print("TARGET_IMPORTS_BEGIN")
    for specifiers, filename in imports:
        print(f"{filename} :: {{{_compact(specifiers)}}}")
    print("TARGET_IMPORTS_END")

    dependency_name: str | None = None
    dependency_export_name: str | None = None
    for specifiers, filename in imports:
        imported_name = _resolve_imported_name(specifiers, TARGET_LOCAL_ALIAS)
        if imported_name is not None:
            dependency_name = filename
            dependency_export_name = imported_name
            break

    if dependency_name is None or dependency_export_name is None:
        print(f"RESULT: LOCAL_ALIAS_{TARGET_LOCAL_ALIAS}_NOT_RESOLVED")
        return 2

    dependency_url = urljoin(BASE_URL, f"js/{dependency_name}")
    print(f"CALENDAR_IMPORT: local={TARGET_LOCAL_ALIAS} exported={dependency_export_name} module={dependency_name}")
    print(f"CALENDAR_DEPENDENCY: {dependency_url}")

    try:
        dependency_text = _fetch(dependency_url)
    except Exception as exc:
        print(f"DEPENDENCY_ERROR: {type(exc).__name__}: {exc}")
        return 3

    dependency_local_name = _resolve_dependency_local_name(dependency_text, dependency_export_name)
    print(f"DEPENDENCY_LOCAL_SYMBOL: {dependency_local_name}")

    print("DEPENDENCY_HTTP_CALLS_BEGIN")
    for context in _http_contexts(dependency_text)[:20]:
        print(context)
    print("DEPENDENCY_HTTP_CALLS_END")

    print("CALENDAR_FUNCTION_CONTEXT_BEGIN")
    if dependency_local_name:
        contexts = _contexts_for_symbol(dependency_text, dependency_local_name)
        if contexts:
            for context in contexts[:8]:
                print(context)
        else:
            print("NO_DIRECT_SYMBOL_DEFINITION_CONTEXT")
    else:
        print("NO_DEPENDENCY_LOCAL_SYMBOL")
    print("CALENDAR_FUNCTION_CONTEXT_END")

    print("DEPENDENCY_EXPORT_CONTEXT_BEGIN")
    export_matches = list(re.finditer(r"export\{([^}]*)\}", dependency_text))
    for match in export_matches[-3:]:
        print(_compact(match.group(0)))
    print("DEPENDENCY_EXPORT_CONTEXT_END")

    print("TARGET_CALENDAR_CALL_BEGIN")
    for match in re.finditer(rf"await\s+{re.escape(TARGET_LOCAL_ALIAS)}\s*\(", target_text):
        start = max(0, match.start() - 500)
        end = min(len(target_text), match.start() + 900)
        print(_compact(target_text[start:end]))
    print("TARGET_CALENDAR_CALL_END")

    print("RESULT: CALENDAR_IMPORT_RESOLVED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
