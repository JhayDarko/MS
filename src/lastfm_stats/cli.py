import typer

from lastfm_stats.clients.lastfm import LastFmClient, LastFmError
from lastfm_stats.config import get_settings
from lastfm_stats.db.repositories.lastfm import LastFmRepository
from lastfm_stats.ingest.lastfm import LastFmSyncService

cli = typer.Typer(help="Last.fm listening statistics")


@cli.callback()
def main() -> None:
    """Last.fm listening statistics commands."""


@cli.command()
def version() -> None:
    """Show the application version."""
    typer.echo("lastfm-stats 0.1.0")


@cli.command()
def sync(
    overlap_seconds: int | None = typer.Option(
        None,
        min=0,
        help="Incremental sync overlap in seconds (defaults to LASTFM_SYNC_OVERLAP_SECONDS).",
    ),
) -> None:
    """Import the full Last.fm history or sync new scrobbles."""
    settings = get_settings()
    if not settings.lastfm_api_key or not settings.lastfm_username:
        raise typer.BadParameter("Set LASTFM_API_KEY and LASTFM_USERNAME in .env")

    try:
        with LastFmClient(
            settings.lastfm_api_key,
            api_url=settings.lastfm_api_url,
            timeout_seconds=settings.lastfm_timeout_seconds,
            retry_attempts=settings.lastfm_retry_attempts,
            retry_base_seconds=settings.lastfm_retry_base_seconds,
        ) as client:
            result = LastFmSyncService(
                client,
                LastFmRepository(),
                username=settings.lastfm_username,
                page_size=settings.lastfm_page_size,
                overlap_seconds=(
                    overlap_seconds
                    if overlap_seconds is not None
                    else settings.lastfm_sync_overlap_seconds
                ),
            ).sync()
    except LastFmError as exc:
        typer.echo(f"Last.fm sync failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    mode = "initial import" if result.initial_import else "incremental sync"
    typer.echo(
        f"{mode}: {result.pages_fetched} pages, "
        f"{result.scrobbles_inserted} scrobbles added, "
        f"{result.scrobbles_duplicated} duplicates skipped."
    )
    if result.skipped_tracks:
        typer.echo(
            f"Skipped {len(result.skipped_tracks)} malformed track(s): "
            + "; ".join(result.skipped_tracks),
            err=True,
        )
    if result.now_playing is not None:
        typer.echo(
            f"Now playing (not stored as a scrobble): "
            f"{result.now_playing.artist} - {result.now_playing.title}"
        )
