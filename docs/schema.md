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
```

La separación crudo/canonico se mantiene con `source_track` y `scrobble` por un lado y `recording`/`artist` por otro.
