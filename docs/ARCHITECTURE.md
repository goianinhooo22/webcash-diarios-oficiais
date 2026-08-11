# ARCHITECTURE.md

A arquitetura separa coleta, parsing, banco, serviços e interface.

## Fundamentos

- `app/core/config.py` centraliza configurações de ambiente e fontes habilitadas.
- `app/adapters/registry.py` mantém uma lista configurável de adapters de diários oficiais.
- `app/database/` contém modelos SQLAlchemy e utilitários de inicialização.
- `app/services/` expõe a camada de domínio para criar pesquisas e gerenciar resultados.

## Fluxo de alto nível

1. O cliente cria uma pesquisa via `POST /api/searches`.
2. A rota usa `SearchService` para validar o payload e persistir a pesquisa.
3. `SearchRepository` grava as entidades `Search`, `SearchPerson` e `SearchSource`.
4. As fontes ativas são controladas por configuração e expostas por `GET /api/sources`.

## Extensibilidade

- Novos adapters podem ser adicionados em `app/adapters/` e registrados em `app/adapters/registry.py`.
- Fontes ativas podem ser habilitadas via a variável de ambiente `DIARY_SOURCE_CODES`.
