# Replit / Arquitetura

- Não invente URLs, APIs ou seletores CSS. Sempre use portas oficiais e páginas públicas confirmadas.
- O projeto deve manter separação entre coleta, parsing, pesquisa, IA, banco e interface.
- O primeiro adapter real implementado é Palmas. Ele usa a busca oficial via `resultado-pesquisa/`.
- O banco deve ser PostgreSQL em produção, mas os modelos e a estrutura inicial podem ser validados localmente com SQLAlchemy.
- IA é opcional e nunca substitui o crawler/incorporações determinísticas.
- Novos diários devem ser adicionados via novo adapter e registro de Source, sem reescrever o fluxo principal.
