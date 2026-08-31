from __future__ import annotations

from datetime import datetime
from typing import Any

from app.core.exceptions import SourceRangeTooLargeError


_NAME_PARTICLES = {"DE", "DA", "DO", "DAS", "DOS", "E"}
DEFAULT_LOCAL_FALLBACK_MAX_DAYS = 31
RETIREMENT_QUERY_TERMS = ("APOSENTADORIA", "APOSENTAR", "APOSENTADO", "APOSENTADA")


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
    inclusive_days = (end_date.date() - start_date.date()).days + 1
    max_remote_range_days = getattr(adapter, "max_remote_range_days", None)
    if max_remote_range_days is not None and inclusive_days > int(max_remote_range_days):
        raise SourceRangeTooLargeError(
            f"O período de {inclusive_days} dias excede o limite síncrono de "
            f"{int(max_remote_range_days)} dias desta fonte"
        )

    discovered: list[dict[str, object]] = []
    seen: set[str] = set()

    queries = build_name_query_variants(name)
    if not getattr(adapter, "supports_query_variants", True):
        queries = queries[:1]

    last_error: Exception | None = None
    for query in queries:
        try:
            remote_results = adapter.search_remote(query, start_text, end_text)
        except Exception as exc:
            last_error = exc
            if discovered:
                break
            continue
        _append_unique(discovered, seen, remote_results)
        if remote_results and getattr(adapter, "stop_after_first_success", False):
            break

    if discovered:
        return discovered

    if getattr(adapter, "remote_search_authoritative", False):
        if last_error is not None:
            raise last_error
        return []

    if inclusive_days <= local_fallback_max_days:
        dated_editions = adapter.list_editions(start_text, end_text)
        _append_unique(discovered, seen, dated_editions)

    if not discovered and last_error is not None:
        raise last_error

    if (
        not discovered
        and inclusive_days > local_fallback_max_days
        and getattr(adapter, "local_fallback_only", False)
    ):
        raise SourceRangeTooLargeError(
            f"A fonte exige varredura local e o período de {inclusive_days} dias excede "
            f"o limite síncrono de {local_fallback_max_days} dias"
        )

    return discovered


def discover_retirement_candidates(
    adapter: Any,
    start_date: datetime,
    end_date: datetime,
) -> list[dict[str, object]]:
    """Find every retirement candidate for one calendar month in one source.

    Text-capable portals are queried with the common retirement word forms and
    their results are merged by edition. Portals without an authoritative text
    index fall back to listing all editions in the month so the local parser can
    inspect their official content.
    """
    inclusive_days = (end_date.date() - start_date.date()).days + 1
    if inclusive_days < 1 or inclusive_days > 31:
        raise ValueError("Monthly retirement searches must cover 1 to 31 days")

    max_remote_range_days = getattr(adapter, "max_remote_range_days", None)
    if max_remote_range_days is not None and inclusive_days > int(max_remote_range_days):
        raise SourceRangeTooLargeError(
            f"O mês de {inclusive_days} dias excede o limite de "
            f"{int(max_remote_range_days)} dias desta fonte"
        )

    start_text = start_date.strftime("%d/%m/%Y")
    end_text = end_date.strftime("%d/%m/%Y")
    discovered: list[dict[str, object]] = []
    seen: set[str] = set()
    last_error: Exception | None = None

    if not getattr(adapter, "local_fallback_only", False):
        for query in RETIREMENT_QUERY_TERMS:
            try:
                _append_unique(
                    discovered,
                    seen,
                    adapter.search_remote(query, start_text, end_text),
                )
            except Exception as exc:
                last_error = exc
                if not discovered:
                    continue
                break

    if discovered:
        return discovered

    if getattr(adapter, "remote_search_authoritative", False):
        if last_error is not None:
            raise last_error
        return []

    try:
        _append_unique(
            discovered,
            seen,
            adapter.list_editions(start_text, end_text),
        )
    except Exception:
        if last_error is not None:
            raise last_error
        raise

    if not discovered and last_error is not None:
        raise last_error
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
