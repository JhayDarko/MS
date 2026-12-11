import json
import tomllib
from importlib import import_module
from pathlib import Path


def test_configured_vercel_entrypoint_resolves_to_fastapi_app() -> None:
    root = Path(__file__).parents[1]
    config = tomllib.loads((root / "pyproject.toml").read_text())
    module_name, attribute_name = config["tool"]["vercel"]["entrypoint"].split(":")
    app = getattr(import_module(module_name), attribute_name)
    function_file = f"src/{module_name.replace('.', '/')}.py"
    vercel_config = json.loads((root / "vercel.json").read_text())

    assert app.title == "Last.fm Stats API"
    assert any(route.path == "/api/v1/health" for route in app.routes)
    assert function_file in vercel_config["functions"]
