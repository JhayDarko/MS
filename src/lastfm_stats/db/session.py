from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from lastfm_stats.config import get_settings


def create_db_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


def get_session() -> Iterator[Session]:
    engine = create_db_engine()
    with Session(engine) as session:
        yield session
