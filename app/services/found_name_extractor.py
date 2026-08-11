import re

from app.utils.names import normalize_name


_UPPER_WORD = r"[A-ZÁÀÂÃÉÈÊÍÌÎÓÒÔÕÚÙÛÇ]{2,}"
_UPPER_NAME_RE = re.compile(rf"\b{_UPPER_WORD}(?:\s+{_UPPER_WORD})+\b")


def extract_found_name(text: str, searched_name: str) -> str:
    """Retorna o nome visível no Diário quando ele puder ser extraído com segurança.

    O nome pesquisado pode ser parcial (ex.: ``Joelson Soares``), enquanto o ato
    oficial traz o nome completo (ex.: ``JOELSON SOARES DA SILVA``). A extração é
    deliberadamente conservadora: só amplia o nome quando encontra uma sequência
    clara em caixa alta contendo a consulta normalizada. Caso contrário, mantém a
    entrada original para não fabricar sobrenomes ou capturar texto administrativo.
    """
    searched = " ".join((searched_name or "").split())
    normalized_searched = normalize_name(searched)
    if not normalized_searched:
        return searched

    for raw_line in (text or "").splitlines():
        line = " ".join(raw_line.split())
        if normalized_searched not in normalize_name(line):
            continue

        candidates = _UPPER_NAME_RE.findall(line)
        matching = [
            candidate.strip()
            for candidate in candidates
            if normalized_searched in normalize_name(candidate)
        ]
        if matching:
            # Prefere o menor bloco que ainda contenha a consulta. Isso reduz a
            # chance de engolir palavras administrativas em documentos todo em caixa alta.
            return min(matching, key=lambda value: len(value.split()))

    return searched
