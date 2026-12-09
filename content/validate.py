"""Validate quizzes before they are rendered.

Usage:
    python content/validate.py AAA-0001 [AAB-0042 ...]     # by quiz ID
    python content/validate.py path/to/quiz.json           # by file
    python content/validate.py --all                       # the whole library

Exit code 0 if everything is valid, 1 otherwise. Errors are printed per quiz
with the location of the problem, e.g. "questions[3].choices".

Checks:
  1. content/schema.json  - structure (id, fields, types, exactly 4 choices, ...)
  2. extra_checks()       - rules JSON Schema cannot express (duplicates,
                            sources outside the quiz's allowedSources)
  3. a quiz.json's id must match its folder name (library/quizzes/<ID>/quiz.json)
  4. --all also checks the library as a whole: quiz-index.csv vs folders
     (content/quiz_ids.py), and refreshes the quiz table in library/README.md

Valid files can also get warnings (they do not fail validation):
  - time_sensitive_warnings() - wording like "current" or "latest" without
    "as of <date>"; such facts can go out of date after the video is published.
  - length_warnings()         - a title or subtitle long enough to crowd the
    intro card (limits MAX_TITLE, MAX_SUBTITLE).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so this works as a plain script
from content.library import show  # noqa: E402
from content.quiz_ids import library_errors, quizzes_dir, resolve_quiz  # noqa: E402

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.json"


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def _location(path) -> str:
    """Turn a jsonschema path like ['questions', 3, 'choices'] into 'questions[3].choices'."""
    out = ""
    for part in path:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out or "(top level)"


def _normalise(text: str) -> str:
    """Compare text ignoring case and extra spaces, so 'DDLJ ' and 'ddlj' count as duplicates."""
    return " ".join(text.split()).casefold()


def _friendly_message(error) -> str:
    """Replace jsonschema's technical wording where it would confuse a content editor."""
    path = list(error.absolute_path)
    if error.validator == "pattern":
        if path and path[-1] == "source":
            return "must be a web link starting with http:// or https://"
        if len(path) == 2 and path[0] == "allowedSources":
            return "must be a document URL starting with http:// or https://, without a #fragment"
        if path == ["id"]:
            return "must be a quiz ID like AAA-0001 (three capital letters, hyphen, four digits, not 0000)"
        return "must not be blank"
    if error.validator == "anyOf" and len(path) == 2 and path[0] == "questions":
        return "needs a source (web link) or a citation (where the answer can be checked)"
    if error.validator in ("minItems", "maxItems") and path and path[-1] == "choices":
        return f"must have exactly 4 choices (found {len(error.instance)})"
    if error.validator == "minItems" and path == ["questions"]:
        return "has no questions yet"
    return error.message


def schema_errors(quiz: object) -> list[str]:
    validator = Draft202012Validator(load_schema())
    errors = sorted(validator.iter_errors(quiz), key=lambda e: list(e.absolute_path))
    return [f"{_location(e.absolute_path)}: {_friendly_message(e)}" for e in errors]


def extra_checks(quiz: dict) -> list[str]:
    """Checks that only make sense once the structure is valid."""
    errors = []
    seen_questions: dict[str, int] = {}
    allowed = quiz.get("allowedSources")
    for i, q in enumerate(quiz["questions"]):
        # Exact document match (fragment such as #page=3 removed), so look-alike URLs don't pass.
        if allowed is not None and "source" in q and q["source"].split("#", 1)[0] not in allowed:
            errors.append(
                f"questions[{i}].source: not one of this quiz's allowedSources ({q['source']})"
            )

        normalised = [_normalise(c) for c in q["choices"]]
        if len(set(normalised)) != len(normalised):
            errors.append(f"questions[{i}].choices: two or more choices are the same")

        key = _normalise(q["question"])
        if key in seen_questions:
            errors.append(
                f"questions[{i}].question: duplicate of questions[{seen_questions[key]}]"
            )
        else:
            seen_questions[key] = i
    return errors


def validate_quiz(quiz: object) -> list[str]:
    """Return a list of human-readable problems. Empty list = valid."""
    errors = schema_errors(quiz)
    if errors:
        # Extra checks assume a well-formed quiz; skip them until structure is fixed.
        return errors
    return extra_checks(quiz)


