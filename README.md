# Last.fm Stats

Backend personal para importar, normalizar y analizar reproducciones de Last.fm.

## Requisitos

- Python 3.12
- PostgreSQL 15+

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

Añade tu `LASTFM_API_KEY` y `LASTFM_USERNAME` a `.env` para usar la sincronización.
La primera ejecución importa el historial hasta un límite temporal fijo; las siguientes
consultan desde el último límite con un solapamiento de cinco minutos. La restricción
única de la base evita duplicados. El tema "now playing" se muestra, pero no se guarda
como scrobble.

## Migraciones

```powershell
alembic upgrade head
alembic downgrade base
alembic upgrade head
```

## Sincronización

```powershell
lastfm-stats sync
lastfm-stats sync --overlap-seconds 300
```

## Pruebas y calidad

```powershell
pytest
ruff check .
black --check .
```

## Vercel (esqueleto API)

El entrypoint convencional `app.py` reexporta la instancia FastAPI definida en
`src/lastfm_stats/api/app.py`; `pyproject.toml` selecciona `app:app` y
`requirements.txt` instala el paquete del proyecto para que el layout `src/` sea
importable durante el build. El endpoint
`GET /api/v1/health` verifica la conexión a PostgreSQL y devuelve HTTP 503 si la
base no está disponible. La especificación OpenAPI está en `/openapi.json`.

En Vercel configura `DATABASE_URL` con la URL del **pooler en modo transacción**
de Supabase/Neon. Para ejecutar Alembic desde local o CI, usa `DATABASE_URL_DIRECT`
con la URL directa; nunca se ejecutan migraciones al iniciar una función. El motor
de runtime usa `NullPool` y desactiva los prepared statements de Psycopg para que
la conexión sea compatible con PgBouncer.

Vercel toma los secretos desde Project Settings → Environment Variables. Configura
la región de la función en el dashboard para que coincida con la región de la base
de datos. La configuración de función excluye `tests/`, `docs/` y `alembic/` del
bundle y fija un máximo de 10 segundos para esta API mínima.

Para validar la ruta localmente:

```powershell
python -m pip install -r requirements.txt
vercel dev
```

Usa Vercel CLI 48.1.8 o posterior para desarrollar o compilar la aplicación FastAPI.
Las dependencias del comando CLI se instalan con `python -m pip install -e ".[cli]"`;
el entorno de desarrollo completo usa `.[dev]`.

La URL pooler y las variables de Vercel requieren valores de la cuenta del usuario;
no se incluyen credenciales en el repositorio.
