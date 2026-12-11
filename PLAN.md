# PLAN.md — Last.fm Stats

> Archivo maestro del proyecto. **Copilot: lee este archivo completo antes de cada tarea** y vuelve a consultarlo cuando haya dudas. Si una instrucción del chat contradice este archivo, pregunta antes de actuar. Al terminar una tarea, marca su casilla en la sección "Progreso" y registra decisiones en "Registro de decisiones".

---

## 0. Cómo usar este archivo

- El usuario te pedirá cosas como: "Ejecuta la Fase 2", "Haz solo la tarea 3.2" o "Revisa que la Fase 1 cumpla sus criterios de aceptación".
- Trabaja **una fase (o tarea) a la vez**. No adelantes fases futuras.
- Antes de empezar una fase: resume en 3–6 líneas qué harás y qué archivos tocarás. Espera confirmación si la fase cambia el esquema de base de datos.
- Al terminar: lista qué quedó hecho, cómo probarlo y qué decisiones tomaste.
- Si falta información (claves de API, ejemplos reales de datos), **pídela; no la inventes**.
- Si una regla puede dar falsos positivos (por ejemplo, separar artistas por `&`), **pregunta en vez de decidir en silencio**.
- No añadas dependencias sin justificarlas. No cambies el esquema sin generar una migración.

---

## 1. Objetivo del proyecto

Aplicación personal que centraliza mis reproducciones de Last.fm y las **normaliza contra la realidad** (no contra los metadatos de cada reproductor), para generar estadísticas tipo recap/Wrapped más precisas y personalizadas que las de Last.fm.

Capacidades objetivo:

1. Importar y sincronizar mis scrobbles desde la API de Last.fm (histórico completo + incremental + "now playing").
2. Limpiar títulos (quitar `(Official Video)`, etc.).
3. Manejar **varios artistas por tema** (no agruparlos como uno solo), pasar los featurings a artistas del tema, tratar dúos con `&` como uno solo cuando corresponda y separar por comas/`&`/otros cuando sean artistas distintos.
4. Obtener **créditos reales** de cada canción (hay temas donde la colaboración no aparece ni en el título ni en el artista).
5. **Unificar reproducciones de la misma canción** venga de donde venga (YouTube Music, YouTube, otras), y aprender de mis confirmaciones.
6. Guardar la máxima información útil: duración, tiempo de reproducción, géneros, idioma, país de origen y país de residencia de los artistas.
7. Estadísticas y rankings por día, semana, mes, año, total e intervalos personalizados; vista en tiempo casi real.
8. (Fase final, aparte) IA local ligera para hacer preguntas sobre mis reproducciones.

---

## 2. Contexto de los datos (importante)

- Mi fuente principal es **YouTube Music**; a veces **YouTube**. Los scrobbles llegan a Last.fm desde un scrobbler (probablemente de navegador). El código debe ser **independiente de la fuente**.
- **YouTube Music:** título normalmente limpio y artista correcto.
- **YouTube:** el "título" es el del video (`Travis Scott - I Know (Official Video)`) y el "artista" es el canal (`TravisScottVevo`, `Artista - Topic`, o el nombre del canal del usuario que subió el video).
- La misma canción puede aparecer de varias formas y debe contarse **una sola vez** en las estadísticas.
- Last.fm trata `Artista A & Artista B` como un solo artista; aquí no.
- Algunas colaboraciones no aparecen ni en título ni en artista (álbumes de Travis Scott, Kanye West, etc.): hay que obtener créditos reales de fuentes externas.

---

## 3. Stack y convenciones

