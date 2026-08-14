from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import sqlite3
from threading import RLock
from typing import Any, Iterable

from app.core.config import PROJECT_ROOT, settings
from app.utils.names import normalize_name


class EditionTextIndex:
    """Disposable local full-text index for already verified official editions."""

    def __init__(self, *, enabled: bool = True, path: Path | None = None) -> None:
        self._enabled = enabled
        self._path = path or PROJECT_ROOT / "data" / "index" / "edition_text.db"
        self._schema_lock = RLock()
        self._write_lock = RLock()
        self._schema_ready = False
        if self._enabled:
            self._ensure_schema()

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def path(self) -> Path:
        return self._path

    def has_edition(self, source_id: str, edition_id: str) -> bool:
        if not self._enabled:
            return False
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT 1
                FROM indexed_editions
                WHERE source_id = ? AND edition_id = ?
                LIMIT 1
                """,
                (source_id, edition_id),
            ).fetchone()
        return row is not None

    def missing_edition_ids(
        self,
        source_id: str,
        edition_ids: Iterable[str],
    ) -> set[str]:
        requested = {str(value).strip() for value in edition_ids if str(value).strip()}
        if not self._enabled:
            return requested
        if not requested:
            return set()

        indexed: set[str] = set()
        ordered = sorted(requested)
        with self._connect() as connection:
            for start in range(0, len(ordered), 800):
                batch = ordered[start : start + 800]
                placeholders = ",".join("?" for _ in batch)
                rows = connection.execute(
                    f"""
                    SELECT edition_id
                    FROM indexed_editions
                    WHERE source_id = ? AND edition_id IN ({placeholders})
                    """,
                    (source_id, *batch),
                ).fetchall()
                indexed.update(str(row[0]) for row in rows)
        return requested - indexed

    def index_edition(
        self,
        *,
        source_id: str,
        metadata: dict[str, object],
        pages: list[dict[str, Any]],
        file_hash: str,
    ) -> int:
        if not self._enabled:
            return 0

        edition_id = str(metadata.get("edition_id") or "").strip()
        if not edition_id:
            raise ValueError("Edition metadata must include edition_id")

        publication_date = self._date_text(metadata.get("publication_date"))
        normalized_pages: list[tuple[int, str]] = []
        for page in pages:
            normalized = normalize_name(str(page.get("text") or ""))
            if normalized:
                normalized_pages.append((int(page.get("page") or 0), normalized))
        if not normalized_pages:
            raise ValueError("OCR_REQUIRED")

        with self._write_lock, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "DELETE FROM edition_pages WHERE source_id = ? AND edition_id = ?",
                (source_id, edition_id),
            )
            connection.execute(
                """
                INSERT INTO indexed_editions (
                    source_id, edition_id, edition_number, publication_date,
                    original_url, file_url, file_hash, page_count, indexed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_id, edition_id) DO UPDATE SET
                    edition_number = excluded.edition_number,
                    publication_date = excluded.publication_date,
                    original_url = excluded.original_url,
                    file_url = excluded.file_url,
                    file_hash = excluded.file_hash,
                    page_count = excluded.page_count,
                    indexed_at = excluded.indexed_at
                """,
                (
                    source_id,
                    edition_id,
                    str(metadata.get("edition_number") or edition_id),
                    publication_date,
                    str(metadata.get("original_url") or ""),
                    str(metadata.get("file_url") or ""),
                    file_hash,
                    len(normalized_pages),
                    datetime.now().isoformat(timespec="seconds"),
                ),
            )
            connection.executemany(
                """
                INSERT INTO edition_pages (
                    source_id, edition_id, publication_date, page_number,
                    normalized_text
                ) VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (source_id, edition_id, publication_date, page, normalized)
                    for page, normalized in normalized_pages
                ],
            )
            connection.commit()
        return len(normalized_pages)

    def find_edition_ids(
        self,
        *,
        source_id: str,
        names: Iterable[str],
        start_date: date | datetime,
        end_date: date | datetime,
    ) -> dict[str, set[str]]:
        page_matches = self.find_page_matches(
            source_id=source_id,
            names=names,
            start_date=start_date,
            end_date=end_date,
        )
        return {
            name: set(editions)
            for name, editions in page_matches.items()
        }

    def find_page_matches(
        self,
        *,
        source_id: str,
        names: Iterable[str],
        start_date: date | datetime,
        end_date: date | datetime,
    ) -> dict[str, dict[str, set[int]]]:
        normalized_names = {
            normalize_name(name) for name in names if normalize_name(name)
        }
        matches: dict[str, dict[str, set[int]]] = {
            name: {} for name in normalized_names
        }
        if not self._enabled or not normalized_names:
            return matches

        start_text = self._date_text(start_date)
        end_text = self._date_text(end_date)
        with self._connect() as connection:
            for normalized_name in sorted(normalized_names):
                phrase = f'"{normalized_name.replace(chr(34), chr(34) * 2)}"'
                rows = connection.execute(
                    """
                    SELECT pages.edition_id, pages.page_number
                    FROM edition_pages_fts AS fts
                    JOIN edition_pages AS pages ON pages.id = fts.rowid
                    WHERE edition_pages_fts MATCH ?
                      AND pages.source_id = ?
                      AND pages.publication_date BETWEEN ? AND ?
                    """,
                    (phrase, source_id, start_text, end_text),
                ).fetchall()
                for edition_id, page_number in rows:
                    matches[normalized_name].setdefault(str(edition_id), set()).add(
                        int(page_number)
                    )
        return matches

    def optimize(self) -> None:
        if not self._enabled:
            return
        with self._write_lock, self._connect() as connection:
            connection.execute(
                "INSERT INTO edition_pages_fts(edition_pages_fts) VALUES('optimize')"
            )
            connection.execute("PRAGMA optimize")

    def status(self) -> dict[str, object]:
        if not self._enabled:
            return {"enabled": False, "editions": 0, "pages": 0, "size_bytes": 0}
        with self._connect() as connection:
            editions, pages = connection.execute(
                "SELECT COUNT(*), COALESCE(SUM(page_count), 0) FROM indexed_editions"
            ).fetchone()
        size_bytes = self._path.stat().st_size if self._path.exists() else 0
        return {
            "enabled": True,
            "editions": int(editions),
            "pages": int(pages),
            "size_bytes": size_bytes,
        }

    def _connect(self) -> sqlite3.Connection:
        self._ensure_schema()
        connection = sqlite3.connect(
            self._path,
            timeout=max(1, settings.sqlite_busy_timeout_seconds),
        )
        connection.execute(
            f"PRAGMA busy_timeout={max(1, settings.sqlite_busy_timeout_seconds) * 1000}"
        )
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=NORMAL")
        return connection

    def _ensure_schema(self) -> None:
        if not self._enabled or self._schema_ready:
            return
        with self._schema_lock:
            if self._schema_ready:
                return
            self._path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(
                self._path,
                timeout=max(1, settings.sqlite_busy_timeout_seconds),
            )
            try:
                connection.executescript(
                    """
                    PRAGMA journal_mode=WAL;
                    PRAGMA synchronous=NORMAL;

                    CREATE TABLE IF NOT EXISTS indexed_editions (
                        source_id TEXT NOT NULL,
                        edition_id TEXT NOT NULL,
                        edition_number TEXT NOT NULL,
                        publication_date TEXT NOT NULL,
                        original_url TEXT NOT NULL,
                        file_url TEXT NOT NULL,
                        file_hash TEXT NOT NULL,
                        page_count INTEGER NOT NULL,
                        indexed_at TEXT NOT NULL,
                        PRIMARY KEY (source_id, edition_id)
                    );

                    CREATE TABLE IF NOT EXISTS edition_pages (
                        id INTEGER PRIMARY KEY,
                        source_id TEXT NOT NULL,
                        edition_id TEXT NOT NULL,
                        publication_date TEXT NOT NULL,
                        page_number INTEGER NOT NULL,
                        normalized_text TEXT NOT NULL,
                        UNIQUE (source_id, edition_id, page_number)
                    );

                    CREATE INDEX IF NOT EXISTS ix_edition_pages_source_date
                    ON edition_pages (source_id, publication_date);

                    CREATE VIRTUAL TABLE IF NOT EXISTS edition_pages_fts USING fts5(
                        normalized_text,
                        content='edition_pages',
                        content_rowid='id',
                        tokenize='unicode61 remove_diacritics 2'
                    );

                    CREATE TRIGGER IF NOT EXISTS edition_pages_ai AFTER INSERT ON edition_pages BEGIN
                        INSERT INTO edition_pages_fts(rowid, normalized_text)
                        VALUES (new.id, new.normalized_text);
                    END;

                    CREATE TRIGGER IF NOT EXISTS edition_pages_ad AFTER DELETE ON edition_pages BEGIN
                        INSERT INTO edition_pages_fts(edition_pages_fts, rowid, normalized_text)
                        VALUES ('delete', old.id, old.normalized_text);
                    END;

                    CREATE TRIGGER IF NOT EXISTS edition_pages_au AFTER UPDATE ON edition_pages BEGIN
                        INSERT INTO edition_pages_fts(edition_pages_fts, rowid, normalized_text)
                        VALUES ('delete', old.id, old.normalized_text);
                        INSERT INTO edition_pages_fts(rowid, normalized_text)
                        VALUES (new.id, new.normalized_text);
                    END;
                    """
                )
                connection.commit()
            finally:
                connection.close()
            self._schema_ready = True

    @staticmethod
    def _date_text(value: object) -> str:
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        text = str(value or "").strip()
        if not text:
            raise ValueError("Edition metadata must include publication_date")
        return text[:10]


_shared_index: EditionTextIndex | None = None
_shared_index_lock = RLock()


def get_shared_edition_text_index() -> EditionTextIndex:
    global _shared_index
    if _shared_index is None:
        with _shared_index_lock:
            if _shared_index is None:
                _shared_index = EditionTextIndex(
                    enabled=settings.local_text_index_enabled
                )
    return _shared_index
