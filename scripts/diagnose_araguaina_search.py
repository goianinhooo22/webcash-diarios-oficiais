from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.araguaina.diario import AraguainaDiarioAdapter


def _compact_value(value: object, limit: int = 300) -> object:
    if isinstance(value, str):
        text = " ".join(value.split())
        return text if len(text) <= limit else text[:limit] + "..."
    if isinstance(value, dict):
        return {str(k): _compact_value(v, limit=120) for k, v in list(value.items())[:20]}
    if isinstance(value, list):
        return [_compact_value(item, limit=120) for item in value[:5]]
    return value


def main() -> int:
    term = " ".join(sys.argv[1:]).strip() or "diario"
    adapter = AraguainaDiarioAdapter()
    url = adapter._build_search_url(term)

    print(f"TERM: {term}")
    print(f"SEARCH_URL: {url}")

    try:
        payload = adapter._request_json(url)
    except Exception as exc:
        print("STATUS: ERROR")
        print(f"ERROR_TYPE: {type(exc).__name__}")
        print(f"ERROR: {exc}")
        return 1

    print("STATUS: OK")
    if not isinstance(payload, dict):
        print(f"PAYLOAD_TYPE: {type(payload).__name__}")
        print("RESULT: INVALID_TOP_LEVEL")
        return 2

    print(f"TOP_LEVEL_KEYS: {sorted(str(key) for key in payload.keys())}")
    diarios = payload.get("diarios")
    print(f"DIARIOS_TYPE: {type(diarios).__name__}")

    if not isinstance(diarios, list):
        print("RESULT: DIARIOS_NOT_LIST")
        return 2

    print(f"DIARIOS_COUNT: {len(diarios)}")
    if not diarios:
        print("RESULT: ZERO_DIARIOS")
        return 0

    for index, item in enumerate(diarios[:3], start=1):
        print(f"ITEM_{index}_BEGIN")
        if not isinstance(item, dict):
            print(f"TYPE: {type(item).__name__}")
            print(f"VALUE: {_compact_value(item)}")
            print(f"ITEM_{index}_END")
            continue

        print(f"KEYS: {sorted(str(key) for key in item.keys())}")
        print(
            "RAW: "
            + json.dumps(
                _compact_value(item),
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            )
        )
        parsed = adapter._parse_diario_item(item)
        print(
            "PARSED: "
            + json.dumps(
                _compact_value(parsed),
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            )
        )
        print(f"ITEM_{index}_END")

    parseable = sum(
        1
        for item in diarios
        if isinstance(item, dict) and adapter._parse_diario_item(item) is not None
    )
    print(f"PARSEABLE_COUNT: {parseable}")
    print("RESULT: REAL_SEARCH_SHAPE_COLLECTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
