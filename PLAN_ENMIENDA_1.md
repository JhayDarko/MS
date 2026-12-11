# PLAN_ENMIENDA_1.md — Nube (Vercel), tiempo real y datos reales

> **Copilot:** esta enmienda complementa `PLAN.md` y **prevalece sobre él donde haya conflicto** (stack/despliegue, modelo de datos, Fase 1, orden de fases y reglas de normalización). Lee primero `PLAN.md` y luego este archivo. Lo que no se menciona aquí sigue vigente. No marques casillas de `PLAN.md` hasta cumplir los criterios de aceptación de esta enmienda.

---

## 1. Decisiones nuevas

1. **Todo en la nube y siempre activo:** API en **Vercel** (FastAPI, Python) + **PostgreSQL gestionado** (Supabase o Neon). Nada depende de mi PC encendido.
2. **Historial:** se importa desde el export de https://lastfm.ghan.nl/export/ (CSV/JSON). La API de Last.fm queda solo como relleno opcional de huecos.
3. **Tiempo real:** **Pano Scrobbler** (Android) envía cada reproducción a mi propio servicio, que imita el protocolo de ListenBrainz.
4. **App móvil:** consume la API REST del mismo proyecto. La API debe ser estable, versionada (`/api/v1`) y documentada por OpenAPI.
5. **Menos complejidad:** primero un MVP útil y desplegado; los extras (créditos de Genius/Discogs, idioma, país de residencia, géneros ponderados, IA local) pasan a fases posteriores.

---

## 2. Arquitectura

```
Pano Scrobbler (celular)
   └─ POST /1/submit-listens ─────────────┐
                                           ▼
App móvil / Web ── GET /api/v1/... ──►  Vercel (FastAPI)  ◄── scheduler externo cada 5–10 min
                                           │                   (+ cron diario de Vercel como respaldo)
                                           ▼                   POST /api/v1/jobs/process
                                  PostgreSQL gestionado (pooler)
                                           ▲
CLI local / GitHub Actions ────────────────┘  (importación inicial y procesamiento pesado)
```

Reparto de trabajo:

| Dónde | Qué |
|---|---|
| **Vercel** | Ingesta en vivo, API de estadísticas, lotes pequeños de procesamiento |
| **Local o GitHub Actions** | Importación inicial del CSV, resolución masiva con MusicBrainz, migraciones Alembic |
| **Postgres** | Única fuente de verdad |

---

## 3. Restricciones de Vercel que el diseño debe respetar

*(Verificar contra la documentación vigente de Vercel antes de depender de cualquier límite.)*

- **Sin disco persistente, sin procesos en segundo plano, sin estado en memoria entre invocaciones.**
- **Duración máxima por función:** en el plan Hobby son 300 s. Los jobs deben trabajar con un **presupuesto de tiempo** (por defecto 45 s) y terminar limpiamente aunque quede trabajo pendiente.
- **Tamaño del bundle Python:** máx. 500 MB descomprimido. Dependencias ligeras (nada de pandas/numpy si no hacen falta; las estadísticas se calculan en SQL). Excluir `tests/`, `docs/` y fixtures con `excludeFiles` en `vercel.json`.
- **Cron en Hobby:** solo una vez al día. Para frecuencia mayor, usar un **scheduler externo** (GitHub Actions programado, cron-job.org u otro) que llame al endpoint de jobs con un secreto.
- **El plan Hobby es para uso personal no comercial** (es mi caso).
- **Conexiones a la base de datos:** usar la URL del **pooler** (modo transacción), sin pool grande en la función (`NullPool` o equivalente) y sin prepared statements si el pooler no los soporta. **Alembic se ejecuta desde local/CI con la URL directa**, nunca al arrancar la función.
- **Tiempo real sin conexiones largas:** las funciones cierran las conexiones al llegar a su duración máxima, así que no se depende de WebSockets/SSE. Tiempo casi real = **polling corto** (5–10 s) a `/api/v1/now-playing` y `/api/v1/recent?since=`. Supabase Realtime queda como mejora opcional.
- **Seguridad con Supabase:** activar **RLS en todas las tablas sin políticas públicas** (la API se conecta con rol propio); así la API automática de Supabase no expone los datos.
- Secretos solo en variables de entorno de Vercel; `.env` únicamente en local.
- Elegir la región de las funciones **cerca de la base de datos**.

