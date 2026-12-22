from backend.core.config import settings
from backend.database.session import (
    create_db_engine,
    create_session_factory,
)


engine = create_db_engine(settings.database_url)

SessionLocal = create_session_factory(engine)
