import json
from copy import deepcopy
from pathlib import Path

import httpx
import pytest

from lastfm_stats.clients.lastfm import (
    LastFmApiError,
    LastFmClient,
    LastFmResponseError,
    detect_platform,
    parse_recent_tracks_response,
)

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_parser_accepts_single_track_object_and_empty_optional_fields() -> None:
    page = parse_recent_tracks_response(load_fixture("lastfm_recenttracks_single.json"))

    assert page.page == 1
    assert page.total_pages == 2
    assert len(page.scrobbles) == 1
    assert page.scrobbles[0].title == "First Track"
    assert page.scrobbles[0].artist == "Artist One"
    assert page.scrobbles[0].album is None
    assert page.scrobbles[0].mbid is None
    assert page.scrobbles[0].platform == "youtube_music"
    assert page.scrobbles[0].played_at is not None
    assert page.now_playing is None


def test_platform_detection_recognizes_artist_title_video_pattern() -> None:
    assert detect_platform("The Artist - The Track", "Some Channel") == "youtube"
    assert detect_platform("The Track [Official Audio]", "Some Channel") == "youtube"


def test_parser_separates_now_playing_and_reports_incomplete_rows() -> None:
    page = parse_recent_tracks_response(load_fixture("lastfm_recenttracks_mixed.json"))

    assert len(page.scrobbles) == 1
    assert page.scrobbles[0].platform == "youtube"
    assert page.now_playing is not None
    assert page.now_playing.title == "Currently Playing"
    assert page.now_playing.played_at is None
    assert page.skipped_tracks == ("track[2]: missing title or artist",)


def test_parser_accepts_empty_track_value() -> None:
    page = parse_recent_tracks_response(load_fixture("lastfm_recenttracks_empty.json"))

    assert page.total_pages == 1
    assert page.scrobbles == ()
    assert page.now_playing is None


def test_parser_defaults_empty_pagination_fields() -> None:
    page = parse_recent_tracks_response(
        {"recenttracks": {"@attr": {"page": "", "totalPages": ""}, "track": []}}
    )

    assert page.page == 1
    assert page.total_pages == 1


def test_parser_reports_api_errors() -> None:
    with pytest.raises(LastFmApiError, match="API error 29"):
        parse_recent_tracks_response({"error": 29, "message": "Rate limit exceeded"})


def test_client_retries_transient_http_error_and_keeps_fixed_to_on_all_pages() -> None:
    calls: list[httpx.Request] = []
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503)
        payload = deepcopy(load_fixture("lastfm_recenttracks_single.json"))
        payload["recenttracks"]["@attr"]["page"] = request.url.params["page"]
        return httpx.Response(200, json=payload)

    with LastFmClient(
        "test-key",
        retry_attempts=3,
        retry_base_seconds=0.25,
        sleep=delays.append,
        transport=httpx.MockTransport(handler),
    ) as client:
        pages = list(
            client.iter_recent_tracks(
                "test-user",
                limit=100,
                from_timestamp=123,
                to_timestamp=456,
            )
        )

    assert [page.page for page in pages] == [1, 2]
    assert [request.url.params["page"] for request in calls[1:]] == ["1", "2"]
    assert all(request.url.params["to"] == "456" for request in calls[1:])
    assert all(request.url.params["from"] == "123" for request in calls[1:])
    assert delays == [0.25]


def test_client_retries_retryable_lastfm_api_error() -> None:
    calls = 0
    delays: list[float] = []

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                200,
                json={"error": 29, "message": "Rate limit exceeded"},
            )
        return httpx.Response(200, json=load_fixture("lastfm_recenttracks_empty.json"))

    with LastFmClient(
        "test-key",
        retry_attempts=2,
        retry_base_seconds=0.5,
        sleep=delays.append,
        transport=httpx.MockTransport(handler),
    ) as client:
        page = client.get_recent_tracks("test-user")

    assert page.scrobbles == ()
    assert calls == 2
    assert delays == [0.5]


def test_parser_rejects_malformed_response_shape() -> None:
    with pytest.raises(LastFmResponseError, match="recenttracks object"):
        parse_recent_tracks_response({"recenttracks": []})
