from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

import requests


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database.repositories.search_repository import SearchRepository


TERMINAL_STATUSES = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("search_id")
    parser.add_argument("--source", action="append", dest="sources")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()

    repository = SearchRepository()
    try:
        original = repository.get_search(args.search_id)
        if original is None:
            raise SystemExit(f"Pesquisa não encontrada: {args.search_id}")
        names = [person.name for person in repository.list_search_people(args.search_id)]
        payload = {
            "names": names,
            "start_date": original.start_date.date().isoformat(),
            "end_date": original.end_date.date().isoformat(),
            "sources": args.sources or ["TOCANTINS_IGEPREV"],
        }
    finally:
        repository.close()

    started = time.perf_counter()
    response = requests.post(f"{args.base_url}/api/searches", json=payload, timeout=30)
    response.raise_for_status()
    search_id = response.json()["search_id"]
    print(f"Pesquisa de benchmark: {search_id}", flush=True)

    last_state: tuple[object, ...] | None = None
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        status_response = requests.get(
            f"{args.base_url}/api/searches/{search_id}",
            timeout=30,
        )
        status_response.raise_for_status()
        current = status_response.json()
        state = (
            current.get("status"),
            current.get("progress_percentage"),
            current.get("current_processed_editions"),
            current.get("current_total_editions"),
        )
        if state != last_state:
            print(state, flush=True)
            last_state = state
        if current.get("status") in TERMINAL_STATUSES:
            elapsed = time.perf_counter() - started
            print(
                {
                    "search_id": search_id,
                    "status": current.get("status"),
                    "names": len(names),
                    "sources": payload["sources"],
                    "editions": current.get("total_editions"),
                    "results": current.get("total_results"),
                    "seconds": round(elapsed, 3),
                },
                flush=True,
            )
            return
        time.sleep(0.5)

    raise SystemExit(f"Benchmark excedeu {args.timeout} segundos")


if __name__ == "__main__":
    main()
