from lastfm_stats.config import Settings


def test_default_timezone() -> None:
    settings = Settings()
    assert settings.user_timezone == "Europe/Madrid"


def test_database_url_is_configurable(monkeypatch) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://test:test@localhost:5432/test",
    )
    settings = Settings()
    assert settings.database_url.endswith("/test")
