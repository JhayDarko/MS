"""Prepare source tracks and scrobbles for Last.fm ingestion.

Revision ID: 0002_lastfm_ingest
Revises: 0001_initial
Create Date: 2026-12-05
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0002_lastfm_ingest"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
            SELECT 1
            FROM source_track
            GROUP BY raw_title, raw_artist, raw_album
            HAVING count(*) > 1
            LIMIT 1
            ) THEN
                RAISE EXCEPTION
                    'Cannot add UNIQUE NULLS NOT DISTINCT: duplicate source_track rows exist.';
            END IF;
        END
        $$;
        """
    )

    op.drop_constraint("uq_source_track_raw", "source_track", type_="unique")
    op.execute(
        """
        ALTER TABLE source_track
        ADD CONSTRAINT uq_source_track_raw
        UNIQUE NULLS NOT DISTINCT (raw_title, raw_artist, raw_album)
        """
    )
    op.add_column(
        "scrobble",
        sa.Column(
            "raw_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("scrobble", "raw_payload")
    op.drop_constraint("uq_source_track_raw", "source_track", type_="unique")
    op.create_unique_constraint(
        "uq_source_track_raw",
        "source_track",
        ["raw_title", "raw_artist", "raw_album"],
    )
