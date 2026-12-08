"""Quiz IDs, the quiz library folders and the root index (issue #13).

    ID format:  AAA-1234  (three capital letters, hyphen, four digits)
    Sequence:   AAA-0001 ... AAA-9999, AAB-0001 ... ZZZ-9999  (-0000 never used)

    <library>/quizzes/<ID>/quiz.json   the quiz
    <library>/quizzes/<ID>/README.md   description and notes
    <library>/quiz-index.csv           every ID ever issued: id, title, created, status

<library> is library/ unless QUIZ_LIBRARY says otherwise (content/library.py).
Every function takes the library folder; None means the configured one.

IDs are never reused. A deleted quiz keeps its index row with status "retired",
so the next ID is always one past the highest ID ever issued.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from content.library import ROOT, library_dir  # noqa: F401  (ROOT re-exported for scripts)

ID_PATTERN = r"^[A-Z]{3}-(?!0000)[0-9]{4}$"
_ID_RE = re.compile(ID_PATTERN)
FIRST_ID = "AAA-0001"

INDEX_FIELDS = ["id", "title", "created", "status"]
STATUSES = ("active", "retired")


# --- IDs -----------------------------------------------------------------------

def is_valid_id(value: object) -> bool:
    return isinstance(value, str) and bool(_ID_RE.match(value))


def next_id(highest: str | None) -> str:
    """The ID after `highest` (or the first ID if there is none yet)."""
    if highest is None:
        return FIRST_ID
    if not is_valid_id(highest):
        raise ValueError(f"not a quiz ID: {highest!r}")
    letters, number = highest[:3], int(highest[4:])
    if number < 9999:
        return f"{letters}-{number + 1:04d}"
    # Roll the letters over like an odometer: AAZ -> ABA, AZZ -> BAA.
    chars = list(letters)
    for i in (2, 1, 0):
        if chars[i] != "Z":
            chars[i] = chr(ord(chars[i]) + 1)
            return "".join(chars) + "-0001"
        chars[i] = "A"
    raise ValueError("all quiz IDs up to ZZZ-9999 have been used")


# --- locations ---------------------------------------------------------------------

def _lib(library: Path | None) -> Path:
    return Path(library) if library is not None else library_dir()


def quizzes_dir(library: Path | None = None) -> Path:
    return _lib(library) / "quizzes"


def index_path(library: Path | None = None) -> Path:
    return _lib(library) / "quiz-index.csv"


def quiz_path(quiz_id: str, library: Path | None = None) -> Path:
    return quizzes_dir(library) / quiz_id / "quiz.json"


def resolve_quiz(arg: str, library: Path | None = None) -> Path:
    """Accept either a quiz ID (AAA-0001) or a path to a quiz JSON file."""
    return quiz_path(arg, library) if is_valid_id(arg) else Path(arg)


# --- index ------------------------------------------------------------------------

def read_index(library: Path | None = None) -> list[dict]:
    path = index_path(library)
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_index(rows: list[dict], library: Path | None = None) -> None:
    path = index_path(library)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=INDEX_FIELDS)
        writer.writeheader()
        for row in sorted(rows, key=lambda r: r["id"]):
            writer.writerow({k: row[k] for k in INDEX_FIELDS})


def highest_issued_id(library: Path | None = None) -> str | None:
    ids = [r["id"] for r in read_index(library) if is_valid_id(r["id"])]
    return max(ids) if ids else None  # string order == sequence order for this format


# --- whole-library consistency -------------------------------------------------------

def library_errors(library: Path | None = None) -> list[str]:
    """Problems with the library as a whole: index vs folders, IDs, titles, READMEs."""
    import json

    errors = []
    rows = read_index(library)
    if rows and list(rows[0].keys()) != INDEX_FIELDS:
        errors.append(f"quiz-index.csv: columns must be {', '.join(INDEX_FIELDS)}")
        return errors

    seen: set[str] = set()
    by_id: dict[str, dict] = {}
    for n, row in enumerate(rows, start=2):  # line 1 is the header
        qid = row.get("id", "")
        if not is_valid_id(qid):
            errors.append(f"quiz-index.csv line {n}: '{qid}' is not a valid ID like AAA-0001")
            continue
        if qid in seen:
            errors.append(f"quiz-index.csv line {n}: {qid} is listed more than once")
        seen.add(qid)
        by_id[qid] = row
        if row.get("status") not in STATUSES:
            errors.append(f"quiz-index.csv line {n}: status must be 'active' or 'retired'")

    qdir = quizzes_dir(library)
    folders = sorted(p for p in qdir.glob("*") if p.is_dir()) if qdir.exists() else []
    folder_ids = {p.name for p in folders}

    for folder in folders:
        qid = folder.name
        where = f"quizzes/{qid}"
        if not is_valid_id(qid):
            errors.append(f"{where}: folder name must be a quiz ID like AAA-0001")
            continue
        row = by_id.get(qid)
        if row is None:
            errors.append(f"{where}: not in quiz-index.csv (create quizzes with content/new_quiz.py)")
        elif row.get("status") != "active":
            errors.append(f"{where}: quiz-index.csv marks {qid} as {row.get('status')}, but the folder still exists")
        if not (folder / "README.md").exists():
            errors.append(f"{where}: README.md is missing")
        quiz_file = folder / "quiz.json"
        if not quiz_file.exists():
            errors.append(f"{where}: quiz.json is missing")
        elif row is not None:
            try:
                title = json.loads(quiz_file.read_text(encoding="utf-8-sig")).get("title")
            except (json.JSONDecodeError, AttributeError):
                title = None  # reported by the per-quiz validation
            if title is not None and title != row.get("title"):
                errors.append(
                    f"{where}: title in quiz.json ('{title}') differs from quiz-index.csv ('{row.get('title')}')"
                )

    for qid, row in by_id.items():
        if row.get("status") == "active" and qid not in folder_ids:
            errors.append(f"quiz-index.csv: {qid} is active but quizzes/{qid} does not exist "
                          "(mark it 'retired' if it was deleted)")
    return errors
