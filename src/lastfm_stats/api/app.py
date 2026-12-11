from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from lastfm_stats.db.session import create_db_engine

app = FastAPI(
    title="Last.fm Stats API",
    version="1.0.0",
    description="Personal listening statistics API.",
)


@app.get("/api/v1/health", tags=["health"])
def health() -> dict[str, str]:
    """Report API health after verifying PostgreSQL connectivity."""
    engine = create_db_engine()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail={"status": "unavailable", "database": "unavailable"},
        ) from None
    finally:
        engine.dispose()
    return {"status": "ok", "database": "ok"}
