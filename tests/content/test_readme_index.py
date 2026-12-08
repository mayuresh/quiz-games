"""The quiz table in README.md: generated, kept current, never hand-edited.

Library tests use a throwaway library in tmp_path; only the first test reads the real README.
"""

import datetime as dt
import json
import shutil

import pytest

from content.new_quiz import create_quiz
from content.quiz_ids import read_index, write_index
from content.readme_index import END, START, build_table, main, updated_readme

TODAY = dt.date(2026, 12, 8)
README = f"# Library\n\nIntro.\n\n{START}\n{END}\n\nAfter.\n"


def test_real_readme_table_is_up_to_date(capsys):
    """Fails when a quiz is added, renamed or edited without refreshing README.md."""
    assert main(["--check"]) == 0, capsys.readouterr().out + " Run: python content/readme_index.py"


def library(tmp_path):
    (tmp_path / "README.md").write_text(README, encoding="utf-8")
    return tmp_path


def add_questions(root, quiz_id, n, **extra):
    path = root / "content" / "quizzes" / quiz_id / "quiz.json"
    quiz = json.loads(path.read_text(encoding="utf-8"))
    quiz["questions"] = [{"question": f"Q{i}", "choices": list("abcd"), "correctIndex": 0,
                          "source": "https://example.com"} for i in range(n)]
    quiz.update(extra)
    path.write_text(json.dumps(quiz), encoding="utf-8")


def test_new_quiz_adds_itself_to_the_readme_table(tmp_path):
    root = library(tmp_path)
    create_quiz("Planets", root=root, today=TODAY)
    text = (root / "README.md").read_text(encoding="utf-8")
    assert "| [AAA-0001](content/quizzes/AAA-0001/) | Planets |  | 0 | 10 s | Reviewed |" in text
    assert text.startswith("# Library\n\nIntro.\n\n") and text.endswith("\n\nAfter.\n")  # rest untouched


def test_table_shows_counts_subtitle_countdown_and_review_status(tmp_path):
    root = library(tmp_path)
    create_quiz("Planets", root=root, today=TODAY)
    create_quiz("Moons | Rings", root=root, today=TODAY)
    add_questions(root, "AAA-0001", 3, settings={"countdownSeconds": 5}, subtitle="Solar System")
    add_questions(root, "AAA-0002", 2)
    readme = root / "content" / "quizzes" / "AAA-0002" / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "- **Not yet reviewed by the owner.**\n", encoding="utf-8")
    table = build_table(root)
    assert table.startswith("2 quizzes, 5 questions.")
    assert "| [AAA-0001](content/quizzes/AAA-0001/) | Planets | Solar System | 3 | 5 s | Reviewed |" in table
    assert "| Moons \\| Rings |  | 2 | 10 s | Pending |" in table  # a | in a title can't break the table


def test_retired_quiz_stays_listed_without_a_folder(tmp_path):
    root = library(tmp_path)
    create_quiz("First", root=root, today=TODAY)
    create_quiz("Second", root=root, today=TODAY)
    shutil.rmtree(root / "content" / "quizzes" / "AAA-0001")
    rows = read_index(root)
    rows[0]["status"] = "retired"
    write_index(rows, root)
    table = build_table(root)
    assert "| AAA-0001 | First |  | — | — | Retired |" in table
    assert table.startswith("1 quizzes, 0 questions.")


def test_check_mode_reports_a_stale_table(tmp_path, capsys):
    root = library(tmp_path)
    create_quiz("Planets", root=root, today=TODAY)
    assert main(["--check"], root) == 0
    add_questions(root, "AAA-0001", 4)  # edited without refreshing
    assert main(["--check"], root) == 1
    assert main([], root) == 0 and main(["--check"], root) == 0


def test_readme_without_markers_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="markers"):
        updated_readme("# No table here\n", tmp_path)
