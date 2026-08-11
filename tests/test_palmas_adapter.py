from pathlib import Path

from app.adapters.palmas.diario import PalmasAdapter


def test_palmas_adapter_parses_fixture_results() -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "palmas_search_results.html"
    html = fixture_path.read_text(encoding="utf-8")

    adapter = PalmasAdapter()
    results = adapter.list_editions("01/01/2026", "31/07/2026", html_text=html)

    assert len(results) == 2
    assert results[0]["edition_number"] == "4006"
    assert results[0]["publication_date"] == "05/08/2026"
    assert results[0]["edition_id"] == "4238"


def test_palmas_adapter_does_not_treat_latest_editions_as_search_results_when_zero_results() -> None:
    html = """
    <html><body>
      <div class="alert">Nenhum registro encontrado.</div>
      <h2>Últimos Diários</h2>
      <table>
        <tr><td>3998</td><td>24/07/2026</td><td><a href="/download/diario/4230/">baixar</a></td></tr>
      </table>
    </body></html>
    """

    adapter = PalmasAdapter()
    results = adapter.search_remote("NOME QUE NAO EXISTE", "01/01/2026", "31/07/2026", html_text=html)

    assert results == []
