"""Validate quiz files before they are rendered.

Usage:
    python content/validate.py content/data/bollywood-90s.json [more files...]

Exit code 0 if every file is valid, 1 otherwise. Errors are printed per file
with the location of the problem, e.g. "questions[3].choices".

Two layers of checks:
  1. content/schema.json  - structure (fields, types, exactly 4 choices, ...)
  2. extra_checks()       - rules JSON Schema cannot express (duplicates)

Valid files can also get warnings (they do not fail validation):
  - time_sensitive_warnings() - wording like "current" or "latest" without
    "as of <date>"; such facts can go out of date after the video is published.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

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
        return "must not be blank"
    if error.validator in ("minItems", "maxItems") and path and path[-1] == "choices":
        return f"must have exactly 4 choices (found {len(error.instance)})"
    return error.message


def schema_errors(quiz: object) -> list[str]:
    validator = Draft202012Validator(load_schema())
    errors = sorted(validator.iter_errors(quiz), key=lambda e: list(e.absolute_path))
    return [f"{_location(e.absolute_path)}: {_friendly_message(e)}" for e in errors]


def extra_checks(quiz: dict) -> list[str]:
    """Checks that only make sense once the structure is valid."""
    errors = []
    seen_questions: dict[str, int] = {}
    for i, q in enumerate(quiz["questions"]):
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
    return validate_quiz(quiz)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip())
        return 1
    all_ok = True
    for arg in argv:
        path = Path(arg)
        errors = validate_file(path)
        if errors:
            all_ok = False
            print(f"FAIL  {path}")
            for err in errors:
                print(f"      - {err}")
        else:
            print(f"OK    {path}")
            for warning in time_sensitive_warnings(_read_quiz(path)):
                print(f"      ! {warning}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