---

## 4. Estructura del repositorio (compatible con Vercel)

```
/
├─ PLAN.md
├─ PLAN_ENMIENDA_1.md
├─ vercel.json
├─ app.py                       # entrypoint FastAPI convencional para Vercel
├─ requirements.txt            # instala el paquete y dependencias API desde pyproject
├─ src/lastfm_stats/api/app.py # instancia FastAPI
├─ src/lastfm_stats/           # núcleo: db, ingest, normalize, resolve, stats, cli
├─ alembic/
├─ tests/
└─ web/                        # (futuro) dashboard, proyecto Vercel aparte
```

`app.py` reexporta la instancia FastAPI de `src/lastfm_stats/api/app.py`.
`pyproject.toml` define `[tool.vercel] entrypoint = "app:app"`, usando una
ubicación convencional que Vercel detecta directamente. La instalación del
proyecto desde `requirements.txt` empaqueta `src/lastfm_stats` para que el módulo
sea importable en el build. La CLI Typer usa el nombre `cli`, no `app`.

`vercel.json` configura la función en `app.py` y excluye pruebas, documentación y
migraciones del bundle:

```json
{
  "functions": {
    "app.py": {
      "excludeFiles": "{tests,docs,alembic}/**"
    }
  },
  "crons": [{ "path": "/api/v1/jobs/process", "schedule": "0 6 * * *" }]
}
```

---

## 5. API

### 5.1 Ingesta compatible con ListenBrainz (para Pano Scrobbler)

- `POST /1/submit-listens` — cabecera `Authorization: Token <INGEST_TOKEN>`. Acepta `listen_type`: `single`, `import`, `playing_now`.
  - Mapeo: `payload[].listened_at` → `played_at`; `track_metadata.artist_name`, `track_name`, `release_name`; `additional_info` se guarda en `raw_payload`.
  - `playing_now` **no** crea scrobble: actualiza la tabla `now_playing`.
- `GET /1/validate-token` — responde `{"code":200,"message":"Token valid.","valid":true,"user_name":"<user>"}` si el token es correcto.
- Servir también las mismas rutas bajo un prefijo configurable (por ejemplo `/listenbrainz/1/...`), porque no sé si Pano pide la URL base o el endpoint completo. **Verificar en la app de Pano** cómo concatena la URL.
- El handler debe ser **rápido (< 1–2 s)**: valida, guarda crudo, aplica normalización **solo con reglas locales (sin red)** y responde. Nada de llamadas a MusicBrainz en la ingesta.
- Idempotente: reenviar el mismo scrobble no duplica.

### 5.2 API para la app (`/api/v1`, auth con cabecera `X-API-Key`)

- `GET /health`
- `GET /now-playing`
- `GET /recent?limit=&before=` y `?since=` para polling incremental
- `GET /stats/top?entity=artist|track|album&from=&to=&limit=`
- `GET /stats/timeline?granularity=day|week|month|year&from=&to=`
- `GET /stats/summary?from=&to=` (recap)
- `GET /review` y `POST /review/{id}/resolve` (cola de revisión)
- `POST /jobs/process` — auth con `Authorization: Bearer <CRON_SECRET>`; procesa un lote con presupuesto de tiempo.
- Paginación por cursor, errores con formato uniforme, CORS configurable, OpenAPI publicado para generar el cliente móvil.

### 5.3 Autenticación (usuario único)

Tres secretos distintos: `INGEST_TOKEN` (Pano), `APP_API_KEY` (app móvil/web) y `CRON_SECRET` (jobs). Guardarlos en variables de entorno; comparar en tiempo constante; no registrarlos en logs; límite de tamaño de cuerpo y límite básico de peticiones en la ingesta.

---

## 6. Cambios al modelo de datos (nueva migración)

