"""Camada de banco de dados.

O schema é administrado pelo Alembic. Este módulo não cria tabelas automaticamente.
"""

from app.database.session import SessionLocal, engine

__all__ = ["SessionLocal", "engine"]
