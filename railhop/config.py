"""Settings, read from environment variables with sensible defaults (12-factor style)."""
import os
from pathlib import Path

ROOT = Path(__file__).parent.parent
DATA_FILE = Path(os.environ.get("RAILHOP_DATA", ROOT / "data" / "gtfs.zip"))
WEB_DIR = ROOT / "web"
