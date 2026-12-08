"""Create a new quiz: issue the next ID, create its folder and add it to the index.

Usage:
    python content/new_quiz.py "Planets of the Solar System"
    python content/new_quiz.py "Planets of the Solar System" --description "10 questions on the planets, for a general audience"

Creates:
    content/quizzes/<ID>/quiz.json   with id and title, ready for questions
    content/quizzes/<ID>/README.md   description and notes
    a new row in quiz-index.csv

This is the only way IDs should be issued, so they stay unique and sequential.
The new quiz.json has no questions yet, so it fails validation until they are added.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so this works as a plain script

from content.quiz_ids import (  # noqa: E402
    ROOT,
    highest_issued_id,
    next_id,
    quizzes_dir,
    read_index,
    write_index,
)

README_TEMPLATE = """# {quiz_id}

**{title}**

{description}

## Notes
- Created: {created}
- Every question's `source` link in `quiz.json` is where its answer can be checked.
"""


def create_quiz(title: str, description: str = "", root: Path = ROOT, today: dt.date | None = None) -> tuple[str, Path]:
    title = title.strip()
    if not title:
        raise ValueError("the quiz needs a title")
    created = (today or dt.date.today()).isoformat()
    quiz_id = next_id(highest_issued_id(root))

    folder = quizzes_dir(root) / quiz_id
    folder.mkdir(parents=True, exist_ok=False)  # never overwrite an existing quiz
    quiz = {"id": quiz_id, "title": title, "settings": {"countdownSeconds": 10}, "questions": []}
    (folder / "quiz.json").write_text(json.dumps(quiz, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (folder / "README.md").write_text(
        README_TEMPLATE.format(
            quiz_id=quiz_id,
            title=title,
            description=description.strip() or "_Describe the quiz: topic, scope, audience._",
            created=created,
        ),
        encoding="utf-8",
    )

    rows = read_index(root)
    rows.append({"id": quiz_id, "title": title, "created": created, "status": "active"})
    write_index(rows, root)
    _refresh_readme(root)
    return quiz_id, folder


def _refresh_readme(root: Path) -> None:
    """Add the new quiz to the table in the root README.md, if there is one."""
    from content.readme_index import START, updated_readme

    readme = root / "README.md"
    if readme.exists() and START in (text := readme.read_text(encoding="utf-8")):
        readme.write_text(updated_readme(text, root), encoding="utf-8")


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description="Create a new quiz with the next quiz ID.")
    parser.add_argument("title", help="quiz title, shown on the intro card")
    parser.add_argument("--description", default="", help="one or two sentences for the quiz README")
    args = parser.parse_args(argv)
    try:
        quiz_id, folder = create_quiz(args.title, args.description, root)
    except ValueError as e:
        print(f"Cannot create quiz: {e}")
        return 1
    rel = folder.relative_to(root).as_posix()
    print(f"Created {quiz_id}: {args.title}")
    print(f"  {rel}/quiz.json  (add questions here)")
    print(f"  {rel}/README.md")
    print("  quiz-index.csv and README.md updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
