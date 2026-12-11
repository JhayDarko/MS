from api.index import app


def test_vercel_entrypoint_exports_fastapi_app() -> None:
    assert app.title == "Last.fm Stats API"
    assert any(route.path == "/api/v1/health" for route in app.routes)
