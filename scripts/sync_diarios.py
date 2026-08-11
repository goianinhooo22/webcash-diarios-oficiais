from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.adapters.palmas.diario import PalmasAdapter


def main() -> int:
    adapter = PalmasAdapter()
    print(f"SOURCE: {adapter.get_source_info()['name']}")
    print("SYNC: NOT_IMPLEMENTED")
    print("Use POST /api/searches para o fluxo MVP atual. A sincronização periódica será implementada depois da validação de Palmas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
