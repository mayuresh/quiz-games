"""Preview a quiz in your web browser, with play/pause and a scrub bar.

Usage:
    python renderer/preview.py AAA-0001                          # by quiz ID
    python renderer/preview.py AAA-0001 --orientation vertical
    python renderer/preview.py path/to/quiz.json                 # by file

The quiz is validated first. Press Ctrl+C in the terminal to stop.
"""

from __future__ import annotations

import argparse
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so this works when run as a plain script

from content.quiz_ids import is_valid_id, resolve_quiz  # noqa: E402
from content.validate import validate_file  # noqa: E402
from renderer.server import page_url, start_server  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Preview a quiz in the browser.")
    parser.add_argument("quiz", help="quiz ID (e.g. AAA-0001) or path to a quiz JSON file")
    parser.add_argument("--orientation", choices=["horizontal", "vertical"], default="horizontal")
    args = parser.parse_args(argv)

    quiz = resolve_quiz(args.quiz).resolve()
    if is_valid_id(args.quiz) and not quiz.exists():
        print(f"No quiz with ID {args.quiz} (looked for {quiz}).")
        return 1
    errors = validate_file(quiz)
    if errors:
        print(f"Cannot preview {quiz}: it is not a valid quiz.")
        for err in errors:
            print(f"  - {err}")
        return 1
    if not quiz.is_relative_to(ROOT):
        print(f"Cannot preview {quiz}: the quiz must be inside {ROOT}.")
        return 1

    httpd, base = start_server()
    url = page_url(base, quiz, args.orientation, preview=True)
    print(f"Previewing {quiz.name} ({args.orientation})")
    print(f"  {url}")
    print("Space = play/pause, arrows = step 1 s, PageUp/PageDown = previous/next scene.")
    print("Press Ctrl+C here to stop.")
    webbrowser.open(url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        httpd.shutdown()
        print("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
