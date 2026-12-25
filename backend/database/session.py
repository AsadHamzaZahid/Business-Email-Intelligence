from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker


def normalize_database_url(database_url: str) -> str:
    """
    Select psycopg 3 when a PostgreSQL URL has no explicit driver.

    Explicitly configured drivers are preserved.
    """
    url = make_url(database_url)

    if (
        url.get_backend_name() == "postgresql"
        and url.drivername == "postgresql"
    ):
        url = url.set(drivername="postgresql+psycopg")

    return url.render_as_string(hide_password=False)


def create_db_engine(
    database_url: str,
    echo: bool = False,
) -> Engine:
    """Create the SQLAlchemy database engine."""
    return create_engine(
        normalize_database_url(database_url),
        echo=echo,
        pool_pre_ping=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a reusable factory for database sessions."""
    return sessionmaker(
        bind=engine,
        class_=Session,
        expire_on_commit=False,
    )
