from urllib.parse import urlparse


ALLOWED_HOSTS = {
    "diariooficial.palmas.to.gov.br",
    "www.palmas.to.gov.br",
    "diariooficial.to.gov.br",
    "doe.to.gov.br",
    "diariooficial.araguaina.to.gov.br",
    "araguaina.to.gov.br",
    "api-araguaina.barcodigital.com.br",
    "diariooficial.gurupi.to.gov.br",
    "dom.cariri.to.gov.br",
    "diario.formosodoaraguaia.to.gov.br",
    "diariooficial.s3.us-east-2.amazonaws.com",
    "diariodomunicipio.sjc.sp.gov.br",
    "guarai.to.gov.br",
    "www.diariomunicipal.com.br",
    "www-storage.voxtecnologia.com.br",
}


def validate_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("URL inválida")

    hostname = (parsed.hostname or "").lower()
    if hostname not in ALLOWED_HOSTS:
        raise ValueError("Host não permitido")
    return url


def validate_search_payload(payload: dict[str, object]) -> None:
    if not isinstance(payload.get("names"), list) or not payload["names"]:
        raise ValueError("names deve ser uma lista não vazia")
