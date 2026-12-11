from typer.testing import CliRunner

from lastfm_stats.cli import cli

runner = CliRunner()


def test_version_command() -> None:
    result = runner.invoke(cli, ["version"])
    assert result.exit_code == 0
    assert "lastfm-stats 0.1.0" in result.stdout
