import os

import pytest
from sqlalchemy import create_engine, inspect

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
}


def test_postgresql_schema_matches_plan() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL schema integration checks")

    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        assert EXPECTED_TABLES <= set(inspector.get_table_names())

        for table_name, expected_column_sets in EXPECTED_UNIQUE_COLUMN_SETS.items():
            constraints = inspector.get_unique_constraints(table_name)
            actual_column_sets = {tuple(item["column_names"]) for item in constraints}
            primary_key = inspector.get_pk_constraint(table_name)
            primary_key_columns = tuple(primary_key.get("constrained_columns") or ())
            if primary_key_columns:
                actual_column_sets.add(primary_key_columns)
            assert expected_column_sets <= actual_column_sets, table_name

        actual_indexes = {
            (table_name, index["name"], tuple(index["column_names"]))
            for table_name in EXPECTED_TABLES
            for index in inspector.get_indexes(table_name)
        }
        assert EXPECTED_INDEXES <= actual_indexes
    finally:
        engine.dispose()
