from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.version import APP_VERSION


DEFAULT_VERSION_MARKER = PROJECT_ROOT / "data" / "app-version.json"


def _read_record(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_record(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f"{path.suffix}.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temporary, path)


def synchronize_history_version(
    repository: Any,
    *,
    current_version: str = APP_VERSION,
    marker_path: Path = DEFAULT_VERSION_MARKER,
) -> dict[str, Any]:
    """Limpa apenas pesquisas ao instalar uma versão nova; preserva cache e índice."""
    record = _read_record(marker_path)
    previous_version = str(record.get("app_version") or "").strip() or None
    existing_searches = list(repository.list_searches())
    is_first_managed_start = previous_version is None
    version_changed = previous_version is not None and previous_version != current_version
    should_clear = version_changed or (is_first_managed_start and bool(existing_searches))

    deleted_ids: list[str] = []
    if should_clear:
        repository.recover_interrupted_searches()
        deleted_ids = list(repository.delete_searches())

    _write_record(
        marker_path,
        {
            "app_version": current_version,
            "previous_version": previous_version,
            "history_cleared": should_clear,
            "deleted_searches": len(deleted_ids),
        },
    )
    return {
        "previous_version": previous_version,
        "current_version": current_version,
        "history_cleared": should_clear,
        "deleted_searches": len(deleted_ids),
    }