- `source_track`: `UNIQUE NULLS NOT DISTINCT (raw_title, raw_artist, raw_album)` y columnas `resolution_status` (`pending` | `rules_done` | `resolved` | `needs_review` | `error`), `attempts INT`, `last_error TEXT`.
- `scrobble`: añadir `raw_payload JSONB`, `ingest_source` (`lastfm_export` | `pano_live` | `lastfm_api`), `import_batch_id`.
- Nueva `import_batch` (`id`, `filename`, `rows_total`, `rows_new`, `rows_duplicate`, `imported_at`).
- Nueva `now_playing` (`id` fijo, `raw_artist`, `raw_title`, `raw_album`, `started_at`, `updated_at`).
- **El procesamiento se hace por `source_track` (canciones únicas), no por scrobble:** miles de reproducciones se resuelven con una sola consulta.
- Opcional más adelante (rendimiento): tabla derivada `play_artist(scrobble_id, artist_id, played_at)` rellenada cuando una canción se resuelve, para que los rankings por artista sean una consulta simple.
- Índices: los de `PLAN.md` más `source_track(resolution_status)`.

---

## 7. Fase 1 revisada (reemplaza la de `PLAN.md`)

**1.0 Migración** de la sección 6.

**1.1 Esqueleto desplegado en Vercel (primero, para validar la nube desde el inicio).**
`src/lastfm_stats/api/app.py` define `/api/v1/health`; el entrypoint Vercel
convencional `app.py` la reexporta y se configura como `app:app`. El paquete
`src/` debe instalarse en el build. Incluye conexión al pooler, variables de
entorno configuradas y un despliegue de preview funcionando.

**1.2 Importador del export (CLI local).** Comando `lastfm-stats import-export <archivo.csv|json>`.
- Columnas reales del CSV: `uts, utc_time, artist, artist_mbid, album, album_mbid, track, track_mbid`.
- Usar **`uts` (epoch en segundos, UTC)** como `played_at`; **ignorar `utc_time`** (precisión de minuto, meses en inglés).
- Texto entre comillas, Unicode completo (acentos, emoji, kana): leer en UTF-8 (tolerar BOM) y conservar el texto exacto en `raw_*`.
- Cadenas vacías → `NULL`. Los `*_mbid` se guardan como pista, no como verdad.
- Inserción por lotes con `INSERT ... ON CONFLICT DO NOTHING` (o tabla temporal + `COPY`) para que decenas de miles de filas entren rápido y de forma idempotente. Registrar el resultado en `import_batch` e imprimir un resumen (total, nuevas, duplicadas).
- También soportar el export en JSON (inspeccionar un archivo real antes de asumir su estructura).

**1.3 Ingesta en vivo.** Endpoints de la sección 5.1, con `now_playing` y pruebas con payloads de ejemplo.

**1.4 Deduplicación entre fuentes.** Antes de insertar un scrobble en vivo, buscar uno existente con `played_at` dentro de ±3 s y artista/título normalizados equivalentes; si existe, no duplicar. **No** deduplicar por canción: las repeticiones reales (la misma canción dos veces seguidas) deben conservarse.

**1.5 Endpoint de jobs.** `POST /api/v1/jobs/process`:
- Toma un lote de `source_track` pendientes con `FOR UPDATE SKIP LOCKED`.
- Usa `pg_try_advisory_lock` para que solo un worker llame a MusicBrainz a la vez (respeta 1 petición/s aunque haya varias instancias).
- Respeta `TIME_BUDGET_SECONDS`; devuelve conteos (procesados, pendientes, errores).

**1.6 (opcional, después)** Cliente de la API de Last.fm solo para rellenar huecos entre el último export y el inicio de la ingesta en vivo.

**Criterios de aceptación de la Fase 1**
- Importar el mismo archivo dos veces deja el mismo número de filas; el total coincide con las filas del CSV.
- Un `curl` a `/1/submit-listens` desplegado en Vercel aparece en `/api/v1/recent` en pocos segundos.
- Pano Scrobbler configurado contra el despliegue envía una reproducción real y aparece en la base.
- Un scrobble en vivo que ya existe en el export no se duplica.
- Preview/producción en Vercel sin errores y sin ejecutar migraciones en el arranque.

---

## 8. Orden de fases y recorte de alcance

