import pytest

from app.core.security import validate_url


@pytest.mark.parametrize(
    "url",
    [
        "https://diariooficial.palmas.to.gov.br/",
        "https://www.palmas.to.gov.br/",
        "https://diariooficial.to.gov.br/busca?por=texto",
        "https://doe.to.gov.br/diario/5749/download",
        "https://diariooficial.araguaina.to.gov.br/",
        "https://diariooficial.araguaina.to.gov.br/Arquivo/DiarioOficial/pdf/2706.pdf",
        "https://araguaina.to.gov.br/diarios/2026/3569/edicao-n-3569-de-10-08-2026.pdf",
        "https://api-araguaina.barcodigital.com.br/api/",
    ],
)
def test_validate_url_accepts_only_known_official_hosts(url: str) -> None:
    assert validate_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/diario.pdf",
        "https://diariooficial.to.gov.br.evil.example/arquivo.pdf",
        "https://doe.to.gov.br.evil.example/diario/1/download",
        "https://diariooficial.araguaina.to.gov.br.evil.example/arquivo.pdf",
        "https://araguaina.to.gov.br.evil.example/diario.pdf",
        "https://api-araguaina.barcodigital.com.br.evil.example/api/",
    ],
)
def test_validate_url_rejects_hosts_outside_allowlist(url: str) -> None:
    with pytest.raises(ValueError, match="Host não permitido"):
        validate_url(url)


def test_validate_url_rejects_non_http_protocols() -> None:
    with pytest.raises(ValueError, match="URL inválida"):
        validate_url("file:///etc/passwd")
