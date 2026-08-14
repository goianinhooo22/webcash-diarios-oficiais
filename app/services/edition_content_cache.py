from __future__ import annotations

import gzip
import hashlib
import json
import os
from pathlib import Path
import re
from threading import Lock, RLock
from typing import Any, Callable
from uuid import uuid4

from app.core.config import PROJECT_ROOT


_SAFE_KEY_RE = re.compile(r"[^A-Za-z0-9_.-]+")
_locks_guard = RLock()
_edition_locks: dict[str, Lock] = {}


class EditionContentCache:
    """Persistent cache for text already extracted from immutable diary PDFs."""

    def __init__(self, *, enabled: bool = True, root: Path | None = None) -> None:
        self._enabled = enabled
        self._root = root or PROJECT_ROOT / "data" / "cache" / "editions"

    @property
    def enabled(self) -> bool:
        return self._enabled

    def get_or_create(
        self,
        source_id: str,
        edition_id: str,
        loader: Callable[[], tuple[list[dict[str, Any]], str]],
    ) -> tuple[list[dict[str, Any]], str, bool]:
        if not self._enabled:
            pages, file_hash = loader()
            return pages, file_hash, False

        cache_path = self._cache_path(source_id, edition_id)
        lock = self._lock_for(str(cache_path))
        with lock:
            cached = self._load(cache_path)
            if cached is not None:
                pages, file_hash = cached
                return pages, file_hash, True

            pages, file_hash = loader()
            self._store(cache_path, pages, file_hash)
            return pages, file_hash, False

    def get(
        self,
        source_id: str,
        edition_id: str,
    ) -> tuple[list[dict[str, Any]], str] | None:
        """Read already extracted content without invoking a downloader."""
        if not self._enabled:
            return None
        cache_path = self._cache_path(source_id, edition_id)
        lock = self._lock_for(str(cache_path))
        with lock:
            return self._load(cache_path)

    def put(
        self,
        source_id: str,
        edition_id: str,
        pages: list[dict[str, Any]],
        file_hash: str,
    ) -> tuple[list[dict[str, Any]], str, bool]:
        """Store prepared content atomically, preserving a simultaneous winner."""
        if not self._enabled:
            return pages, file_hash, False
        cache_path = self._cache_path(source_id, edition_id)
        lock = self._lock_for(str(cache_path))
        with lock:
            cached = self._load(cache_path)
            if cached is not None:
                cached_pages, cached_hash = cached
                return cached_pages, cached_hash, True
            self._store(cache_path, pages, file_hash)
            return pages, file_hash, False

    def _cache_path(self, source_id: str, edition_id: str) -> Path:
        safe_source = self._safe_key(source_id)
        safe_edition = self._safe_key(edition_id)
        digest = hashlib.sha256(f"{source_id}:{edition_id}".encode("utf-8")).hexdigest()[:12]
        return self._root / safe_source / f"{safe_edition}-{digest}.json.gz"

    @staticmethod
    def _safe_key(value: str) -> str:
        sanitized = _SAFE_KEY_RE.sub("_", str(value).strip()).strip("._")
        return (sanitized or "edition")[:80]

    @staticmethod
    def _lock_for(key: str) -> Lock:
        with _locks_guard:
            lock = _edition_locks.get(key)
            if lock is None:
                lock = Lock()
                _edition_locks[key] = lock
            return lock

    @staticmethod
    def _load(path: Path) -> tuple[list[dict[str, Any]], str] | None:
        if not path.is_file():
            return None
        try:
            with gzip.open(path, "rt", encoding="utf-8") as handle:
                payload = json.load(handle)
            if payload.get("version") != 1 or not isinstance(payload.get("pages"), list):
                return None
            pages = [
                {"page": int(item["page"]), "text": str(item["text"])}
                for item in payload["pages"]
                if isinstance(item, dict) and "page" in item and "text" in item
            ]
            file_hash = str(payload.get("file_hash") or "")
            if not pages or not file_hash:
                return None
            return pages, file_hash
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None

    @staticmethod
    def _store(path: Path, pages: list[dict[str, Any]], file_hash: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        payload = {"version": 1, "file_hash": file_hash, "pages": pages}
        try:
            with gzip.open(temporary, "wt", encoding="utf-8", compresslevel=3) as handle:
                json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
            os.replace(temporary, path)
        finally:
            if temporary.exists():
                temporary.unlink()
