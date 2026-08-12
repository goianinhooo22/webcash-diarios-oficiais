from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.gurupi_bulk_search_service import GurupiPrefBulkSearchService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Pesquisa em massa no Diário Oficial de Gurupi. "
            "Lista cada edição uma vez, baixa cada PDF uma vez e procura todos os nomes."
        )
    )
    parser.add_argument("names_file", help="Arquivo .txt ou .csv contendo os nomes")
    parser.add_argument("start_date", help="Data inicial YYYY-MM-DD")
    parser.add_argument("end_date", help="Data final YYYY-MM-DD")
    parser.add_argument(
        "--output-dir",
        default="output/gurupi_pref",
        help="Diretório dos relatórios e checkpoint",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reaproveita checkpoint existente e pula edições já concluídas",
    )
    return parser.parse_args()


def read_names(path: Path) -> list[str]:
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de nomes não encontrado: {path}")

    if path.suffix.lower() == ".txt":
        raw_names = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    elif path.suffix.lower() == ".csv":
        raw_names = []
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            sample = handle.read(4096)
            handle.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;")
            except csv.Error:
                dialect = csv.excel
            rows = list(csv.reader(handle, dialect))
            if not rows:
                return []

            header = [str(value).strip().upper() for value in rows[0]]
            name_index = 0
            for candidate in ("NOME", "NAME", "SERVIDOR", "SERVIDORA"):
                if candidate in header:
                    name_index = header.index(candidate)
                    rows = rows[1:]
                    break

            for row in rows:
                if len(row) > name_index:
                    raw_names.append(str(row[name_index]).strip())
    else:
        raise ValueError("Use um arquivo .txt ou .csv")

    unique: list[str] = []
    seen: set[str] = set()
    for raw in raw_names:
        name = " ".join(str(raw or "").split()).strip()
        key = name.casefold()
        if not name or key in seen:
            continue
        seen.add(key)
        unique.append(name)
    return unique


def write_csv(path: Path, result: dict[str, object]) -> None:
    fieldnames = [
        "nome",
        "status",
        "categoria",
        "efeito",
        "data_publicacao",
        "edicao",
        "publication_id",
        "pagina",
        "nome_encontrado",
        "tipo_match",
        "similaridade",
        "trecho",
        "link",
    ]

    events = list(result.get("events") or [])
    no_event_names = list(result.get("no_event_names") or [])

    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()

        for event in events:
            writer.writerow(
                {
                    "nome": event.get("name", ""),
                    "status": "EVENTO_RELEVANTE",
                    "categoria": event.get("category", ""),
                    "efeito": event.get("act_effect", ""),
                    "data_publicacao": event.get("publication_date", ""),
                    "edicao": event.get("edition_number", ""),
                    "publication_id": event.get("publication_id", ""),
                    "pagina": event.get("page", ""),
                    "nome_encontrado": event.get("found_name", ""),
                    "tipo_match": event.get("match_type", ""),
                    "similaridade": event.get("similarity", ""),
                    "trecho": " ".join(str(event.get("excerpt", "")).split()),
                    "link": event.get("original_url", ""),
                }
            )

        no_event_status = (
            "PESQUISA_INCOMPLETA_SEM_EVENTO_CONFIRMADO"
            if result.get("status") != "COMPLETED"
            else "SEM_EVENTO_RELEVANTE"
        )
        for name in no_event_names:
            writer.writerow(
                {
                    "nome": name,
                    "status": no_event_status,
                    "categoria": "",
                    "efeito": "",
                    "data_publicacao": "",
                    "edicao": "",
                    "publication_id": "",
                    "pagina": "",
                    "nome_encontrado": "",
                    "tipo_match": "",
                    "similaridade": "",
                    "trecho": "",
                    "link": "",
                }
            )


def main() -> int:
    args = parse_args()
    names_path = Path(args.names_file).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    names = read_names(names_path)
    if not names:
        print("ERROR: Nenhum nome válido encontrado no arquivo.")
        return 2

    checkpoint_path = output_dir / f"checkpoint_{args.start_date}_{args.end_date}.json"
    skip_ids: set[str] = set()
    prior_checkpoint: dict[str, object] = {}
    if args.resume and checkpoint_path.exists():
        prior_checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
        skip_ids = {
            str(item)
            for item in prior_checkpoint.get("processed_publication_ids", [])
            if str(item).strip()
        }

    processed_ids = set(skip_ids)

    def progress(payload: dict[str, object]) -> None:
        publication_id = str(payload.get("publication_id") or "")
        status = str(payload.get("status") or "")
        if publication_id and status == "COMPLETED":
            processed_ids.add(publication_id)
        checkpoint_path.write_text(
            json.dumps(
                {
                    "scope": "GURUPI_PREF",
                    "start_date": args.start_date,
                    "end_date": args.end_date,
                    "processed_publication_ids": sorted(processed_ids),
                    "last_progress": payload,
                    "updated_at": datetime.now().isoformat(),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            f"[{payload.get('edition_index')}/{payload.get('total_editions')}] "
            f"edição {payload.get('edition_number')} | "
            f"status={status} | eventos={payload.get('events')} | erros={payload.get('errors')}",
            flush=True,
        )

    print(f"SCOPE: GURUPI_PREF")
    print(f"PERIOD: {args.start_date} .. {args.end_date}")
    print(f"UNIQUE_NAMES: {len(names)}")
    print(f"RESUME: {bool(args.resume)}")
    print()

    service = GurupiPrefBulkSearchService()
    result = service.run(
        names=names,
        start_date=args.start_date,
        end_date=args.end_date,
        skip_publication_ids=skip_ids,
        progress_callback=progress,
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = output_dir / f"gurupi_pref_{args.start_date}_{args.end_date}_{timestamp}.json"
    csv_path = output_dir / f"gurupi_pref_{args.start_date}_{args.end_date}_{timestamp}.csv"

    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(csv_path, result)

    processed_ids.update(str(item) for item in result.get("processed_publication_ids", []))
    checkpoint_path.write_text(
        json.dumps(
            {
                "scope": "GURUPI_PREF",
                "start_date": args.start_date,
                "end_date": args.end_date,
                "processed_publication_ids": sorted(processed_ids),
                "completed": result.get("status") == "COMPLETED",
                "updated_at": datetime.now().isoformat(),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print(f"STATUS: {result.get('status')}")
    print(f"TOTAL_NAMES: {result.get('total_names')}")
    print(f"TOTAL_EDITIONS: {result.get('total_editions')}")
    print(f"PROCESSED_EDITIONS: {result.get('processed_editions')}")
    print(f"TOTAL_EVENTS: {result.get('total_events')}")
    print(f"NAMES_WITH_EVENTS: {result.get('names_with_events')}")
    print(f"NAMES_WITHOUT_EVENTS: {result.get('names_without_events')}")
    print(f"ERRORS: {len(result.get('errors') or [])}")
    print(f"CSV: {csv_path}")
    print(f"JSON: {json_path}")
    print(f"CHECKPOINT: {checkpoint_path}")
    return 0 if result.get("status") == "COMPLETED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
