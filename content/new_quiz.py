"""Create a new quiz: issue the next ID, create its folder and add it to the index.

Usage:
    python content/new_quiz.py "Planets of the Solar System"
    python content/new_quiz.py "Planets of the Solar System" --description "10 questions on the planets, for a general audience"

Creates, in the library folder (library/ unless QUIZ_LIBRARY says otherwise):
    quizzes/<ID>/quiz.json   with id and title, ready for questions
    quizzes/<ID>/README.md   description and notes
    a new row in quiz-index.csv, and the quiz in the README.md table
If there is no library yet, this starts one, at AAA-0001.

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

from content.library import show  # noqa: E402
from content.quiz_ids import (  # noqa: E402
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


def create_quiz(title: str, description: str = "", library: Path | None = None,
                today: dt.date | None = None) -> tuple[str, Path]:
    title = title.strip()
    if not title:
        raise ValueError("the quiz needs a title")
    created = (today or dt.date.today()).isoformat()
    quiz_id = next_id(highest_issued_id(library))

    folder = quizzes_dir(library) / quiz_id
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

    rows = read_index(library)
    rows.append({"id": quiz_id, "title": title, "created": created, "status": "active"})
    write_index(rows, library)

    from content.readme_index import refresh
    refresh(library)
    return quiz_id, folder


def main(argv: list[str] | None = None, library: Path | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a new quiz with the next quiz ID.")
    parser.add_argument("title", help="quiz title, shown on the intro card")
    parser.add_argument("--description", default="", help="one or two sentences for the quiz README")
    args = parser.parse_args(argv)
    try:
        quiz_id, folder = create_quiz(args.title, args.description, library)
    except ValueError as e:
        print(f"Cannot create quiz: {e}")
        return 1
    print(f"Created {quiz_id}: {args.title}")
    print(f"  {show(folder / 'quiz.json')}  (add questions here)")
    print(f"  {show(folder / 'README.md')}")
    print(f"  {show(folder.parent.parent)}: quiz-index.csv and README.md updated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
