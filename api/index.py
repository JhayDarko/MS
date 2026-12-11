import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lastfm_stats.api.app import app

__all__ = ["app"]
