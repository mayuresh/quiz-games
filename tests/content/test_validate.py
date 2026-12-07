"""Tests for content/validate.py and content/schema.json (issue #7)."""

import copy
import json
from pathlib import Path

import pytest

from content.validate import main, time_sensitive_warnings, validate_file, validate_quiz

DATA_DIR = Path(__file__).resolve().parents[2] / "content" / "data"

VALID_QUIZ = {
    "title": "Bollywood Movies of the 90s",
    "settings": {"countdownSeconds": 10},
    "questions": [
        {
            "question": "Which 1995 film starred Shah Rukh Khan and Kajol?",
            "image": None,
            "choices": ["Darr", "Dilwale Dulhania Le Jayenge", "Baazigar", "Karan Arjun"],
            "correctIndex": 1,
            "source": "https://en.wikipedia.org/wiki/Dilwale_Dulhania_Le_Jayenge",
        },
        {
            "question": "Who directed Kuch Kuch Hota Hai (1998)?",
            "choices": ["Karan Johar", "Aditya Chopra", "Sooraj Barjatya", "Yash Chopra"],
            "correctIndex": 0,
            "source": "https://en.wikipedia.org/wiki/Kuch_Kuch_Hota_Hai",
        },
    ],
}


def quiz(**changes):
    """A deep copy of VALID_QUIZ, with optional top-level overrides."""
    q = copy.deepcopy(VALID_QUIZ)
    q.update(changes)
    return q


def first_question(q):
    return q["questions"][0]


# --- valid input ---------------------------------------------------------

def test_valid_quiz_has_no_errors():
    assert validate_quiz(quiz()) == []


def test_settings_and_image_are_optional():
    q = quiz()
    del q["settings"]
    del first_question(q)["image"]
    assert validate_quiz(q) == []


# --- structure (schema) --------------------------------------------------

def test_missing_source_is_rejected():
    q = quiz()
    del first_question(q)["source"]
    errors = validate_quiz(q)
    assert any("questions[0]" in e and "source" in e for e in errors)


def test_source_must_be_a_web_link():
    q = quiz()
    first_question(q)["source"] = "Wikipedia"
    assert (
        "questions[0].source: must be a web link starting with http:// or https://"
        in validate_quiz(q)
    )


@pytest.mark.parametrize("count", [3, 5])
def test_exactly_four_choices_required(count):
    q = quiz()
    first_question(q)["choices"] = [f"Option {i}" for i in range(count)]
    assert (
        f"questions[0].choices: must have exactly 4 choices (found {count})"
        in validate_quiz(q)
    )


@pytest.mark.parametrize("bad_index", [-1, 4, "1", 1.5])
def test_correct_index_must_be_0_to_3(bad_index):
    q = quiz()
    first_question(q)["correctIndex"] = bad_index
    assert any("questions[0].correctIndex" in e for e in validate_quiz(q))


def test_misspelled_field_is_rejected():
    q = quiz()
    first_question(q)["corectIndex"] = 1
    assert any("corectIndex" in e for e in validate_quiz(q))


def test_blank_question_text_is_rejected():
    q = quiz()
    first_question(q)["question"] = "   "
    assert "questions[0].question: must not be blank" in validate_quiz(q)


def test_empty_question_list_is_rejected():
    assert any("questions" in e for e in validate_quiz(quiz(questions=[])))


@pytest.mark.parametrize("seconds", [2, 61])
def test_countdown_out_of_range_is_rejected(seconds):
    errors = validate_quiz(quiz(settings={"countdownSeconds": seconds}))
    assert any("settings.countdownSeconds" in e for e in errors)


# --- extra checks --------------------------------------------------------

def test_duplicate_choices_are_rejected_ignoring_case_and_spaces():
    q = quiz()
    first_question(q)["choices"] = ["Darr", "darr ", "Baazigar", "Karan Arjun"]
    assert "questions[0].choices: two or more choices are the same" in validate_quiz(q)


def test_duplicate_question_is_rejected():
    q = quiz()
    q["questions"][1]["question"] = q["questions"][0]["question"].upper()
    assert "questions[1].question: duplicate of questions[0]" in validate_quiz(q)


# --- as-of rule (issue #16) ------------------------------------------------

@pytest.mark.parametrize("text", [
    "Who is the current Speaker of the US House of Representatives?",
    "Which country currently has the largest population?",
    "Who holds the latest world record for the men's 100 m?",
    "Which party is in power today in the UK?",
])
def test_time_sensitive_question_gets_a_warning(text):
    q = quiz()
    first_question(q)["question"] = text
    warnings = time_sensitive_warnings(q)
    assert len(warnings) == 1 and warnings[0].startswith("questions[0].question: may go out of date")
    assert validate_quiz(q) == [], "a warning must not make the quiz invalid"


def test_dated_question_gets_no_warning():
    q = quiz()
    first_question(q)["question"] = "As of 2026, who is the current Speaker of the US House?"
    assert time_sensitive_warnings(q) == []


def test_timeless_questions_get_no_warning():
    assert time_sensitive_warnings(quiz()) == []


def test_cli_shows_warning_but_still_passes(tmp_path, capsys):
    q = quiz()
    first_question(q)["question"] = "Who is the current Secretary-General of the UN?"
    f = tmp_path / "dated.json"
    f.write_text(json.dumps(q), encoding="utf-8")
    assert main([str(f)]) == 0
    out = capsys.readouterr().out
    assert f"OK    {f}" in out and "! questions[0].question: may go out of date ('current')" in out


# --- files and command line ----------------------------------------------

def test_invalid_json_file_reports_line(tmp_path):
    f = tmp_path / "broken.json"
    f.write_text('{"title": "x",,}', encoding="utf-8")
    errors = validate_file(f)
    assert len(errors) == 1 and "not valid JSON" in errors[0] and "line 1" in errors[0]


def test_file_saved_with_windows_bom_is_accepted(tmp_path):
    f = tmp_path / "bom.json"
    f.write_text(json.dumps(quiz()), encoding="utf-8-sig")
    assert validate_file(f) == []


def test_missing_file_is_reported(tmp_path):
    assert validate_file(tmp_path / "nope.json") == ["file not found"]


def test_cli_exit_codes(tmp_path, capsys):
    good = tmp_path / "good.json"
    good.write_text(json.dumps(quiz()), encoding="utf-8")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(quiz(questions=[])), encoding="utf-8")

    assert main([str(good)]) == 0
    assert main([str(good), str(bad)]) == 1
    out = capsys.readouterr().out
    assert f"OK    {good}" in out and f"FAIL  {bad}" in out


# --- real content --------------------------------------------------------

@pytest.mark.parametrize(
    "path", sorted(DATA_DIR.glob("*.json")), ids=lambda p: p.name
)
def test_every_quiz_in_content_data_is_valid(path):
    assert validate_file(path) == []
