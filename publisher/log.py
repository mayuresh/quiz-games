"""The upload log: publisher/uploads.csv, one row per quiz video on YouTube.

It is what stops a video being uploaded twice, and it is kept in git so the
link between a quiz ID and its YouTube video is never lost.
"""

from __future__ import annotations

import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = ROOT / "publisher" / "uploads.csv"
FIELDS = ["quiz_id", "orientation", "video_id", "playlist_id", "date", "how", "file_sha256"]


def read_log(path: Path | None = None) -> list[dict]:
    path = path or LOG_PATH
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def append(row: dict, path: Path | None = None) -> None:
    """Add one row, writing the header if the log is new. Written at once, so a crash loses nothing."""
    path = path or LOG_PATH
    new = not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in FIELDS})


def find(quiz_id: str, orientation: str, rows: list[dict]) -> dict | None:
    return next((r for r in rows if r["quiz_id"] == quiz_id and r["orientation"] == orientation), None)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()
