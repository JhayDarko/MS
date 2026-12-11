import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, func, select
from sqlalchemy.orm import Session

from lastfm_stats.clients.lastfm import RecentTrack
from lastfm_stats.db.models import Scrobble, SourceTrack
from lastfm_stats.db.repositories.lastfm import LastFmRepository

pytestmark = pytest.mark.integration


def test_repository_deduplicates_scrobbles_and_null_album_tracks() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL repository checks")

    engine = create_engine(database_url)
    title = f"repository-fixture-{uuid4()}"
    first_time = datetime(2025, 12, 5, 12, 0, tzinfo=UTC)
    first = RecentTrack(
        title=title,
        artist="Fixture Artist",
        album=None,
        mbid=None,
        played_at=first_time,
        raw_payload={"name": title, "artist": {"#text": "Fixture Artist"}},
        platform="youtube_music",
    )
    same_scrobble = first
    later_scrobble = replace(first, played_at=first_time + timedelta(minutes=5))

    try:
        repository = LastFmRepository(engine=engine)
        first_counts = repository.ingest_scrobbles((first,))
        repeated_counts = repository.ingest_scrobbles((same_scrobble,))
        later_counts = repository.ingest_scrobbles((later_scrobble,))

        assert first_counts.source_tracks_inserted == 1
        assert first_counts.scrobbles_inserted == 1
        assert repeated_counts.source_tracks_inserted == 0
        assert repeated_counts.scrobbles_inserted == 0
        assert repeated_counts.scrobbles_duplicated == 1
        assert later_counts.source_tracks_inserted == 0
        assert later_counts.scrobbles_inserted == 1

        with Session(engine) as session:
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(SourceTrack)
                    .where(SourceTrack.raw_title == title)
                )
                == 1
            )
            scrobble = session.scalar(
                select(Scrobble).join(SourceTrack).where(SourceTrack.raw_title == title).limit(1)
            )
            assert scrobble is not None
            assert scrobble.raw_payload == first.raw_payload
    finally:
        with engine.begin() as connection:
            source_ids = select(SourceTrack.id).where(SourceTrack.raw_title == title)
            connection.execute(delete(Scrobble).where(Scrobble.source_track_id.in_(source_ids)))
            connection.execute(delete(SourceTrack).where(SourceTrack.raw_title == title))
        engine.dispose()
