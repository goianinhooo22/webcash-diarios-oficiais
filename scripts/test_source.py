from __future__ import annotations

import sys

from app.adapters.palmas.diario import PalmasAdapter


def main() -> int:
    adapter = PalmasAdapter()
    try:
        connection_ok = adapter.validate_connection()
        print(f"SOURCE: PALMAS")
        print(f"CONNECTION: {'OK' if connection_ok else 'ERROR'}")
        editions = adapter.list_editions("01/01/2026", "31/07/2026")
        print(f"EDITIONS: {len(editions)}")
        print("STATUS: ACTIVE")
    except Exception as exc:  # pragma: no cover - diagnostic script
        print(f"ERROR: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
