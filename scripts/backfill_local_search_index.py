from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.local_index_backfill import backfill_cached_editions


def show_progress(position: int, total: int) -> None:
    if position == total or position % 25 == 0:
        print(f"Indexando conteúdo já armazenado: {position}/{total}")


if __name__ == "__main__":
    result = backfill_cached_editions(progress=show_progress)
    print(result)
