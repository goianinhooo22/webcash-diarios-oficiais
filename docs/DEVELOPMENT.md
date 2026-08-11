# DEVELOPMENT.md

## Testar um adapter

`python scripts/test_source.py palmas`

## Inicializar o banco de dados

`python scripts/init_db.py`

## Executar a API

`uvicorn app.main:app --reload`

## Configurar fontes habilitadas

Use `DIARY_SOURCE_CODES` para listar os códigos de fontes que serão expostos pela API. Por exemplo:

`DIARY_SOURCE_CODES=PALMAS_PREF`