- **Python 3.12**, **FastAPI**, **SQLAlchemy 2** + **Alembic**, **PostgreSQL** (local o Supabase), **httpx**, **pydantic v2**, **pytest**.
- Frontend (Fase 6): React o Streamlit; por ahora solo backend + CLI (usa `typer`).
- Configuración con variables de entorno (`.env`, con `.env.example` versionado). Nunca subir secretos.
- Código tipado, funciones pequeñas, docstrings breves, formateo con `ruff` y `black`.
- Pruebas con `pytest`; los casos de prueba de normalización viven en `tests/fixtures/` como archivos JSON/YAML con datos reales.
- Zona horaria: guardar todo en **UTC**; la zona horaria del usuario es configurable (`USER_TIMEZONE`) y solo se aplica al agrupar por día/semana/mes.

Estructura de carpetas propuesta (confirmar antes de crear):

```
lastfm-stats/
├─ PLAN.md
├─ README.md
├─ .env.example
├─ pyproject.toml
├─ alembic/
├─ src/lastfm_stats/
│  ├─ config.py
│  ├─ db/            # modelos, sesión, repositorios
│  ├─ clients/       # lastfm.py, musicbrainz.py, genius.py, discogs.py
│  ├─ ingest/        # sincronización
│  ├─ normalize/     # limpieza, extracción de feats, separación de artistas
│  ├─ resolve/       # matching, cola de revisión, aprendizaje
│  ├─ enrich/        # créditos, duración, géneros, países, idioma
│  ├─ stats/         # consultas y vistas de estadísticas
│  ├─ api/           # FastAPI
│  └─ cli/           # comandos typer
└─ tests/
```

---

## 4. Reglas de diseño (obligatorias)

1. **El dato crudo nunca se modifica.** Todo lo normalizado es derivado y se puede recalcular desde cero.
2. **Toda decisión automática guarda `source`, `confidence` y `manual_override`.** Una corrección manual siempre gana sobre cualquier regla o fuente externa.
3. **Todo lo que yo confirme o corrija se guarda como regla persistente** y se aplica retroactivamente; nunca se vuelve a preguntar lo mismo.
4. **Límites de APIs:** MusicBrainz máx. 1 petición/segundo con `User-Agent` descriptivo (`LastfmStats/0.1 (contacto)`); cachear toda respuesta externa en la tabla `api_cache`.
5. **Idempotencia:** ejecutar cualquier proceso dos veces no duplica ni corrompe datos.
6. **Reprocesable:** debe existir un comando que borre y recalcule todo lo derivado (`normalize`, `resolve`, `enrich`) sin tocar los scrobbles crudos ni mis decisiones manuales.
7. **Conteo de artistas:** un tema con varios artistas cuenta como **una reproducción completa para cada artista**.
8. **Tiempo escuchado** = `duración canónica × número de scrobbles` (estimación; Last.fm no registra cuánto escuché realmente). Documentarlo en la API y dejar `ms_played` (nullable) preparado para fuentes futuras con tiempo real.
9. Ante datos ambiguos, **prefiere dejar "sin resolver" y mandarlo a revisión** antes que adivinar.

---

## 5. Modelo de datos

Esquema base en PostgreSQL (ajustar tipos si hace falta, pero **mantener la separación crudo / canónico**). Entregar como migraciones Alembic y un diagrama Mermaid en `docs/schema.md`.