1. **MVP desplegado:** Fase 0 ✔ → Fase 1 (revisada) → normalización por reglas (Fase 2) → estadísticas básicas en SQL + API para la app (Fase 5 reducida: top artistas/canciones/álbumes, timeline, resumen por intervalo).
2. **Resolución con MusicBrainz (Fase 3)** como proceso incremental en segundo plano; no bloquea ni la ingesta ni las estadísticas. A 1 petición/s, ~5.000 canciones únicas con 2 consultas cada una toman unas 3 horas: ejecutarlo en local/GitHub Actions contra la misma base la primera vez.
3. **Después:** créditos reales (Genius/Discogs), idioma, países, géneros ponderados, estadísticas avanzadas, dashboard web, IA local.

Las reglas de conteo y de tiempo de `PLAN.md` no cambian (un tema con varios artistas cuenta completo para cada uno; tiempo = duración × scrobbles).

---

## 9. Hallazgos del export real → reglas obligatorias de normalización

Observaciones de un fragmento real (~120 filas) y la regla que implican:

| Observación | Regla |
|---|---|
| Los artistas múltiples vienen unidos con `, ` y con **` y `** (español, también `Y` mayúscula: `Duki Y Neo Pistea`). Ejemplos: `Duki y Khea`, `KHEA, Recycled J y Fuego`. | Separadores por defecto: `, `, ` y `, ` Y `, ` & `, ` x `, ` and `, ` e `. Configurables en `correction_rule`. |
| Hay dúos reales con `y` en el nombre: `Natos y Waor` dentro de `Natos y Waor, Recycled J y Hijos de la Ruina`. | **Segmentación por mayor coincidencia con artistas conocidos:** antes de partir, comprobar si un tramo contiguo coincide con un artista existente (tabla `artist`/`artist_alias`/excepciones, o MusicBrainz). Si hay partes desconocidas y ambigüedad, enviar a `review_item(kind='artist_split')`. |
| Los featurings vienen en el título con **`(con X)`** / `(Con X y Y)`: `Homenaje (con Baby Pantera)`, `TOPIA TWINS (con Rob49 y 21 Savage)`. | Marcadores de feat: `feat.`, `ft.`, `featuring`, `with`, **`con`**. Los artistas citados pasan a rol `featuring` y el título queda limpio. |
| **`(con prod. X)`** y **`Prod by X`** en el artista (`Mda y Prod by Ice G`, `POBRE DIABLA (con prod. antoac)`): son productores, no artistas. | Detectar `prod.`/`prod by`/`prod. by`; quitarlos de artistas y títulos; guardarlos opcionalmente como crédito de productor. |
| El álbum suele ser **igual al título** (sencillos) o estar vacío. A veces trae basura de YouTube: `SLEEP (Official Audio)` en título y álbum. | Aplicar la limpieza también al álbum. Si `album == track` (tras limpiar), tratarlo como sencillo, no como álbum real. Álbum vacío → `NULL`. |
| Casos con metadatos incorrectos: `Freeze Corleone` / `Desiigner - A COLORS SHOW`. | Si el título tiene forma `Artista - Título` y el artista no coincide con el campo artista, marcar `needs_review` en lugar de adivinar. |
| Variantes de mayúsculas del mismo artista: `mvrk y Sneaky wh` / `MVRK`, `Freeze corleone`, `SIMBA LA RUE`, `Goa`/`GOA`. | `alias_norm` insensible a mayúsculas, acentos y espacios; el nombre canónico sale de `artist.name` (MusicBrainz o corrección manual). |
| Mismo artista a veces con `artist_mbid` y a veces sin él (`Osirus Jack`). | Propagar el mbid por nombre normalizado: si cualquier fila lo trae, aplicarlo a las demás. La **ausencia** de mbid no implica artista combinado; la presencia sí sugiere un único artista conocido. |
| Nombres estilizados: `/\/\olly \/\/orld`, `QUE /\/\AL`, `EUROSLiME ⚕️`, `センチメートル - Centimeter`, `M&M's`, `Slime & B`. | **No** usar `/` como separador de artistas por defecto ni aplicar limpiezas a símbolos; separar por `&` solo en el campo artista, nunca en títulos. Conservar Unicode (normalización NFC) sin eliminar caracteres. |
| Repeticiones legítimas: `Ballin'` de Duki dos veces con 3 minutos de diferencia. | La unicidad es `(played_at, source_track_id)`; nunca deduplicar por canción. |
| `uts` es exacto; `utc_time` pierde segundos. | Usar siempre `uts`. |

### Fixtures obligatorios (añadir a `tests/fixtures/normalization.yaml`)

