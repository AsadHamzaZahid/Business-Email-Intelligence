from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def create_db_engine(
    database_url: str,
    echo: bool = False,
) -> Engine:
    """Create the SQLAlchemy database engine."""
    return create_engine(
        database_url,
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
