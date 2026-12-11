"""Add source tracking metadata and current playback state.

Revision ID: 0003_vercel_runtime
Revises: 0002_lastfm_ingest
Create Date: 2026-12-10
"""

import sqlalchemy as sa

from alembic import op

revision = "0003_vercel_runtime"
down_revision = "0002_lastfm_ingest"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_batch",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("rows_total", sa.BigInteger(), nullable=False),
        sa.Column("rows_new", sa.BigInteger(), nullable=False),
        sa.Column("rows_duplicate", sa.BigInteger(), nullable=False),
        sa.Column(
            "imported_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("rows_total >= 0", name="ck_import_batch_rows_total_nonnegative"),
        sa.CheckConstraint("rows_new >= 0", name="ck_import_batch_rows_new_nonnegative"),
        sa.CheckConstraint(
            "rows_duplicate >= 0",
            name="ck_import_batch_rows_duplicate_nonnegative",
        ),
    )
    op.create_table(
        "now_playing",
        sa.Column("id", sa.SmallInteger(), primary_key=True, server_default="1"),
        sa.Column("raw_artist", sa.Text(), nullable=False),
        sa.Column("raw_title", sa.Text(), nullable=False),
        sa.Column("raw_album", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("id = 1", name="ck_now_playing_singleton_id"),
    )
    op.add_column(
        "source_track",
        sa.Column(
            "resolution_status",
            sa.Text(),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column(
        "source_track",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("source_track", sa.Column("last_error", sa.Text()))
    op.create_check_constraint(
        "ck_source_track_resolution_status",
        "source_track",
        "resolution_status IN ('pending', 'rules_done', 'resolved', 'needs_review', 'error')",
    )
    op.create_check_constraint(
        "ck_source_track_attempts_nonnegative",
        "source_track",
        "attempts >= 0",
    )
    op.create_index(
        "ix_source_track_resolution_status",
        "source_track",
        ["resolution_status"],
    )
    op.add_column(
        "scrobble",
        sa.Column(
            "ingest_source",
            sa.Text(),
            nullable=False,
            server_default="lastfm_api",
        ),
    )
    op.add_column("scrobble", sa.Column("import_batch_id", sa.BigInteger()))
    op.create_check_constraint(
        "ck_scrobble_ingest_source",
        "scrobble",
        "ingest_source IN ('lastfm_export', 'pano_live', 'lastfm_api')",
    )
    op.create_foreign_key(
        "fk_scrobble_import_batch",
        "scrobble",
        "import_batch",
        ["import_batch_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_scrobble_import_batch", "scrobble", type_="foreignkey")
    op.drop_constraint("ck_scrobble_ingest_source", "scrobble", type_="check")
    op.drop_column("scrobble", "import_batch_id")
    op.drop_column("scrobble", "ingest_source")
    op.drop_index("ix_source_track_resolution_status", table_name="source_track")
    op.drop_constraint("ck_source_track_attempts_nonnegative", "source_track", type_="check")
    op.drop_constraint("ck_source_track_resolution_status", "source_track", type_="check")
    op.drop_column("source_track", "last_error")
    op.drop_column("source_track", "attempts")
    op.drop_column("source_track", "resolution_status")
    op.drop_table("now_playing")
    op.drop_table("import_batch")
