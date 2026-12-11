import re
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx


class LastFmError(Exception):
    """Base error for Last.fm client failures."""


class LastFmResponseError(LastFmError):
    """The Last.fm response was missing required or valid data."""


class LastFmApiError(LastFmError):
    def __init__(self, code: int | None, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"Last.fm API error {code or 'unknown'}: {message}")

    @property
    def retryable(self) -> bool:
        return self.code in {8, 11, 16, 29}


class LastFmRequestError(LastFmError):
    """A network or HTTP failure occurred while requesting Last.fm."""


@dataclass(frozen=True)
class RecentTrack:
    title: str
    artist: str
    album: str | None
    mbid: str | None
    played_at: datetime | None
    raw_payload: dict[str, Any]
    platform: str
    is_now_playing: bool = False


@dataclass(frozen=True)
class RecentTracksPage:
    page: int
    total_pages: int
    scrobbles: tuple[RecentTrack, ...]
    now_playing: RecentTrack | None
    skipped_tracks: tuple[str, ...]


def _read_text(value: object) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        text = value.get("#text")
        if not isinstance(text, str) or not text.strip():
            text = value.get("name")
        return text if isinstance(text, str) else None
    return None


def detect_platform(title: str, artist: str) -> str:
    """Infer a likely source from explicit video/channel metadata."""
    normalized_artist = artist.casefold().strip()
    if normalized_artist.endswith("vevo") or normalized_artist.endswith("- topic"):
        return "youtube"

    video_marker = re.search(
        r"\b(?:official\s+(?:music\s+)?(?:video|audio)|lyric\s+video|visualizer|video\s+oficial)\b",
        title,
        flags=re.IGNORECASE,
    )
    if video_marker:
        return "youtube"

    if re.fullmatch(r"\s*.+\s+[-–—]\s+.+\s*", title):
        return "youtube"

    if title.strip() and artist.strip():
        return "youtube_music"
    return "unknown"


def _parse_timestamp(value: object) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=UTC)
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _normalize_track_items(value: object) -> list[object]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, Mapping):
        return [value]
    raise LastFmResponseError("recenttracks.track must be an object, list, or empty value")


def parse_recent_tracks_response(
    payload: Mapping[str, Any], *, requested_page: int = 1
) -> RecentTracksPage:
    """Parse Last.fm recenttracks JSON, including single-object and empty responses."""
    if "error" in payload:
        raw_code = payload.get("error")
        try:
            code = int(raw_code) if raw_code is not None else None
        except (TypeError, ValueError):
            code = None
        message = payload.get("message")
        raise LastFmApiError(code, str(message or "unspecified error"))

    response = payload.get("recenttracks")
    if not isinstance(response, Mapping):
        raise LastFmResponseError("Last.fm response does not contain a recenttracks object")

    attributes = response.get("@attr")
    attributes = attributes if isinstance(attributes, Mapping) else {}
    try:
        total_pages = max(1, int(attributes.get("totalPages") or 1))
        page = int(attributes.get("page") or requested_page)
    except (TypeError, ValueError) as exc:
        raise LastFmResponseError("Invalid pagination metadata in Last.fm response") from exc

    tracks: list[RecentTrack] = []
    skipped: list[str] = []
    now_playing: RecentTrack | None = None
    for index, item in enumerate(_normalize_track_items(response.get("track"))):
        if not isinstance(item, Mapping):
            skipped.append(f"track[{index}]: expected an object")
            continue

        title = _read_text(item.get("name"))
        artist = _read_text(item.get("artist"))
        if not title or not title.strip() or not artist or not artist.strip():
            skipped.append(f"track[{index}]: missing title or artist")
            continue

        album = _read_text(item.get("album"))
        mbid = _read_text(item.get("mbid"))
        date_payload = item.get("date")
        date_payload = date_payload if isinstance(date_payload, Mapping) else {}
        played_at = _parse_timestamp(date_payload.get("uts"))
        attrs = item.get("@attr")
        attrs = attrs if isinstance(attrs, Mapping) else {}
        is_now_playing = str(attrs.get("nowplaying", "")).casefold() == "true"

        if not is_now_playing and played_at is None:
            skipped.append(f"track[{index}]: missing or invalid scrobble timestamp")
            continue

        recent_track = RecentTrack(
            title=title,
            artist=artist,
            album=album if album and album.strip() else None,
            mbid=mbid if mbid and mbid.strip() else None,
            played_at=None if is_now_playing else played_at,
            raw_payload=dict(item),
            platform=detect_platform(title, artist),
            is_now_playing=is_now_playing,
        )
        if is_now_playing:
            now_playing = recent_track
        else:
            tracks.append(recent_track)

    return RecentTracksPage(
        page=page,
        total_pages=total_pages,
        scrobbles=tuple(tracks),
        now_playing=now_playing,
        skipped_tracks=tuple(skipped),
    )


