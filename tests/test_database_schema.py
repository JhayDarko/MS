import os

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.dialects.postgresql import JSONB

from lastfm_stats.api.app import health

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "source_track",
    "scrobble",
    "recording",
    "artist",
    "artist_alias",
    "recording_artist",
    "genre",
    "recording_genre",
    "artist_genre",
    "track_match",
    "review_item",
    "correction_rule",
    "artist_separator_exception",
    "api_cache",
    "sync_state",
    "import_batch",
    "now_playing",
}

EXPECTED_UNIQUE_COLUMN_SETS = {
    "source_track": {("raw_title", "raw_artist", "raw_album")},
    "scrobble": {("played_at", "source_track_id")},
    "recording": {("mbid",)},
    "artist": {("mbid",)},
    "artist_alias": {("alias_norm",)},
    "recording_artist": {("recording_id", "artist_id", "role")},
    "genre": {("name",)},
    "recording_genre": {("recording_id", "genre_id")},
    "artist_genre": {("artist_id", "genre_id")},
    "track_match": {("source_track_id", "recording_id")},
    "artist_separator_exception": {("name",)},
    "api_cache": {("source", "cache_key")},
    "sync_state": {("key",)},
}

EXPECTED_INDEXES = {
    ("scrobble", "ix_scrobble_played_at", ("played_at",)),
    ("scrobble", "ix_scrobble_source_track_id", ("source_track_id",)),
    ("source_track", "ix_source_track_recording_id", ("recording_id",)),
    ("recording_artist", "ix_recording_artist_artist_id", ("artist_id",)),
    ("artist_alias", "ix_artist_alias_alias_norm", ("alias_norm",)),
    ("source_track", "ix_source_track_resolution_status", ("resolution_status",)),
}


def test_postgresql_schema_matches_plan() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL schema integration checks")

    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        assert EXPECTED_TABLES <= set(inspector.get_table_names())
        raw_payload = next(
            column
            for column in inspector.get_columns("scrobble")
            if column["name"] == "raw_payload"
        )
        assert isinstance(raw_payload["type"], JSONB)
        assert raw_payload["nullable"] is False
        scrobble_columns = {column["name"]: column for column in inspector.get_columns("scrobble")}
        assert scrobble_columns["ingest_source"]["nullable"] is False
        assert "import_batch_id" in scrobble_columns
        source_track_columns = {
            column["name"]: column for column in inspector.get_columns("source_track")
        }
        assert {"resolution_status", "attempts", "last_error"} <= set(source_track_columns)

        for table_name, expected_column_sets in EXPECTED_UNIQUE_COLUMN_SETS.items():
            constraints = inspector.get_unique_constraints(table_name)
            actual_column_sets = {tuple(item["column_names"]) for item in constraints}
            primary_key = inspector.get_pk_constraint(table_name)
            primary_key_columns = tuple(primary_key.get("constrained_columns") or ())
            if primary_key_columns:
                actual_column_sets.add(primary_key_columns)
            assert expected_column_sets <= actual_column_sets, table_name

        with engine.connect() as connection:
            nulls_not_distinct = connection.execute(
                text(
                    """
                    SELECT index.indnullsnotdistinct
                    FROM pg_constraint AS constraint_info
                    JOIN pg_index AS index
                      ON index.indexrelid = constraint_info.conindid
                    WHERE constraint_info.conname = 'uq_source_track_raw'
                    """
                )
            ).scalar_one()
        assert nulls_not_distinct is True
        assert any(
            constraint["name"] == "ck_scrobble_ingest_source"
            for constraint in inspector.get_check_constraints("scrobble")
        )
        assert any(
            constraint["name"] == "ck_now_playing_singleton_id"
            for constraint in inspector.get_check_constraints("now_playing")
        )

        actual_indexes = {
            (table_name, index["name"], tuple(index["column_names"]))
            for table_name in EXPECTED_TABLES
            for index in inspector.get_indexes(table_name)
        }
        assert EXPECTED_INDEXES <= actual_indexes
        assert health() == {"status": "ok", "database": "ok"}
    finally:
        engine.dispose()
