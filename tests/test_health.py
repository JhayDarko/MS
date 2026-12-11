from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import NullPool

from lastfm_stats.api import app as api_module
from lastfm_stats.api.app import app
from lastfm_stats.db import session as database_session

client = TestClient(app)


def test_health_returns_ok_when_database_connection_succeeds(monkeypatch) -> None:
    monkeypatch.setattr(api_module, "create_db_engine", lambda: _HealthyEngine())

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_returns_503_when_database_connection_fails(monkeypatch) -> None:
    monkeypatch.setattr(api_module, "create_db_engine", lambda: _UnavailableEngine())

    response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {"detail": {"status": "unavailable", "database": "unavailable"}}


def test_database_engine_uses_null_pool_for_serverless_connections(monkeypatch) -> None:
    class SettingsStub:
        database_url = "postgresql+psycopg://user:password@pooler.example.test:6543/db"

    monkeypatch.setattr(database_session, "get_settings", lambda: SettingsStub())
    engine = database_session.create_db_engine()
    try:
        assert isinstance(engine.pool, NullPool)
    finally:
        engine.dispose()


class _HealthyConnection:
    def __enter__(self) -> "_HealthyConnection":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    @staticmethod
    def execute(statement: object) -> object:
        return statement


class _HealthyEngine:
    disposed = False

    @staticmethod
    def connect() -> _HealthyConnection:
        return _HealthyConnection()

    def dispose(self) -> None:
        self.disposed = True


class _UnavailableEngine:
    @staticmethod
    def connect() -> _HealthyConnection:
        raise OperationalError("SELECT 1", {}, Exception("connection unavailable"))

    @staticmethod
    def dispose() -> None:
        return None
