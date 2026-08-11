# Sistema de Pesquisa Inteligente em Diários Oficiais

Este projeto inicial implementa a fundação arquitetural e um primeiro adapter real para o Diário Oficial de Palmas.

## Estrutura

- app/: aplicação FastAPI, serviços, adapters e utilidades
- docs/: documentação e auditoria das fontes
- tests/: testes unitários e fixtures
- scripts/: comandos de diagnóstico e sincronização

## Como iniciar

1. Crie um ambiente virtual e instale as dependências:
   `pip install -r requirements.txt`
2. Inicialize o banco de dados local (SQLite por padrão):
   `python scripts/init_db.py`
3. Execute a aplicação:
   `uvicorn app.main:app --reload`
4. Consulte `http://127.0.0.1:8000/api/health`.

## Sources and adapters

O projeto utiliza um registry de adapters configurável para fontes de diários oficiais.
Atualmente há suporte para o Diário Oficial de Palmas via `app/adapters/palmas/diario.py`.

O adapter de Palmas usa a busca pública oficial do portal:
- homepage: https://diariooficial.palmas.to.gov.br/
- endpoint de pesquisa: https://diariooficial.palmas.to.gov.br/resultado-pesquisa/

As fontes habilitadas podem ser controladas com `DIARY_SOURCE_CODES`.
Mais detalhes em docs/SOURCE_AUDIT.md e docs/ARCHITECTURE.md.
