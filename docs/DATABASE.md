# DATABASE.md

O projeto usa SQLAlchemy com modelos declarativos e está preparado para PostgreSQL em produção.

O banco de dados é inicializado via `app.database.init_db()` ou `python scripts/init_db.py`.

Entidades principais:
- Source
- Edition
- Publication
- Search
- SearchPerson
- SearchSource
- SearchResult
- Evidence
