# Esquema de datos

```mermaid
erDiagram
  SOURCE_TRACK ||--o{ SCROBBLE : has
  RECORDING ||--o{ SOURCE_TRACK : resolves
  RECORDING ||--o{ RECORDING_ARTIST : credits
  ARTIST ||--o{ RECORDING_ARTIST : appears
  ARTIST ||--o{ ARTIST_ALIAS : has
  RECORDING ||--o{ RECORDING_GENRE : tagged
  GENRE ||--o{ RECORDING_GENRE : tags
  ARTIST ||--o{ ARTIST_GENRE : tagged
  GENRE ||--o{ ARTIST_GENRE : tags
  SOURCE_TRACK ||--o{ TRACK_MATCH : matched
  RECORDING ||--o{ TRACK_MATCH : candidate
  SOURCE_TRACK ||--o{ REVIEW_ITEM : reviewed
  IMPORT_BATCH ||--o{ SCROBBLE : imports
```

La separación crudo/canonico se mantiene con `source_track` y `scrobble` por un lado y `recording`/`artist` por otro.

`source_track` identifica la tupla `(raw_title, raw_artist, raw_album)` con
`UNIQUE NULLS NOT DISTINCT`, de modo que un álbum nulo también participa en la
unicidad. `scrobble.raw_payload` conserva el objeto JSON original recibido de
Last.fm; los datos "now playing" no se insertan como scrobbles.

`source_track.resolution_status` indica el estado de procesamiento y `attempts` /
`last_error` permiten seguimiento de reintentos. `scrobble.ingest_source` identifica
la fuente de entrada; `import_batch_id` enlaza importaciones masivas. `import_batch`
registra sus contadores y `now_playing` mantiene una única reproducción actual con
`id = 1`.

La migración `0003_vercel_runtime` incorpora las tablas y columnas de ejecución
definidas por la enmienda de nube, sobre la base de `0002_lastfm_ingest` (unicidad
con `NULLS NOT DISTINCT` y `raw_payload` JSONB).
