"""Downloads the timetable used by RailHop into data/gtfs.zip.

Source: an unofficial GTFS feed of Indian Railways made by P. Radha Krishna
(https://github.com/Neo2308/indianrailways-gtfs), copied by the Mobility Database
(https://mobilitydatabase.org/feeds/gtfs/mdb-2867). The feed states no licence.
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

URL = "https://files.mobilitydatabase.org/mdb-2867/mdb-2867-202605310101/mdb-2867-202605310101.zip"
TARGET = Path(__file__).parent.parent / "data" / "gtfs.zip"

if __name__ == "__main__":
    TARGET.parent.mkdir(exist_ok=True)
    print(f"Downloading {URL}")
    with urllib.request.urlopen(URL, timeout=120) as r:
        body = r.read()
    TARGET.write_bytes(body)
    print(f"Saved {len(body) / 1e6:.1f} MB to {TARGET}, sha256 {hashlib.sha256(body).hexdigest()}")
    sys.exit(0)