_TIME_SENSITIVE = re.compile(
    r"\b(current|currently|now|nowadays|today|incumbent|reigning|sitting|latest|"
    r"recent|recently|this year|at present|present-day)\b",
    re.IGNORECASE,
)
_AS_OF = re.compile(r"\bas of\b", re.IGNORECASE)


def time_sensitive_warnings(quiz: dict) -> list[str]:
    """Questions whose answer may change over time and don't say 'as of <date>'.

    A heuristic: it flags wording, so some warnings are harmless (e.g. electric
    "current"). The rule: prefer facts that don't change; otherwise date the
    question, e.g. "As of 2026, who ...".
    """
    warnings = []
    for i, q in enumerate(quiz["questions"]):
        match = _TIME_SENSITIVE.search(q["question"])
        if match and not _AS_OF.search(q["question"]):
            warnings.append(
                f"questions[{i}].question: may go out of date ('{match.group(0)}'). "
                "Prefer a fact that doesn't change, or add 'As of <year>, ...'"
            )
    return warnings


# Longest title/subtitle that stays tidy on the intro card, measured by rendering
# (issue #23): a 40-character title takes at most 2 lines horizontally and 3
# vertically; a 50-character subtitle 1 line horizontally and 2 vertically.
MAX_TITLE = 40
MAX_SUBTITLE = 50


def length_warnings(quiz: dict) -> list[str]:
    """Titles/subtitles long enough to crowd the intro card. Longer text still renders."""
    warnings = []
    for field, limit in (("title", MAX_TITLE), ("subtitle", MAX_SUBTITLE)):
        text = quiz.get(field, "")
        if len(text) > limit:
            hint = " Move details such as book or chapter into 'subtitle'." if field == "title" else ""
            warnings.append(
                f"{field}: {len(text)} characters; over {limit} it wraps to many lines on the intro card.{hint}"
            )
    return warnings


def all_warnings(quiz: dict) -> list[str]:
    return length_warnings(quiz) + time_sensitive_warnings(quiz)


def _read_quiz(path: Path):
    # utf-8-sig also accepts the invisible byte-order mark some Windows editors add.
    return json.loads(path.read_text(encoding="utf-8-sig"))


def validate_file(path: Path) -> list[str]:
    try:
        quiz = _read_quiz(path)
    except FileNotFoundError:
        return ["file not found"]
    except json.JSONDecodeError as e:
        return [f"not valid JSON: {e.msg} (line {e.lineno}, column {e.colno})"]
    errors = validate_quiz(quiz)
    # A quiz in its library folder must carry that folder's ID.
    if not errors and path.name == "quiz.json" and quiz["id"] != path.parent.name:
        errors.append(f"id: '{quiz['id']}' does not match its folder name '{path.parent.name}'")
    return errors


def _report(label: str, path: Path) -> bool:
    errors = validate_file(path)
    if errors:
        print(f"FAIL  {label}")
        for err in errors:
            print(f"      - {err}")
        return False
    print(f"OK    {label}")
    for warning in all_warnings(_read_quiz(path)):
        print(f"      ! {warning}")
    return True


def main(argv: list[str], library: Path | None = None) -> int:
    if not argv:
        print(__doc__.strip())
        return 1
    all_ok = True
    if argv == ["--all"]:
        from content.readme_index import readme_path, refresh

        quiz_files = sorted(quizzes_dir(library).glob("*/quiz.json"))
        for path in quiz_files:
            all_ok &= _report(path.parent.name, path)
        problems = library_errors(library)
        if not problems and quiz_files and refresh(library):
            print(f"      (updated the quiz table in {show(readme_path(library))})")
        if problems:
            all_ok = False
            print(f"FAIL  library {show(quizzes_dir(library).parent)}")
            for p in problems:
                print(f"      - {p}")
        else:
            count = len(quiz_files)
            print(f"OK    library {show(quizzes_dir(library).parent)}: "
                  f"{count} {'quiz' if count == 1 else 'quizzes'}, index consistent")
        return 0 if all_ok else 1
    for arg in argv:
        path = resolve_quiz(arg, library)
        label = arg if path != Path(arg) else str(path)
        if not path.exists() and path != Path(arg):
            print(f"FAIL  {arg}")
            print(f"      - no quiz with this ID ({show(path)} not found)")
            all_ok = False
            continue
        all_ok &= _report(label, path)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
