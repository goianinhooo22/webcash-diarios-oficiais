from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any


_NAME_PARTICLES = {"DE", "DA", "DO", "DAS", "DOS", "E"}
DEFAULT_LOCAL_FALLBACK_MAX_DAYS = 31


def list_editions_complete(
    adapter: Any,
    start_date: datetime,
    end_date: datetime,
    *,
    chunk_days: int = DEFAULT_LOCAL_FALLBACK_MAX_DAYS,
) -> list[dict[str, object]]:
    """Lista todo o período em blocos para contornar limites do portal oficial."""
    if start_date > end_date:
        return []

    discovered: list[dict[str, object]] = []
    seen: set[str] = set()
    cursor = start_date
    safe_chunk_days = max(1, chunk_days)

    while cursor <= end_date:
        chunk_end = min(end_date, cursor + timedelta(days=safe_chunk_days - 1))
        dated_editions = adapter.list_editions(
            cursor.strftime("%d/%m/%Y"),
            chunk_end.strftime("%d/%m/%Y"),
        )
        _append_unique(discovered, seen, dated_editions)
        cursor = chunk_end + timedelta(days=1)

    return discovered


def build_name_query_variants(name: str) -> list[str]:
    """Cria consultas conservadoras para contornar limitações do índice remoto.

    A confirmação real do nome continua sendo feita no texto extraído do PDF.
    Portanto, essas variações servem somente para descobrir edições candidatas.
    """
    raw = " ".join((name or "").split())
    if not raw:
        return []

    tokens = raw.split()
    content_tokens = [token for token in tokens if token.upper() not in _NAME_PARTICLES]

    variants: list[str] = [raw]
    if len(content_tokens) >= 2:
        variants.append(" ".join(content_tokens))
        variants.append(f"{content_tokens[0]} {content_tokens[-1]}")
    if len(content_tokens) >= 3:
        variants.append(f"{content_tokens[0]} {content_tokens[1]} {content_tokens[-1]}")

    unique: list[str] = []
    seen: set[str] = set()
    for variant in variants:
        key = variant.casefold()
        if key not in seen:
            seen.add(key)
            unique.append(variant)
    return unique


def discover_candidates(
    adapter: Any,
    name: str,
    start_date: datetime,
    end_date: datetime,
    *,
    local_fallback_max_days: int = DEFAULT_LOCAL_FALLBACK_MAX_DAYS,
) -> list[dict[str, object]]:
    """Descobre edições candidatas sem confiar cegamente no índice textual remoto.

    1. Consulta o portal com algumas variações conservadoras do nome.
    2. Une e remove duplicatas por edição.
    3. Se o índice remoto não devolver nada e a janela for curta, lista as
       edições por data para que o SearchService valide o nome diretamente no PDF.

    Janelas grandes ainda não fazem varredura integral síncrona para evitar baixar
    centenas de PDFs dentro de uma única requisição HTTP. Essa etapa será coberta
    pelo fluxo de indexação/background workers.
    """
    start_text = start_date.strftime("%d/%m/%Y")
    end_text = end_date.strftime("%d/%m/%Y")

    discovered: list[dict[str, object]] = []
    seen: set[str] = set()

    for query in build_name_query_variants(name):
        remote_results = adapter.search_remote(query, start_text, end_text)
        _append_unique(discovered, seen, remote_results)

    if discovered:
        return discovered

    inclusive_days = (end_date.date() - start_date.date()).days + 1
    if inclusive_days <= local_fallback_max_days:
        dated_editions = adapter.list_editions(start_text, end_text)
        _append_unique(discovered, seen, dated_editions)

    return discovered


def _append_unique(
    target: list[dict[str, object]],
    seen: set[str],
    items: list[dict[str, object]],
) -> None:
    for item in items:
        edition_id = str(item.get("edition_id") or "").strip()
        file_url = str(item.get("file_url") or "").strip()
        original_url = str(item.get("original_url") or "").strip()
        key = edition_id or file_url or original_url
        if not key:
            key = repr(sorted((str(k), str(v)) for k, v in item.items()))
        if key in seen:
            continue
        seen.add(key)
        target.append(item)
