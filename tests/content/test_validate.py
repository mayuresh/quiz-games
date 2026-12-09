"""Tests for content/validate.py and content/schema.json (issues #7, #13, #16, #19, #23)."""

import copy
import json

import pytest

from content.new_quiz import create_quiz
from content.validate import (
    MAX_SUBTITLE,
    MAX_TITLE,
    length_warnings,
    main,
    time_sensitive_warnings,
    validate_file,
    validate_quiz,
)

VALID_QUIZ = {
    "id": "TST-0001",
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


def test_plain_text_citation_can_replace_the_source_link():
    # Material with no web link (issue #57): cite it as text instead.
    q = quiz(attribution="Based on course slides, CC BY-NC-ND.")
    del first_question(q)["source"]
    first_question(q)["citation"] = "Biochem Engineering Module 1, slide 8"
    assert validate_quiz(q) == []


def test_question_needs_a_source_or_a_citation():
    q = quiz()
    del first_question(q)["source"]
    assert validate_quiz(q) == [
        "questions[0]: needs a source (web link) or a citation (where the answer can be checked)"
    ]
    first_question(q)["citation"] = "  "
    assert any(e.startswith("questions[0].citation") for e in validate_quiz(q))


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


# --- allowedSources (issue #19) ----------------------------------------------

BOOK = "https://ncert.nic.in/textbook/pdf/leph101.pdf"


def book_quiz(*sources):
    q = quiz(allowedSources=[BOOK])
    for question, src in zip(q["questions"], sources):
        question["source"] = src
    return q


def test_sources_from_the_allowed_document_pass():
    assert validate_quiz(book_quiz(BOOK, BOOK)) == []


def test_page_fragment_is_allowed():
    assert validate_quiz(book_quiz(BOOK + "#page=3", BOOK + "#page=12")) == []


@pytest.mark.parametrize("other", [
    "https://en.wikipedia.org/wiki/Electric_charge",
    "https://ncert.nic.in/textbook/pdf/leph102.pdf#page=1",  # another chapter of the same book
    "https://ncert.nic.in/textbook/pdf/leph101.pdf.example.com",  # look-alike
    "http://ncert.nic.in/textbook/pdf/leph101.pdf",  # different URL scheme
])
def test_source_outside_allowed_documents_is_rejected(other):
    assert validate_quiz(book_quiz(BOOK, other)) == [
        f"questions[1].source: not one of this quiz's allowedSources ({other})"
    ]


def test_without_allowed_sources_any_source_is_fine():
    assert "allowedSources" not in quiz()
    assert validate_quiz(quiz()) == []


@pytest.mark.parametrize("bad,expected", [
    ([], "allowedSources: [] should be non-empty"),
    (["not a url"], "allowedSources[0]: must be a document URL starting with http:// or https://, without a #fragment"),
    ([BOOK + "#page=2"], "allowedSources[0]: must be a document URL starting with http:// or https://, without a #fragment"),
])
def test_malformed_allowed_sources_are_rejected(bad, expected):
    assert expected in validate_quiz(quiz(allowedSources=bad))


# --- subtitle and length warnings (issue #23) --------------------------------

def test_subtitle_is_optional_and_accepted():
    assert validate_quiz(quiz(subtitle="NCERT Class 12 Physics · Chapter 1")) == []


@pytest.mark.parametrize("bad", ["   ", 12])
def test_blank_or_non_text_subtitle_is_rejected(bad):
    assert any(e.startswith("subtitle:") for e in validate_quiz(quiz(subtitle=bad)))


def test_title_and_subtitle_at_the_limit_get_no_warning():
    q = quiz(title="T" * MAX_TITLE, subtitle="S" * MAX_SUBTITLE)
    assert length_warnings(q) == []


def test_long_title_and_subtitle_get_warnings_not_errors():
    q = quiz(title="T" * (MAX_TITLE + 1), subtitle="S" * (MAX_SUBTITLE + 1))
    warnings = length_warnings(q)
    assert warnings[0].startswith(f"title: {MAX_TITLE + 1} characters") and "'subtitle'" in warnings[0]
    assert warnings[1].startswith(f"subtitle: {MAX_SUBTITLE + 1} characters")
    assert validate_quiz(q) == []


def test_cli_shows_length_warning(tmp_path, capsys):
    f = tmp_path / "long.json"
    f.write_text(json.dumps(quiz(title="A very long quiz title that goes on and on and on")), encoding="utf-8")
    assert main([str(f)]) == 0
    assert "! title: 49 characters" in capsys.readouterr().out


# --- quiz IDs (issue #13) ----------------------------------------------------

def test_id_is_required():
    q = quiz()
    del q["id"]
    assert any("'id' is a required property" in e for e in validate_quiz(q))


@pytest.mark.parametrize("bad_id", ["aaa-0001", "AA-0001", "AAAA-0001", "AAA-001", "AAA-0000", "AAA0001", "AAA-00001"])
def test_badly_formed_id_is_rejected(bad_id):
    assert validate_quiz(quiz(id=bad_id)) == [
        "id: must be a quiz ID like AAA-0001 (three capital letters, hyphen, four digits, not 0000)"
    ]


def test_quiz_with_no_questions_says_so():
    assert "questions: has no questions yet" in validate_quiz(quiz(questions=[]))


def test_quiz_id_must_match_its_folder(tmp_path):
    folder = tmp_path / "AAB-0007"
    folder.mkdir()
    f = folder / "quiz.json"
    f.write_text(json.dumps(quiz(id="AAB-0007")), encoding="utf-8")
    assert validate_file(f) == []
    f.write_text(json.dumps(quiz(id="AAB-0008")), encoding="utf-8")
    assert validate_file(f) == ["id: 'AAB-0008' does not match its folder name 'AAB-0007'"]


# --- a whole library (built in tmp_path; never the real one) ------------------------

def make_library(root):
    """A library with one valid quiz, made the way a user would: new_quiz.py, then questions."""
    quiz_id, folder = create_quiz("Planets", library=root)
    path = folder / "quiz.json"
    path.write_text(json.dumps(quiz(id=quiz_id, title="Planets")), encoding="utf-8")
    from content.readme_index import refresh
    refresh(root)
    return quiz_id, path


def test_cli_accepts_a_quiz_id(tmp_path, capsys):
    quiz_id, _ = make_library(tmp_path)
    assert main([quiz_id], tmp_path) == 0
    assert f"OK    {quiz_id}" in capsys.readouterr().out


def test_cli_reports_unknown_id(tmp_path, capsys):
    assert main(["ZZZ-9999"], tmp_path) == 1
    assert "no quiz with this ID" in capsys.readouterr().out


def test_cli_all_checks_the_library_and_refreshes_the_readme_table(tmp_path, capsys):
    _, path = make_library(tmp_path)
    assert main(["--all"], tmp_path) == 0
    assert "1 quiz, index consistent" in capsys.readouterr().out
    q = json.loads(path.read_text(encoding="utf-8"))
    q["subtitle"] = "Solar System"  # edited by hand
    path.write_text(json.dumps(q), encoding="utf-8")
    assert main(["--all"], tmp_path) == 0
    assert "updated the quiz table" in capsys.readouterr().out
    assert "| Planets | Solar System |" in (tmp_path / "README.md").read_text(encoding="utf-8")


def test_no_library_at_all_is_a_valid_fresh_start(tmp_path, capsys):
    """Someone who deleted library/ can still run every check."""
    assert main(["--all"], tmp_path / "library") == 0
    assert "0 quizzes" in capsys.readouterr().out
