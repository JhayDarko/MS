import typer

app = typer.Typer(help="Last.fm listening statistics")


@app.callback()
def main() -> None:
    """Last.fm listening statistics commands."""


@app.command()
def version() -> None:
    """Show the application version."""
    typer.echo("lastfm-stats 0.1.0")
