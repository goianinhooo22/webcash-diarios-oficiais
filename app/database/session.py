from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from threading import RLock

from app.core.config import settings


database_write_lock = RLock()

engine_options: dict[str, object] = {"pool_pre_ping": True}
if settings.database_url.startswith("sqlite"):
    engine_options["connect_args"] = {
        "check_same_thread": False,
        "timeout": settings.sqlite_busy_timeout_seconds,
    }

engine = create_engine(settings.database_url, **engine_options)


if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _configure_sqlite_connection(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute(
            f"PRAGMA busy_timeout={max(1, settings.sqlite_busy_timeout_seconds) * 1000}"
        )
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def configure_database() -> None:
    """Enable SQLite's concurrent reader/writer mode before search jobs start."""
    if engine.dialect.name != "sqlite":
        return
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        connection.exec_driver_sql("PRAGMA synchronous=NORMAL")


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)
