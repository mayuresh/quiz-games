"""Quiz IDs, the quiz library folders and the root index (issue #13).

    ID format:  AAA-1234  (three capital letters, hyphen, four digits)
    Sequence:   AAA-0001 ... AAA-9999, AAB-0001 ... ZZZ-9999  (-0000 never used)

    content/quizzes/<ID>/quiz.json   the quiz
    content/quizzes/<ID>/README.md   description and notes
    quiz-index.csv                   every ID ever issued: id, title, created, status

IDs are never reused. A deleted quiz keeps its index row with status "retired",
so the next ID is always one past the highest ID ever issued.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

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

def quizzes_dir(root: Path = ROOT) -> Path:
    return root / "content" / "quizzes"


def index_path(root: Path = ROOT) -> Path:
    return root / "quiz-index.csv"


def quiz_path(quiz_id: str, root: Path = ROOT) -> Path:
    return quizzes_dir(root) / quiz_id / "quiz.json"


def resolve_quiz(arg: str, root: Path = ROOT) -> Path:
    """Accept either a quiz ID (AAA-0001) or a path to a quiz JSON file."""
    return quiz_path(arg, root) if is_valid_id(arg) else Path(arg)


# --- index ------------------------------------------------------------------------

def read_index(root: Path = ROOT) -> list[dict]:
    path = index_path(root)
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_index(rows: list[dict], root: Path = ROOT) -> None:
    with index_path(root).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=INDEX_FIELDS)
        writer.writeheader()
        for row in sorted(rows, key=lambda r: r["id"]):
            writer.writerow({k: row[k] for k in INDEX_FIELDS})


def highest_issued_id(root: Path = ROOT) -> str | None:
    ids = [r["id"] for r in read_index(root) if is_valid_id(r["id"])]
    return max(ids) if ids else None  # string order == sequence order for this format


# --- whole-library consistency -------------------------------------------------------

def library_errors(root: Path = ROOT) -> list[str]:
    """Problems with the library as a whole: index vs folders, IDs, titles, READMEs."""
    import json

    errors = []
    rows = read_index(root)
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

    folders = sorted(p for p in quizzes_dir(root).glob("*") if p.is_dir()) if quizzes_dir(root).exists() else []
    folder_ids = {p.name for p in folders}

    for folder in folders:
        qid = folder.name
        where = f"content/quizzes/{qid}"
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
            errors.append(f"quiz-index.csv: {qid} is active but content/quizzes/{qid} does not exist "
                          "(mark it 'retired' if it was deleted)")
    return errors
