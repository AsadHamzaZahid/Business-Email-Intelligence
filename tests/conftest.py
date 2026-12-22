import pytest

from sqlalchemy import event

# Import models so SQLAlchemy registers all tables.
import backend.models  # noqa: F401

from backend.database.base import Base
from backend.database.session import (
    create_db_engine,
    create_session_factory,
)


@pytest.fixture
def db_session():
    """Provide an isolated temporary SQLite database for each test."""

    engine = create_db_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)

    SessionFactory = create_session_factory(engine)

    try:
        with SessionFactory() as db:
            yield db
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
