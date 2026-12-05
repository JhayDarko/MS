"""Initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "recording",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("version_label", sa.Text()),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("language", sa.Text()),
        sa.Column("mbid", postgresql.UUID(as_uuid=True), unique=True),
        sa.Column("isrc", sa.Text()),
        sa.Column("release_year", sa.Integer()),
    )
    op.create_table(
        "artist",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sort_name", sa.Text()),
        sa.Column("mbid", postgresql.UUID(as_uuid=True), unique=True),
        sa.Column("origin_country", sa.CHAR(2)),
        sa.Column("residence_country", sa.CHAR(2)),
        sa.Column("primary_language", sa.Text()),
        sa.Column("is_group", sa.Boolean()),
    )
    op.create_table(
        "source_track",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("raw_title", sa.Text(), nullable=False),
        sa.Column("raw_artist", sa.Text(), nullable=False),
        sa.Column("raw_album", sa.Text()),
        sa.Column("lastfm_mbid", sa.Text()),
        sa.Column("platform", sa.Text()),
        sa.Column("recording_id", sa.BigInteger()),
        sa.UniqueConstraint("raw_title", "raw_artist", "raw_album", name="uq_source_track_raw"),
    )
    op.create_table(
        "scrobble",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("played_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_track_id", sa.BigInteger(), nullable=False),
        sa.Column("ms_played", sa.Integer()),
        sa.ForeignKeyConstraint(["source_track_id"], ["source_track.id"]),
        sa.UniqueConstraint("played_at", "source_track_id", name="uq_scrobble_played_track"),
    )
    op.create_foreign_key(
        "fk_source_track_recording", "source_track", "recording", ["recording_id"], ["id"]
    )
    op.create_table(
        "artist_alias",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("alias", sa.Text(), nullable=False),
        sa.Column("alias_norm", sa.Text(), nullable=False, unique=True),
        sa.Column("artist_id", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["artist_id"], ["artist.id"]),
    )
    op.create_table(
        "recording_artist",
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("artist_id", sa.BigInteger(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("credit_source", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Numeric(3, 2)),
        sa.Column("manual_override", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["recording_id"], ["recording.id"]),
        sa.ForeignKeyConstraint(["artist_id"], ["artist.id"]),
        sa.PrimaryKeyConstraint("recording_id", "artist_id", "role"),
    )
    op.create_table(
        "genre",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
    )
    op.create_table(
        "recording_genre",
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("genre_id", sa.BigInteger(), nullable=False),
        sa.Column("weight", sa.Numeric(4, 3)),
        sa.Column("source", sa.Text()),
        sa.ForeignKeyConstraint(["recording_id"], ["recording.id"]),
        sa.ForeignKeyConstraint(["genre_id"], ["genre.id"]),
        sa.PrimaryKeyConstraint("recording_id", "genre_id"),
    )
    op.create_table(
        "artist_genre",
        sa.Column("artist_id", sa.BigInteger(), nullable=False),
        sa.Column("genre_id", sa.BigInteger(), nullable=False),
        sa.Column("weight", sa.Numeric(4, 3)),
        sa.Column("source", sa.Text()),
        sa.ForeignKeyConstraint(["artist_id"], ["artist.id"]),
        sa.ForeignKeyConstraint(["genre_id"], ["genre.id"]),
        sa.PrimaryKeyConstraint("artist_id", "genre_id"),
    )
    op.create_table(
        "track_match",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("source_track_id", sa.BigInteger(), nullable=False),
        sa.Column("recording_id", sa.BigInteger(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Numeric(3, 2)),
        sa.Column("decided_by", sa.Text(), nullable=False),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["source_track_id"], ["source_track.id"]),
        sa.ForeignKeyConstraint(["recording_id"], ["recording.id"]),
        sa.UniqueConstraint("source_track_id", "recording_id", name="uq_track_match"),
    )
    op.create_table(
        "review_item",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("source_track_id", sa.BigInteger()),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["source_track_id"], ["source_track.id"]),
    )
    op.create_table(
        "correction_rule",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("pattern", sa.Text(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "artist_separator_exception",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False, unique=True),
    )
    op.create_table(
        "api_cache",
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("cache_key", sa.Text(), nullable=False),
        sa.Column("response", postgresql.JSONB(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("source", "cache_key"),
    )
    op.create_table(
        "sync_state",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_scrobble_played_at", "scrobble", ["played_at"])
    op.create_index("ix_scrobble_source_track_id", "scrobble", ["source_track_id"])
    op.create_index("ix_source_track_recording_id", "source_track", ["recording_id"])
    op.create_index("ix_recording_artist_artist_id", "recording_artist", ["artist_id"])
    op.create_index("ix_artist_alias_alias_norm", "artist_alias", ["alias_norm"])


def downgrade() -> None:
    for index in (
        "ix_artist_alias_alias_norm",
        "ix_recording_artist_artist_id",
        "ix_source_track_recording_id",
        "ix_scrobble_source_track_id",
        "ix_scrobble_played_at",
    ):
        op.drop_index(index)
    for table in (
        "sync_state",
        "api_cache",
        "artist_separator_exception",
        "correction_rule",
        "review_item",
        "track_match",
        "artist_genre",
        "recording_genre",
        "genre",
        "recording_artist",
        "artist_alias",
        "scrobble",
        "source_track",
        "artist",
        "recording",
    ):
        op.drop_table(table)
