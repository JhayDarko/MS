# Last.fm Stats

Backend personal para importar, normalizar y analizar reproducciones de Last.fm.

## Requisitos

- Python 3.12
- PostgreSQL

## Configuracion

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
copy .env.example .env
```

Configura `DATABASE_URL` en `.env`. Para crear la base local se puede usar:

```powershell
docker run --name lastfm-postgres -e POSTGRES_USER=lastfm -e POSTGRES_PASSWORD=lastfm -e POSTGRES_DB=lastfm_stats -p 5432:5432 -d postgres:16
```

## Migraciones

```powershell
alembic upgrade head
alembic downgrade base
alembic upgrade head
```

## Pruebas y calidad

```powershell
pytest
ruff check .
black --check .
```