| artista crudo | título crudo | título limpio | artistas (principal) | featuring / notas |
|---|---|---|---|---|
| `Duki y Khea` | `Super Gotenks` | `Super Gotenks` | Duki, KHEA | |
| `KHEA, Recycled J y Fuego` | `PIDEMELO` | `PIDEMELO` | KHEA, Recycled J, Fuego | |
| `Natos y Waor, Recycled J y Hijos de la Ruina` | `Nosotros` | `Nosotros` | Natos y Waor, Recycled J, Hijos de la Ruina | `Natos y Waor` es un dúo real |
| `Gloosito` | `Homenaje (con Baby Pantera)` | `Homenaje` | Gloosito | Baby Pantera |
| `Escomar` | `Fratello mio (con Baby Gang y Simba La Rue)` | `Fratello mio` | Escomar | Baby Gang, Simba La Rue |
| `Rondodasosa y Nko` | `MOVIE (con Central Cee)` | `MOVIE` | Rondodasosa, Nko | Central Cee |
| `Goa, Yung Beef y Sar1m` | `POBRE DIABLA (con prod. antoac)` | `POBRE DIABLA` | Goa, Yung Beef, Sar1m | productor: antoac (no artista) |
| `Mda y Prod by Ice G` | `Mozart` | `Mozart` | Mda | productor: Ice G (no artista) |
| `The Kid LAROI` (álbum `SLEEP (Official Audio)`) | `SLEEP (Official Audio)` | `SLEEP` | The Kid LAROI | álbum = sencillo (sin álbum real) |
| `Mda y Yung Naik` | `QUE /\/\AL` | `QUE /\/\AL` (intacto) | Mda, Yung Naik | no separar por `/` |
| `Duki Y Neo Pistea` | `Diabla Soy Tu Fanático` | igual | Duki, Neo Pistea | `Y` mayúscula |
| `Freeze Corleone` | `Desiigner - A COLORS SHOW` | — | — | `needs_review` (artista incoherente con el título) |
| `Future` | `Life Is Good (con Drake)` | `Life Is Good` | Future | Drake |
| `Osirus Jack` (sin mbid) | `Connectés (con Slim C)` | `Connectés` | Osirus Jack | mismo artista que las filas con mbid |

Mantener el archivo de fixtures y **crecer** con mis casos nuevos; cada bug de normalización se convierte primero en un caso de prueba.

---

## 10. Configuración de Pano Scrobbler (cuando la ingesta esté desplegada)

1. En Pano, añadir una cuenta/servicio **ListenBrainz con servidor personalizado**.
2. URL: la del despliegue en Vercel (probar primero la URL base; si falla, el endpoint completo `.../1/submit-listens`).
3. Token: el `INGEST_TOKEN`. Nombre de usuario: el que valide `/1/validate-token`.
4. **Mantener Last.fm como segundo destino** durante la transición, como respaldo. Registrar la fecha de corte (primer scrobble recibido por el servicio) y reimportar exports más recientes cuando haga falta: la deduplicación evita duplicados.

---

## 11. Variables de entorno

`DATABASE_URL` (pooler, para Vercel) · `DATABASE_URL_DIRECT` (migraciones/CLI) · `INGEST_TOKEN` · `APP_API_KEY` · `CRON_SECRET` · `USER_TIMEZONE` · `MUSICBRAINZ_USER_AGENT` · `TIME_BUDGET_SECONDS` (por defecto 45) · `LASTFM_API_KEY` y `LASTFM_USER` (solo si se usa el relleno opcional) · `GENIUS_TOKEN`/`DISCOGS_TOKEN` (fases posteriores).

---

## 12. Progreso de la enmienda

- [ ] 1.0 Migración (sección 6)
- [ ] 1.1 Esqueleto desplegado en Vercel
- [ ] 1.2 Importador del export CSV/JSON
- [ ] 1.3 Ingesta compatible con ListenBrainz + `now_playing`
- [ ] 1.4 Deduplicación entre fuentes
- [ ] 1.5 Endpoint de jobs con presupuesto de tiempo
- [ ] Pano Scrobbler enviando al despliegue
- [ ] Fixtures de la sección 9 pasando
- [ ] MVP de estadísticas disponible en `/api/v1`