```sql
-- Lo que reporta cada plataforma, tal cual
CREATE TABLE source_track (
  id            BIGSERIAL PRIMARY KEY,
  raw_title     TEXT NOT NULL,
  raw_artist    TEXT NOT NULL,
  raw_album     TEXT,
  lastfm_mbid   TEXT,
  platform      TEXT,               -- 'youtube_music' | 'youtube' | 'unknown'
  recording_id  BIGINT,             -- FK a recording, nullable hasta resolver
  UNIQUE (raw_title, raw_artist, raw_album)
);

CREATE TABLE scrobble (
  id               BIGSERIAL PRIMARY KEY,
  played_at        TIMESTAMPTZ NOT NULL,   -- UTC
  source_track_id  BIGINT NOT NULL REFERENCES source_track(id),
  ms_played        INTEGER,                -- opcional, fuentes futuras
  UNIQUE (played_at, source_track_id)
);

-- Canción canónica
CREATE TABLE recording (
  id            BIGSERIAL PRIMARY KEY,
  title         TEXT NOT NULL,             -- título limpio
  version_label TEXT,                      -- 'Remix', 'Live', 'Sped Up', etc.
  duration_ms   INTEGER,
  language      TEXT,                      -- ISO 639-1/3
  mbid          UUID UNIQUE,
  isrc          TEXT,
  release_year  INTEGER
);
ALTER TABLE source_track
  ADD CONSTRAINT fk_source_recording FOREIGN KEY (recording_id) REFERENCES recording(id);

CREATE TABLE artist (
  id                 BIGSERIAL PRIMARY KEY,
  name               TEXT NOT NULL,
  sort_name          TEXT,
  mbid               UUID UNIQUE,
  origin_country     CHAR(2),              -- ISO 3166-1 alpha-2
  residence_country  CHAR(2),              -- nullable; si difiere del origen
  primary_language   TEXT,
  is_group           BOOLEAN
);

CREATE TABLE artist_alias (
  id         BIGSERIAL PRIMARY KEY,
  alias      TEXT NOT NULL,                -- ej. 'TravisScottVevo'
  alias_norm TEXT NOT NULL UNIQUE,         -- versión normalizada para búsqueda
  artist_id  BIGINT NOT NULL REFERENCES artist(id)
);

CREATE TABLE recording_artist (
  recording_id    BIGINT NOT NULL REFERENCES recording(id),
  artist_id       BIGINT NOT NULL REFERENCES artist(id),
  role            TEXT NOT NULL,           -- 'primary' | 'featuring'
  position        SMALLINT NOT NULL,
  credit_source   TEXT NOT NULL,           -- 'manual'|'musicbrainz'|'genius'|'discogs'|'parsed'
  confidence      NUMERIC(3,2),
  manual_override BOOLEAN NOT NULL DEFAULT FALSE,
  PRIMARY KEY (recording_id, artist_id, role)
);

CREATE TABLE genre (id BIGSERIAL PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE recording_genre (
  recording_id BIGINT REFERENCES recording(id),
  genre_id     BIGINT REFERENCES genre(id),
  weight       NUMERIC(4,3),
  source       TEXT,
  PRIMARY KEY (recording_id, genre_id)
);
CREATE TABLE artist_genre (
  artist_id BIGINT REFERENCES artist(id),
  genre_id  BIGINT REFERENCES genre(id),
  weight    NUMERIC(4,3),
  source    TEXT,
  PRIMARY KEY (artist_id, genre_id)
);

-- Memoria de aprendizaje: decisiones de unión
CREATE TABLE track_match (
  id              BIGSERIAL PRIMARY KEY,
  source_track_id BIGINT NOT NULL REFERENCES source_track(id),
  recording_id    BIGINT NOT NULL REFERENCES recording(id),
  decision        TEXT NOT NULL,           -- 'auto' | 'confirmed' | 'rejected'
  confidence      NUMERIC(3,2),
  decided_by      TEXT NOT NULL,           -- 'system' | 'user'
  decided_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (source_track_id, recording_id)
);

-- Cola de revisión
CREATE TABLE review_item (
  id              BIGSERIAL PRIMARY KEY,
  kind            TEXT NOT NULL,           -- 'match' | 'credits' | 'artist_split' | 'artist_identity'
  source_track_id BIGINT REFERENCES source_track(id),
  payload         JSONB NOT NULL,          -- candidatos y contexto
  status          TEXT NOT NULL DEFAULT 'pending',  -- 'pending' | 'resolved' | 'skipped'
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Reglas editables
CREATE TABLE correction_rule (
  id        BIGSERIAL PRIMARY KEY,
  kind      TEXT NOT NULL,                 -- 'title_strip' | 'artist_strip' | 'feat_marker' | 'separator'
  pattern   TEXT NOT NULL,                 -- regex
  action    TEXT NOT NULL,
  priority  INTEGER NOT NULL DEFAULT 100,
  active    BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE artist_separator_exception (
  id   BIGSERIAL PRIMARY KEY,
  name TEXT NOT NULL UNIQUE                -- 'Tyler, The Creator', 'Earth, Wind & Fire', 'AC/DC', 'Simon & Garfunkel'
);

CREATE TABLE api_cache (
  source     TEXT NOT NULL,
  cache_key  TEXT NOT NULL,
  response   JSONB NOT NULL,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (source, cache_key)
);

CREATE TABLE sync_state (
  key   TEXT PRIMARY KEY,                  -- 'lastfm_last_ts', etc.
  value TEXT NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Índices mínimos: `scrobble(played_at)`, `scrobble(source_track_id)`, `source_track(recording_id)`, `recording_artist(artist_id)`, `artist_alias(alias_norm)`.

---

## 6. Fases de trabajo

Cada fase tiene tareas y **criterios de aceptación**. No se pasa a la siguiente sin cumplirlos y sin mi aprobación.

### Fase 0 — Base del proyecto
**Tareas**
- 0.1 Crear estructura de carpetas, `pyproject.toml`, `.env.example`, `README.md`.
- 0.2 Configuración (`config.py`) y conexión a PostgreSQL.
- 0.3 Alembic inicializado y migración con el esquema de la sección 5.
- 0.4 `pytest`, `ruff` y CI básico (GitHub Actions).

**Aceptación:** el proyecto arranca, la migración se aplica y revierte sin errores, las pruebas de ejemplo pasan.

### Fase 1 — Ingesta de Last.fm
**Tareas**
- 1.1 Cliente de Last.fm (`user.getRecentTracks`) con paginación, reintentos con backoff y manejo de errores de la API.
- 1.2 Importación del historial completo la primera vez.
- 1.3 Sincronización incremental con `sync_state` y el parámetro `from`.
- 1.4 Tratar el "now playing" como dato aparte (no es un scrobble definitivo).
- 1.5 Detección de plataforma en `source_track.platform` con heurísticas (canal terminado en `VEVO`/`- Topic`, título con formato `Artista - Título`, etc.).
- 1.6 Comando CLI: `lastfm-stats sync`.

**Aceptación:** correr `sync` dos veces seguidas no duplica filas; la cantidad de scrobbles coincide con el total de mi perfil de Last.fm (±los del "now playing").

### Fase 2 — Normalización textual
**Tareas**
- 2.1 Limpieza de títulos desde `correction_rule` (regex configurables). Quitar: `(Official Video)`, `(Official Music Video)`, `(Official Audio)`, `[Audio]`, `(Lyrics)`, `(Lyric Video)`, `(Visualizer)`, `(Video Oficial)`, `HD`, `4K`, `| ...` al final, etc. **No borrar** versiones reales (`Remix`, `Live`, `Sped Up`, `Slowed`, `Acoustic`, `Remaster`): extraerlas a `version_label`.
- 2.2 Para fuente YouTube: si el artista parece un canal (`Vevo`, `- Topic`, nombre ≠ artista), extraer artista y título reales desde el título del video con el patrón `Artista - Título`.
- 2.3 Extracción de featurings (`feat.`, `ft.`, `featuring`, `with`, `(prod. ...)` este último NO es artista) del título **y** del campo artista; los featurings pasan al conjunto de artistas con rol `featuring`.
- 2.4 Separación de artistas por `,`, `&`, `x`, `/`, `and`, `y`, `+` respetando `artist_separator_exception`. Un `&` puede ser dúo único (Simon & Garfunkel) o colaboración (Drake & Future): si no hay certeza (MusicBrainz o regla manual), enviar a la cola de revisión.
- 2.5 Función pura `normalize_text()` (minúsculas, sin acentos, sin puntuación, espacios colapsados) usada para búsquedas y alias.
- 2.6 Todas las reglas leen de `correction_rule` y se pueden recalcular.

**Aceptación:** una batería de al menos 40 casos reales en `tests/fixtures/normalization.yaml` pasa al 100 %.

Ejemplos mínimos que deben pasar:

| Entrada (título / artista) | Título limpio | Artistas |
|---|---|---|
| `Travis Scott - I Know (Official Video)` / `TravisScottVevo` | `I Know` | Travis Scott |
| `SICKO MODE (feat. Drake)` / `Travis Scott` | `SICKO MODE` | Travis Scott (primary), Drake (featuring) |
| `Song` / `Artist A, Artist B & Artist C` | `Song` | A, B, C (primary) |
| `The Sound of Silence` / `Simon & Garfunkel` | igual | Simon & Garfunkel (un solo artista) |
| `Song [Official Audio]` / `Tyler, The Creator` | `Song` | Tyler, The Creator (excepción) |
| `Song (Remix)` / `Artist` | `Song` + `version_label=Remix` | Artist |
| `Song (prod. Metro Boomin)` / `Artist` | `Song` | Artist (el productor no es artista) |

### Fase 3 — Resolución de entidades (la más importante)
**Tareas**
- 3.1 Cliente de MusicBrainz con rate limit, `User-Agent` y caché en `api_cache`.
- 3.2 Matching automático de `source_track` → `recording`: por ISRC si existe; si no, por título limpio + artista(s) + duración (tolerancia ±3 s). Calcular `confidence` (0–1).
- 3.3 Umbrales configurables: **alta** (≥ 0.90) → unir automáticamente (`decision='auto'`); **media** (0.60–0.90) → `review_item`; **baja** (< 0.60) → dejar sin resolver.
- 3.4 Crear `artist` y `artist_alias` desde MusicBrainz; resolver alias de canales (`TravisScottVevo` → Travis Scott).
- 3.5 CLI de revisión interactiva: muestra candidatos y pregunta "¿son la misma canción?" / "¿es este el artista correcto?". La respuesta se guarda en `track_match` / `artist_alias` y **se aplica retroactivamente** a todos los scrobbles equivalentes.
- 3.6 Garantía: dos `source_track` distintos (YouTube Music y YouTube) que resuelven a la misma `recording` suman como una sola canción en todas las estadísticas.

**Aceptación:** `Travis Scott - I Know (Official Video)` (YouTube) y `I Know` / `Travis Scott` (YouTube Music) terminan en la misma `recording`; rechazar un match lo excluye para siempre; reejecutar el proceso respeta mis decisiones.

### Fase 4 — Créditos reales y metadatos
**Tareas**
- 4.1 Obtener créditos desde, en este orden de prioridad (configurable): corrección manual → MusicBrainz (artist credit y relaciones de la grabación) → Genius (artistas destacados) → Discogs. Si hay discrepancia, guardar ambas y marcar `review_item(kind='credits')`.
- 4.2 Completar `duration_ms`, `release_year`, `isrc`, `language`.
- 4.3 Géneros: tags de MusicBrainz y Last.fm con peso (`recording_genre`, `artist_genre`).
- 4.4 Países: `origin_country` desde MusicBrainz; `residence_country` **editable a mano** cuando difiere (ejemplo: Baby Gang, origen Marruecos, residencia Italia, idioma italiano).
- 4.5 Idioma **por canción**, con idioma principal opcional por artista.
- 4.6 Cada dato guarda su fuente y confianza. Comando `lastfm-stats enrich`.

**Aceptación:** una canción con colaboración no acreditada en el título (caso de álbumes de Travis Scott/Kanye) recibe los artistas correctos con `credit_source` indicado; los datos manuales no se sobrescriben al reejecutar.

### Fase 5 — Motor de estadísticas
**Tareas**
- 5.1 Funciones/vistas SQL parametrizadas por intervalo: día, semana, mes, año, total y rango personalizado `[desde, hasta)`, con `USER_TIMEZONE`.
- 5.2 Rankings y charts: artistas, canciones, álbumes, géneros, países, idiomas (por conteo y por tiempo estimado).
- 5.3 Estadísticas personalizadas: rachas de días por artista, artistas nuevos por mes, horas y días de la semana más activos, "obsesiones" (temas repetidos en pocos días), diversidad de artistas, top de featurings, evolución de géneros, comparativa entre periodos.
- 5.4 Recap estilo Wrapped por año o por rango.
- 5.5 Pruebas con un conjunto de datos pequeño y resultados verificados a mano.

**Aceptación:** un tema con 2 artistas suma 1 reproducción a cada uno; los rankings por intervalo coinciden con cálculos manuales sobre datos de prueba; las fronteras de día/semana respetan la zona horaria.

### Fase 6 — API y dashboard
**Tareas**
- 6.1 Endpoints FastAPI: estadísticas, cola de revisión, correcciones, "now playing".
- 6.2 Frontend con filtros de fecha y vista en tiempo casi real.
- 6.3 Pantalla de revisión para la cola de coincidencias y créditos.

### Fase 7 — IA local (solo cuando yo lo pida)
- Capa de preguntas en lenguaje natural con un modelo ligero local (por ejemplo Ollama), usando vistas SQL documentadas y **consultas de solo lectura**. No empezar esta fase sin que el usuario lo indique.

---

## 7. Casos de prueba reales (completar con mis datos)

Pegar aquí ejemplos reales de scrobbles sucios para usarlos como fixtures. Formato:

```yaml
- raw_title: "Travis Scott - I Know (Official Video)"
  raw_artist: "TravisScottVevo"
  platform: youtube
  expected_title: "I Know"
  expected_artists: ["Travis Scott"]
