"""Tests for quiz IDs, new_quiz.py and library consistency (issue #13).

Library tests run against a throwaway library in tmp_path, never the real one.
"""

import datetime as dt
import json
from pathlib import Path

import pytest

from content.new_quiz import create_quiz, main as new_quiz_main
from content.quiz_ids import (
    ID_PATTERN,
    is_valid_id,
    library_errors,
    next_id,
    read_index,
    resolve_quiz,
    write_index,
)
from content.validate import load_schema

TODAY = dt.date(2026, 12, 8)


# --- ID format and sequence ----------------------------------------------------

@pytest.mark.parametrize("good", ["AAA-0001", "ZZZ-9999", "QZB-0420"])
def test_valid_ids(good):
    assert is_valid_id(good)


@pytest.mark.parametrize("bad", ["AAA-0000", "aaa-0001", "AA-0001", "AAA-001", "AAA0001", "AAA-00001", " AAA-0001", None, 1])
def test_invalid_ids(bad):
    assert not is_valid_id(bad)


@pytest.mark.parametrize("current,expected", [
    (None, "AAA-0001"),
    ("AAA-0001", "AAA-0002"),
    ("AAA-0999", "AAA-1000"),
    ("AAA-9999", "AAB-0001"),
    ("AAZ-9999", "ABA-0001"),
    ("AZZ-9999", "BAA-0001"),
    ("ZZY-9999", "ZZZ-0001"),
])
def test_next_id_sequence(current, expected):
    assert next_id(current) == expected


def test_sequence_ends_at_zzz_9999():
    with pytest.raises(ValueError, match="ZZZ-9999"):
        next_id("ZZZ-9999")


def test_schema_uses_the_same_id_rule():
    assert load_schema()["properties"]["id"]["pattern"] == ID_PATTERN


def test_resolve_quiz_accepts_id_or_path(tmp_path):
    assert resolve_quiz("AAB-0003", tmp_path) == tmp_path / "content" / "quizzes" / "AAB-0003" / "quiz.json"
    assert resolve_quiz("some/file.json", tmp_path) == Path("some/file.json")


# --- creating quizzes ----------------------------------------------------------------

def test_first_quiz_gets_aaa_0001_with_folder_readme_and_index_row(tmp_path):
    quiz_id, folder = create_quiz("Planets of the Solar System", "Ten questions on the planets.", tmp_path, TODAY)
    assert quiz_id == "AAA-0001"
    assert folder == tmp_path / "content" / "quizzes" / "AAA-0001"

    quiz = json.loads((folder / "quiz.json").read_text(encoding="utf-8"))
    assert quiz == {"id": "AAA-0001", "title": "Planets of the Solar System",
                    "settings": {"countdownSeconds": 10}, "questions": []}

    readme = (folder / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("# AAA-0001\n") and "Ten questions on the planets." in readme and "2026-12-08" in readme

    assert read_index(tmp_path) == [
        {"id": "AAA-0001", "title": "Planets of the Solar System", "created": "2026-12-08", "status": "active"}
    ]
    assert library_errors(tmp_path) == []


def test_ids_are_sequential(tmp_path):
    ids = [create_quiz(f"Quiz {n}", root=tmp_path, today=TODAY)[0] for n in range(3)]
    assert ids == ["AAA-0001", "AAA-0002", "AAA-0003"]


def test_retired_ids_are_never_reused(tmp_path):
    create_quiz("First", root=tmp_path, today=TODAY)
    create_quiz("Second", root=tmp_path, today=TODAY)
    # Delete the newest quiz the proper way: remove its folder, mark it retired.
    import shutil
    shutil.rmtree(tmp_path / "content" / "quizzes" / "AAA-0002")
    rows = read_index(tmp_path)
    rows[1]["status"] = "retired"
    write_index(rows, tmp_path)
    assert library_errors(tmp_path) == []

    assert create_quiz("Third", root=tmp_path, today=TODAY)[0] == "AAA-0003"


def test_sequence_continues_across_letter_rollover(tmp_path):
    write_index([{"id": "AAA-9999", "title": "Old", "created": "2026-01-01", "status": "retired"}], tmp_path)
    assert create_quiz("Next", root=tmp_path, today=TODAY)[0] == "AAB-0001"


def test_blank_title_is_refused(tmp_path):
    with pytest.raises(ValueError):
        create_quiz("   ", root=tmp_path, today=TODAY)
    assert read_index(tmp_path) == []


def test_new_quiz_command(tmp_path, capsys):
    assert new_quiz_main(["US Presidents", "--description", "Ten questions."], root=tmp_path) == 0
    out = capsys.readouterr().out
    assert "Created AAA-0001: US Presidents" in out
    assert "content/quizzes/AAA-0001/quiz.json" in out
    assert read_index(tmp_path)[0]["title"] == "US Presidents"


def test_new_quiz_command_refuses_blank_title(tmp_path, capsys):
    assert new_quiz_main(["  "], root=tmp_path) == 1
    assert "Cannot create quiz" in capsys.readouterr().out


# --- library consistency ---------------------------------------------------------------

@pytest.fixture
def library(tmp_path):
    create_quiz("First", root=tmp_path, today=TODAY)
    create_quiz("Second", root=tmp_path, today=TODAY)
    return tmp_path


def test_folder_missing_from_index_is_reported(library):
    rows = read_index(library)
    write_index(rows[:1], library)
    assert library_errors(library) == [
        "content/quizzes/AAA-0002: not in quiz-index.csv (create quizzes with content/new_quiz.py)"
    ]


def test_active_index_row_without_folder_is_reported(library):
    import shutil
    shutil.rmtree(library / "content" / "quizzes" / "AAA-0002")
    assert library_errors(library) == [
        "quiz-index.csv: AAA-0002 is active but content/quizzes/AAA-0002 does not exist "
        "(mark it 'retired' if it was deleted)"
    ]


def test_retired_quiz_whose_folder_still_exists_is_reported(library):
    rows = read_index(library)
    rows[0]["status"] = "retired"
    write_index(rows, library)
    assert library_errors(library) == [
        "content/quizzes/AAA-0001: quiz-index.csv marks AAA-0001 as retired, but the folder still exists"
    ]


def test_title_mismatch_is_reported(library):
    f = library / "content" / "quizzes" / "AAA-0001" / "quiz.json"
    quiz = json.loads(f.read_text(encoding="utf-8"))
    quiz["title"] = "Renamed"
    f.write_text(json.dumps(quiz), encoding="utf-8")
    assert library_errors(library) == [
        "content/quizzes/AAA-0001: title in quiz.json ('Renamed') differs from quiz-index.csv ('First')"
    ]


def test_duplicate_and_malformed_index_rows_are_reported(library):
    rows = read_index(library)
    rows.append(dict(rows[0]))
    rows.append({"id": "bad", "title": "x", "created": "2026-12-08", "status": "active"})
    write_index(rows, library)
    errors = library_errors(library)
    assert any("AAA-0001 is listed more than once" in e for e in errors)
    assert any("'bad' is not a valid ID" in e for e in errors)


def test_missing_readme_and_badly_named_folder_are_reported(library):
    (library / "content" / "quizzes" / "AAA-0001" / "README.md").unlink()
    (library / "content" / "quizzes" / "my-quiz").mkdir()
    errors = library_errors(library)
    assert "content/quizzes/AAA-0001: README.md is missing" in errors
    assert "content/quizzes/my-quiz: folder name must be a quiz ID like AAA-0001" in errors
