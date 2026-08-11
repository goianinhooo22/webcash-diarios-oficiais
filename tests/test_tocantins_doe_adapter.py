from app.adapters.tocantins.diario import TocantinsDOEAdapter


def test_tocantins_adapter_parses_realistic_result_row() -> None:
    adapter = TocantinsDOEAdapter()
    html = """
    <html>
      <body>
        <h2>Resultados da busca</h2>
        <table>
          <tr>
            <th>Edição</th><th>Data</th><th>Download</th>
          </tr>
          <tr>
            <td>Diário Oficial Nº 6.845</td>
            <td>12/02/2026</td>
            <td><a href="https://doe.to.gov.br/diario/12345/download">Baixar</a></td>
          </tr>
        </table>
      </body>
    </html>
    """

    # O portal pode formatar o número público com ponto; o ID interno do download
    # continua sendo a chave física utilizada pelo sistema.
    normalized_html = html.replace("6.845", "6845")
    results = adapter.search_remote(
        "JOAO SILVA",
        "12/02/2026",
        "12/02/2026",
        html_text=normalized_html,
    )

    assert len(results) == 1
    assert results[0]["edition_number"] == "6845"
    assert results[0]["edition_id"] == "12345"
    assert results[0]["publication_date"] == "12/02/2026"
    assert results[0]["file_url"] == "https://doe.to.gov.br/diario/12345/download"


def test_tocantins_adapter_returns_zero_when_results_page_has_no_rows() -> None:
    adapter = TocantinsDOEAdapter()
    html = """
    <html>
      <body>
        <h2>Resultados da busca</h2>
        <table>
          <tr><th>Edição</th><th>Data</th><th>Download</th></tr>
        </table>
      </body>
    </html>
    """

    results = adapter.search_remote(
        "NOME INEXISTENTE",
        "01/01/2026",
        "31/01/2026",
        html_text=html,
    )

    assert results == []


def test_tocantins_adapter_builds_expected_search_parameters() -> None:
    adapter = TocantinsDOEAdapter()
    captured: dict[str, str] = {}

    def fake_fetch(url: str) -> str:
        captured["url"] = url
        return "<h2>Resultados da busca</h2><table></table>"

    adapter._fetch_url = fake_fetch  # type: ignore[method-assign]
    adapter.search_remote("MARIA SOUZA", "02/01/2026", "15/01/2026")

    url = captured["url"]
    assert "por=texto" in url
    assert "texto=MARIA+SOUZA" in url
    assert "data-inicial=2026-01-02" in url
    assert "data-final=2026-01-15" in url


def test_tocantins_adapter_physical_source_metadata() -> None:
    adapter = TocantinsDOEAdapter()
    info = adapter.get_source_info()

    assert info["id"] == "TOCANTINS_DOE"
    assert info["adapter_name"] == "TocantinsDOEAdapter"
