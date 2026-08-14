from __future__ import annotations

from collections.abc import Callable

from app.database.models.edition import Edition
from app.database.session import SessionLocal
from app.services.edition_content_cache import EditionContentCache
from app.services.edition_text_index import EditionTextIndex


def backfill_cached_editions(
    *,
    cache: EditionContentCache | None = None,
    text_index: EditionTextIndex | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, int]:
    """Index cached editions without making any network request."""
    content_cache = cache or EditionContentCache()
    local_index = text_index or EditionTextIndex()
    session = SessionLocal()
    try:
        editions = session.query(Edition).order_by(Edition.publication_date.asc()).all()
        total = len(editions)
        indexed = 0
        already_indexed = 0
        missing_cache = 0
        failures = 0

        for position, edition in enumerate(editions, start=1):
            source_id = str(edition.source_id)
            external_id = str(edition.external_id)
            if local_index.has_edition(source_id, external_id):
                already_indexed += 1
            else:
                cached = content_cache.get(source_id, external_id)
                if cached is None:
                    missing_cache += 1
                else:
                    pages, file_hash = cached
                    try:
                        local_index.index_edition(
                            source_id=source_id,
                            metadata={
                                "edition_id": external_id,
                                "edition_number": str(edition.edition_number),
                                "publication_date": edition.publication_date,
                                "original_url": str(edition.original_url or ""),
                                "file_url": str(edition.file_url or ""),
                            },
                            pages=pages,
                            file_hash=file_hash,
                        )
                        indexed += 1
                    except (OSError, ValueError):
                        failures += 1
            if progress is not None:
                progress(position, total)

        if indexed:
            local_index.optimize()
        return {
            "total_editions": total,
            "indexed": indexed,
            "already_indexed": already_indexed,
            "missing_cache": missing_cache,
            "failures": failures,
        }
    finally:
        session.close()