class LastFmClient:
    def __init__(
        self,
        api_key: str,
        *,
        api_url: str = "https://ws.audioscrobbler.com/2.0/",
        timeout_seconds: float = 15.0,
        retry_attempts: int = 3,
        retry_base_seconds: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if retry_attempts < 1:
            raise ValueError("retry_attempts must be at least one")
        if timeout_seconds <= 0 or retry_base_seconds < 0:
            raise ValueError("timeouts must be positive and retry delay non-negative")
        self.api_key = api_key
        self.api_url = api_url
        self.retry_attempts = retry_attempts
        self.retry_base_seconds = retry_base_seconds
        self.sleep = sleep
        self._http = httpx.Client(timeout=timeout_seconds, transport=transport)

    def __enter__(self) -> "LastFmClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def get_recent_tracks(
        self,
        username: str,
        *,
        page: int = 1,
        limit: int = 200,
        from_timestamp: int | None = None,
        to_timestamp: int | None = None,
    ) -> RecentTracksPage:
        params: dict[str, str | int] = {
            "method": "user.getRecentTracks",
            "user": username,
            "api_key": self.api_key,
            "format": "json",
            "page": page,
            "limit": limit,
        }
        if from_timestamp is not None:
            params["from"] = from_timestamp
        if to_timestamp is not None:
            params["to"] = to_timestamp

        payload = self._request_json(params)
        return parse_recent_tracks_response(payload, requested_page=page)

    def iter_recent_tracks(
        self,
        username: str,
        *,
        limit: int = 200,
        from_timestamp: int | None = None,
        to_timestamp: int | None = None,
    ) -> Iterator[RecentTracksPage]:
        first_page = self.get_recent_tracks(
            username,
            page=1,
            limit=limit,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp,
        )
        yield first_page
        for page_number in range(2, first_page.total_pages + 1):
            yield self.get_recent_tracks(
                username,
                page=page_number,
                limit=limit,
                from_timestamp=from_timestamp,
                to_timestamp=to_timestamp,
            )

    def _request_json(self, params: dict[str, str | int]) -> Mapping[str, Any]:
        for attempt in range(1, self.retry_attempts + 1):
            try:
                response = self._http.get(self.api_url, params=params)
            except httpx.TransportError as exc:
                if attempt == self.retry_attempts:
                    raise LastFmRequestError(
                        f"Last.fm request failed after {attempt} attempts "
                        f"({type(exc).__name__})"
                    ) from None
                self.sleep(self._retry_delay(attempt))
                continue

            if response.status_code == 429 or response.status_code >= 500:
                if attempt == self.retry_attempts:
                    raise LastFmRequestError(
                        f"Last.fm returned HTTP {response.status_code} after {attempt} attempts"
                    )
                self.sleep(self._retry_delay(attempt, response))
                continue
            if response.is_error:
                raise LastFmRequestError(f"Last.fm returned HTTP {response.status_code}")

            try:
                payload = response.json()
            except ValueError as exc:
                raise LastFmResponseError("Last.fm returned invalid JSON") from exc
            if not isinstance(payload, Mapping):
                raise LastFmResponseError("Last.fm returned a non-object JSON response")

            if "error" in payload:
                raw_code = payload.get("error")
                try:
                    code = int(raw_code) if raw_code is not None else None
                except (TypeError, ValueError):
                    code = None
                api_error = LastFmApiError(
                    code,
                    str(payload.get("message") or "unspecified error"),
                )
                if api_error.retryable and attempt < self.retry_attempts:
                    self.sleep(self._retry_delay(attempt))
                    continue
                raise api_error
            return payload

        raise LastFmRequestError("Last.fm request failed without a response")

    def _retry_delay(self, attempt: int, response: httpx.Response | None = None) -> float:
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    return max(0.0, float(retry_after))
                except ValueError:
                    pass
        return self.retry_base_seconds * (2 ** (attempt - 1))
