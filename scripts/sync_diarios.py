from __future__ import annotations

from app.adapters.palmas.diario import PalmasAdapter


def main() -> None:
    adapter = PalmasAdapter()
    print(f"Sincronização iniciada para {adapter.get_source_info()['name']}")


if __name__ == "__main__":
    main()
