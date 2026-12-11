from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from lastfm_stats.config import get_settings


def create_db_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        connect_args={"prepare_threshold": None},
        poolclass=NullPool,
    )


def get_session() -> Iterator[Session]:
    engine = create_db_engine()
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()
