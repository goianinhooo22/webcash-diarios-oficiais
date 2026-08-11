from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.adapters.palmas.diario import PalmasAdapter


def main() -> int:
    adapter = PalmasAdapter()
    try:
        connection_ok = adapter.validate_connection()
        print("SOURCE: PALMAS")
        print(f"CONNECTION: {'OK' if connection_ok else 'ERROR'}")
        if not connection_ok:
            return 1
        editions = adapter.list_editions("01/01/2026", "31/07/2026")
        print(f"EDITIONS: {len(editions)}")
        print("STATUS: ACTIVE")
    except Exception as exc:  # pragma: no cover - diagnostic script
        print(f"ERROR: {type(exc).__name__}: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
