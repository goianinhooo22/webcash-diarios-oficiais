from datetime import date
from pathlib import Path

from app.services.edition_text_index import EditionTextIndex


def _metadata(edition_id: str, publication_date: date) -> dict[str, object]:
    return {
        "edition_id": edition_id,
        "edition_number": edition_id,
        "publication_date": publication_date,
        "original_url": f"https://example.test/{edition_id}",
        "file_url": f"https://example.test/{edition_id}.pdf",
    }


def test_local_index_filters_exact_name_source_and_period(tmp_path: Path) -> None:
    index = EditionTextIndex(path=tmp_path / "index.db")
    index.index_edition(
        source_id="TOCANTINS_DOE",
        metadata=_metadata("100", date(2026, 3, 10)),
        pages=[
            {
                "page": 1,
                "text": "PORTARIA registra o óbito de MARIA DA SILVA TESTE.",
            }
        ],
        file_hash="hash-100",
    )
    index.index_edition(
        source_id="OUTRO_DIARIO",
        metadata=_metadata("200", date(2026, 3, 10)),
        pages=[{"page": 1, "text": "MARIA DA SILVA TESTE"}],
        file_hash="hash-200",
    )

    matches = index.find_edition_ids(
        source_id="TOCANTINS_DOE",
        names=["Maria da Silva Teste", "Maria da Silva"],
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 31),
    )

    assert matches["MARIA DA SILVA TESTE"] == {"100"}
    assert matches["MARIA DA SILVA"] == {"100"}
    assert index.find_page_matches(
        source_id="TOCANTINS_DOE",
        names=["Maria da Silva Teste"],
        start_date=date(2026, 3, 1),
        end_date=date(2026, 3, 31),
    )["MARIA DA SILVA TESTE"] == {"100": {1}}
    assert index.find_edition_ids(
        source_id="TOCANTINS_DOE",
        names=["Maria da Silva Teste"],
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
    )["MARIA DA SILVA TESTE"] == set()


def test_reindex_replaces_old_page_content_and_tracks_missing_ids(tmp_path: Path) -> None:
    index = EditionTextIndex(path=tmp_path / "index.db")
    metadata = _metadata("300", date(2026, 5, 20))
    index.index_edition(
        source_id="TOCANTINS_DOE",
        metadata=metadata,
        pages=[{"page": 1, "text": "JOAO ANTIGO"}],
        file_hash="first",
    )

    assert index.missing_edition_ids("TOCANTINS_DOE", ["300", "301"]) == {"301"}

    index.index_edition(
        source_id="TOCANTINS_DOE",
        metadata=metadata,
        pages=[{"page": 1, "text": "JOAO NOVO"}],
        file_hash="second",
    )
    old_match = index.find_edition_ids(
        source_id="TOCANTINS_DOE",
        names=["JOAO ANTIGO"],
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 31),
    )
    new_match = index.find_edition_ids(
        source_id="TOCANTINS_DOE",
        names=["JOAO NOVO"],
        start_date=date(2026, 5, 1),
        end_date=date(2026, 5, 31),
    )

    assert old_match["JOAO ANTIGO"] == set()
    assert new_match["JOAO NOVO"] == {"300"}
    assert index.status()["editions"] == 1
    assert index.status()["pages"] == 1
