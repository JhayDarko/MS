from datetime import UTC, datetime

from lastfm_stats.clients.lastfm import RecentTrack, RecentTracksPage
from lastfm_stats.db.repositories.lastfm import IngestCounts, SyncCheckpoint
from lastfm_stats.ingest.lastfm import LastFmSyncService


class FakeClient:
    def __init__(self, pages: tuple[RecentTracksPage, ...]) -> None:
        self.pages = pages
        self.calls: list[dict[str, int | str | None]] = []

    def iter_recent_tracks(
        self,
        username: str,
        *,
        limit: int,
        from_timestamp: int | None,
        to_timestamp: int,
    ):
        self.calls.append(
            {
                "username": username,
                "limit": limit,
                "from_timestamp": from_timestamp,
                "to_timestamp": to_timestamp,
            }
        )
        yield from self.pages


class FakeRepository:
    def __init__(self, checkpoint: SyncCheckpoint) -> None:
        self.checkpoint = checkpoint
        self.ingested: list[tuple[RecentTrack, ...]] = []
        self.saved_timestamp: int | None = None

    def get_sync_checkpoint(self) -> SyncCheckpoint:
        return self.checkpoint

    def ingest_scrobbles(self, tracks: tuple[RecentTrack, ...]) -> IngestCounts:
        self.ingested.append(tracks)
        return IngestCounts(len(tracks), len(tracks), 0)

    def save_sync_checkpoint(self, timestamp: int) -> None:
        self.saved_timestamp = timestamp


def track(title: str, *, now_playing: bool = False) -> RecentTrack:
    return RecentTrack(
        title=title,
        artist="Fixture Artist",
        album=None,
        mbid=None,
        played_at=None if now_playing else datetime(2025, 12, 5, tzinfo=UTC),
        raw_payload={"name": title},
        platform="youtube_music",
        is_now_playing=now_playing,
    )


def page(
    number: int,
    *,
    scrobbles: tuple[RecentTrack, ...] = (),
    now_playing: RecentTrack | None = None,
) -> RecentTracksPage:
    return RecentTracksPage(number, 2, scrobbles, now_playing, ())


def test_initial_import_uses_one_fixed_to_for_all_pages_and_does_not_store_now_playing() -> None:
    now = datetime(2025, 12, 5, 12, 30, tzinfo=UTC)
    playing = track("Live", now_playing=True)
    client = FakeClient(
        (
            page(1, scrobbles=(track("First"),), now_playing=playing),
            page(2, scrobbles=(track("Second"),)),
        )
    )
    repository = FakeRepository(SyncCheckpoint(False, None))

    result = LastFmSyncService(
        client,
        repository,
        username="fixture-user",
        page_size=50,
        clock=lambda: now,
    ).sync()

    fixed_to = int(now.timestamp())
    assert client.calls == [
        {
            "username": "fixture-user",
            "limit": 50,
            "from_timestamp": None,
            "to_timestamp": fixed_to,
        }
    ]
    assert [len(batch) for batch in repository.ingested] == [1, 1]
    assert result.initial_import is True
    assert result.pages_fetched == 2
    assert result.now_playing == playing
    assert result.scrobbles_inserted == 2
    assert repository.saved_timestamp == fixed_to


def test_incremental_sync_uses_from_with_overlap() -> None:
    client = FakeClient((page(1),))
    repository = FakeRepository(SyncCheckpoint(True, 10_000))

    result = LastFmSyncService(
        client,
        repository,
        username="fixture-user",
        overlap_seconds=300,
        clock=lambda: datetime.fromtimestamp(11_000, tz=UTC),
    ).sync()

    assert client.calls[0]["from_timestamp"] == 9_700
    assert client.calls[0]["to_timestamp"] == 11_000
    assert result.initial_import is False
