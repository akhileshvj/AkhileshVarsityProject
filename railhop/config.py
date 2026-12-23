"""Settings, read from environment variables with sensible defaults (12-factor style).

The same code runs on a laptop and on AWS; only these variables change. On Elastic
Beanstalk they are set as environment properties, so no secret ever lives in git.
"""
import os
from pathlib import Path

ROOT = Path(__file__).parent.parent
DATA_FILE = Path(os.environ.get("RAILHOP_DATA", ROOT / "data" / "gtfs.zip"))
WEB_DIR = ROOT / "web"

# When set, the timetable is read from PostgreSQL (RDS on AWS) instead of the zip file.
# Example: postgresql+psycopg://railhop:railhop@localhost:5432/railhop
DATABASE_URL = os.environ.get("RAILHOP_DATABASE_URL")
