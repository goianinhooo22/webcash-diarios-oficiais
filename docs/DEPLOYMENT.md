# DEPLOYMENT.md

Em produção, configure PostgreSQL, secrets e variáveis de ambiente.

O projeto usa `psycopg` 3, portanto a URL do SQLAlchemy deve utilizar o dialeto `postgresql+psycopg`.

Exemplo:

```env
DATABASE_URL=postgresql+psycopg://usuario:senha@host:5432/banco
DIARY_SOURCE_CODES=PALMAS_PREF
ADAPTER_TIMEOUT_SECONDS=20
AI_ENABLED=false
AI_PROVIDER=disabled
AI_DATA_MINIMIZATION=true
STORE_ORIGINAL_PDF=true
```

Antes de iniciar a aplicação em produção, execute as migrations:

```bash
alembic upgrade head
```

Não utilizar `Base.metadata.create_all()` como mecanismo de migration em produção.

A integração com IA continua opcional e deve permanecer desativada até o fluxo determinístico de coleta, extração e evidência estar validado.