```

*(Pendiente: al menos 20–30 ejemplos de YouTube y YouTube Music.)*

---

## 8. Requisitos previos (los aporta el usuario)

- Clave de API y nombre de usuario de **Last.fm**.
- Contacto para el `User-Agent` de MusicBrainz.
- (Opcional) Claves de **Genius** y **Discogs**.
- Cadena de conexión a PostgreSQL.

---

## 9. Progreso

- [x] Fase 0 — Base del proyecto
- [ ] Fase 1 — Ingesta de Last.fm
- [ ] Fase 2 — Normalización textual
- [ ] Fase 3 — Resolución de entidades
- [ ] Fase 4 — Créditos reales y metadatos
- [ ] Fase 5 — Motor de estadísticas
- [ ] Fase 6 — API y dashboard
- [ ] Fase 7 — IA local

---

## 10. Registro de decisiones

*(Copilot: añade aquí una línea por cada decisión relevante con fecha. Ejemplo: `2026-12-05 — Se usa typer para la CLI.`)*

- 2026-12-04 — Un tema con varios artistas cuenta como reproducción completa para cada artista.
- 2026-12-04 — Tiempo escuchado = duración canónica × scrobbles (estimación).
- 2026-12-04 — Idioma guardado por canción; país de origen y de residencia separados en el artista.
- 2026-12-04 — Fase 0: el proyecto se crea en la raíz actual con PostgreSQL y Alembic como base migratoria.
- 2026-12-05 — Fase 0: CI usa PostgreSQL 16 para comprobar upgrade, downgrade y re-upgrade; la prueba de integración verifica tablas, claves únicas e índices del esquema.
- 2026-12-05 — Fase 1: la importación inicial fija `to`; las sincronizaciones siguientes usan `from` con solapamiento de 300 segundos y dejan que las restricciones únicas descarten duplicados. El now playing no se persiste como scrobble. La migración bloquea duplicados preexistentes en `source_track` en lugar de fusionarlos silenciosamente.
- 2026-12-10 — Enmienda 1, tareas 1.0–1.1: el runtime Vercel conecta por `DATABASE_URL` (pooler), `NullPool` y prepared statements deshabilitados; Alembic prioriza `DATABASE_URL_DIRECT`. El esqueleto no contiene credenciales ni ejecuta migraciones al arrancar.
