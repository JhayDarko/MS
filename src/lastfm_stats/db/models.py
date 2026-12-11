from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Recording(Base):
    __tablename__ = "recording"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    version_label: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    language: Mapped[str | None] = mapped_column(Text)
    mbid: Mapped[UUID | None] = mapped_column(unique=True)
    isrc: Mapped[str | None] = mapped_column(Text)
    release_year: Mapped[int | None] = mapped_column(Integer)


class Artist(Base):
    __tablename__ = "artist"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    sort_name: Mapped[str | None] = mapped_column(Text)
    mbid: Mapped[UUID | None] = mapped_column(unique=True)
    origin_country: Mapped[str | None] = mapped_column(CHAR(2))
    residence_country: Mapped[str | None] = mapped_column(CHAR(2))
    primary_language: Mapped[str | None] = mapped_column(Text)
    is_group: Mapped[bool | None] = mapped_column(Boolean)


class SourceTrack(Base):
    __tablename__ = "source_track"
    __table_args__ = (
        UniqueConstraint(
            "raw_title",
            "raw_artist",
            "raw_album",
            name="uq_source_track_raw",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint(
            "resolution_status IN ('pending', 'rules_done', 'resolved', 'needs_review', 'error')",
            name="ck_source_track_resolution_status",
        ),
        CheckConstraint("attempts >= 0", name="ck_source_track_attempts_nonnegative"),
        Index("ix_source_track_resolution_status", "resolution_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    raw_title: Mapped[str] = mapped_column(Text, nullable=False)
    raw_artist: Mapped[str] = mapped_column(Text, nullable=False)
    raw_album: Mapped[str | None] = mapped_column(Text)
    lastfm_mbid: Mapped[str | None] = mapped_column(Text)
    platform: Mapped[str | None] = mapped_column(Text)
    recording_id: Mapped[int | None] = mapped_column(ForeignKey("recording.id"))
    resolution_status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)


class Scrobble(Base):
    __tablename__ = "scrobble"
    __table_args__ = (
        UniqueConstraint(
            "played_at",
            "source_track_id",
            name="uq_scrobble_played_track",
        ),
        CheckConstraint(
            "ingest_source IN ('lastfm_export', 'pano_live', 'lastfm_api')",
            name="ck_scrobble_ingest_source",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_track_id: Mapped[int] = mapped_column(ForeignKey("source_track.id"), nullable=False)
    ms_played: Mapped[int | None] = mapped_column(Integer)
    raw_payload: Mapped[dict[str, object]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    ingest_source: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="lastfm_api",
        server_default="lastfm_api",
    )
    import_batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batch.id"))


class SyncState(Base):
    __tablename__ = "sync_state"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ImportBatch(Base):
    __tablename__ = "import_batch"
    __table_args__ = (
        CheckConstraint("rows_total >= 0", name="ck_import_batch_rows_total_nonnegative"),
        CheckConstraint("rows_new >= 0", name="ck_import_batch_rows_new_nonnegative"),
        CheckConstraint(
            "rows_duplicate >= 0",
            name="ck_import_batch_rows_duplicate_nonnegative",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    filename: Mapped[str] = mapped_column(Text, nullable=False)
    rows_total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    rows_new: Mapped[int] = mapped_column(BigInteger, nullable=False)
    rows_duplicate: Mapped[int] = mapped_column(BigInteger, nullable=False)
    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class NowPlaying(Base):
    __tablename__ = "now_playing"
    __table_args__ = (CheckConstraint("id = 1", name="ck_now_playing_singleton_id"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1, server_default="1")
    raw_artist: Mapped[str] = mapped_column(Text, nullable=False)
    raw_title: Mapped[str] = mapped_column(Text, nullable=False)
    raw_album: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
