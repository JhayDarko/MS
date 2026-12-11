from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from lastfm_stats.clients.lastfm import RecentTrack
from lastfm_stats.db.models import Scrobble, SourceTrack, SyncState
from lastfm_stats.db.session import create_db_engine

INITIAL_IMPORT_KEY = "lastfm_initial_import_complete"
SYNC_CHECKPOINT_KEY = "lastfm_last_ts"


@dataclass(frozen=True)
class SyncCheckpoint:
    initialized: bool
    timestamp: int | None


@dataclass(frozen=True)
class IngestCounts:
    source_tracks_inserted: int
    scrobbles_inserted: int
    scrobbles_duplicated: int


class LastFmRepository:
    def __init__(self, engine: Engine | None = None) -> None:
        self.engine = engine or create_db_engine()

    def get_sync_checkpoint(self) -> SyncCheckpoint:
        with Session(self.engine) as session:
            values = dict(
                session.execute(
                    select(SyncState.key, SyncState.value).where(
                        SyncState.key.in_((INITIAL_IMPORT_KEY, SYNC_CHECKPOINT_KEY))
                    )
                ).all()
            )
        raw_timestamp = values.get(SYNC_CHECKPOINT_KEY)
        return SyncCheckpoint(
            initialized=values.get(INITIAL_IMPORT_KEY) == "true",
            timestamp=int(raw_timestamp) if raw_timestamp is not None else None,
        )

    def ingest_scrobbles(self, tracks: Sequence[RecentTrack]) -> IngestCounts:
        source_tracks_inserted = 0
        scrobbles_inserted = 0
        scrobbles_duplicated = 0

        with Session(self.engine) as session, session.begin():
            for track in tracks:
                if track.played_at is None or track.is_now_playing:
                    raise ValueError("Only completed scrobbles can be persisted")

                source_track_id = self._get_or_create_source_track(session, track)
                statement = (
                    insert(Scrobble)
                    .values(
                        played_at=track.played_at,
                        source_track_id=source_track_id,
                        raw_payload=track.raw_payload,
                    )
                    .on_conflict_do_nothing(constraint="uq_scrobble_played_track")
                    .returning(Scrobble.id)
                )
                scrobble_id = session.execute(statement).scalar_one_or_none()
                if scrobble_id is None:
                    scrobbles_duplicated += 1
                else:
                    scrobbles_inserted += 1

            source_tracks_inserted = session.info.get("source_tracks_inserted", 0)

        return IngestCounts(
            source_tracks_inserted=source_tracks_inserted,
            scrobbles_inserted=scrobbles_inserted,
            scrobbles_duplicated=scrobbles_duplicated,
        )

    def save_sync_checkpoint(self, timestamp: int) -> None:
        with Session(self.engine) as session, session.begin():
            for key, value in (
                (INITIAL_IMPORT_KEY, "true"),
                (SYNC_CHECKPOINT_KEY, str(timestamp)),
            ):
                statement = insert(SyncState).values(key=key, value=value)
                session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[SyncState.key],
                        set_={"value": statement.excluded.value, "updated_at": func.now()},
                    )
                )

    @staticmethod
    def _get_or_create_source_track(session: Session, track: RecentTrack) -> int:
        statement = (
            insert(SourceTrack)
            .values(
                raw_title=track.title,
                raw_artist=track.artist,
                raw_album=track.album,
                lastfm_mbid=track.mbid,
                platform=track.platform,
            )
            .on_conflict_do_nothing(constraint="uq_source_track_raw")
            .returning(SourceTrack.id)
        )
        source_track_id = session.execute(statement).scalar_one_or_none()
        if source_track_id is not None:
            session.info["source_tracks_inserted"] = (
                session.info.get("source_tracks_inserted", 0) + 1
            )
            return source_track_id

        source_track_id = session.execute(
            select(SourceTrack.id).where(
                SourceTrack.raw_title == track.title,
                SourceTrack.raw_artist == track.artist,
                SourceTrack.raw_album.is_not_distinct_from(track.album),
            )
        ).scalar_one()
        return source_track_id
