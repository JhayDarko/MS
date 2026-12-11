from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from lastfm_stats.clients.lastfm import RecentTrack, RecentTracksPage
from lastfm_stats.db.repositories.lastfm import (
    IngestCounts,
    SyncCheckpoint,
)


class LastFmSyncRepository(Protocol):
    def get_sync_checkpoint(self) -> SyncCheckpoint: ...

    def ingest_scrobbles(self, tracks: tuple[RecentTrack, ...]) -> IngestCounts: ...

    def save_sync_checkpoint(self, timestamp: int) -> None: ...


class RecentTracksClient(Protocol):
    def iter_recent_tracks(
        self,
        username: str,
        *,
        limit: int,
        from_timestamp: int | None,
        to_timestamp: int,
    ) -> Iterator[RecentTracksPage]: ...


@dataclass(frozen=True)
class SyncResult:
    initial_import: bool
    from_timestamp: int | None
    to_timestamp: int
    pages_fetched: int
    source_tracks_inserted: int
    scrobbles_inserted: int
    scrobbles_duplicated: int
    now_playing: RecentTrack | None
    skipped_tracks: tuple[str, ...]


class LastFmSyncService:
    def __init__(
        self,
        client: RecentTracksClient,
        repository: LastFmSyncRepository,
        *,
        username: str,
        page_size: int = 200,
        overlap_seconds: int = 300,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if page_size < 1 or overlap_seconds < 0:
            raise ValueError("page_size must be positive and overlap_seconds non-negative")
        self.client = client
        self.repository = repository
        self.username = username
        self.page_size = page_size
        self.overlap_seconds = overlap_seconds
        self.clock = clock

    def sync(self) -> SyncResult:
        checkpoint = self.repository.get_sync_checkpoint()
        initial_import = not checkpoint.initialized
        to_timestamp = int(self.clock().timestamp())
        from_timestamp = None
        if not initial_import and checkpoint.timestamp is not None:
            from_timestamp = max(0, checkpoint.timestamp - self.overlap_seconds)

        pages_fetched = 0
        tracks_inserted = 0
        scrobbles_inserted = 0
        scrobbles_duplicated = 0
        skipped: list[str] = []
        now_playing: RecentTrack | None = None

        for page in self.client.iter_recent_tracks(
            self.username,
            limit=self.page_size,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp,
        ):
            pages_fetched += 1
            skipped.extend(page.skipped_tracks)
            if page.now_playing is not None:
                now_playing = page.now_playing
            counts = self.repository.ingest_scrobbles(page.scrobbles)
            tracks_inserted += counts.source_tracks_inserted
            scrobbles_inserted += counts.scrobbles_inserted
            scrobbles_duplicated += counts.scrobbles_duplicated

        self.repository.save_sync_checkpoint(to_timestamp)
        return SyncResult(
            initial_import=initial_import,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp,
            pages_fetched=pages_fetched,
            source_tracks_inserted=tracks_inserted,
            scrobbles_inserted=scrobbles_inserted,
            scrobbles_duplicated=scrobbles_duplicated,
            now_playing=now_playing,
            skipped_tracks=tuple(skipped),
        )
