"""Where your own material lives: the quiz library folder.

Everything that belongs to one person's quizzes and channel is in one folder,
by default `library/` in the project:

    library/quizzes/<ID>/quiz.json   each quiz (with a README.md beside it)
    library/quiz-index.csv           every quiz ID ever issued
    library/README.md                table of all quizzes (generated)
    library/brand/                   optional: logo.png and brand.json (channel name, hashtags)
    library/uploads.csv              what is on YouTube (written by the publisher)
    library/output/                  rendered videos (not kept in git)
    library/site/                    web pages of quizzes, for GitHub Pages (kept in git; QUIZ_SITE moves it)

The tools never assume any particular quiz exists. Delete the folder and the
next `content/new_quiz.py` starts a fresh library at AAA-0001.

To keep the library somewhere else, set QUIZ_LIBRARY to a folder path, either in
your shell or in a `.env` file in the project folder (see .env.example).
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_VAR = "QUIZ_LIBRARY"
DEFAULT = "library"


def load_env(path: Path | None = None) -> None:
    """Read KEY=value lines from the project's .env file. Variables already set win."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if value and key not in os.environ:
            os.environ[key] = value.strip("\"'")


SITE_ENV_VAR = "QUIZ_SITE"


def _project_path(value: str) -> Path:
    path = Path(value).expanduser()
    return (path if path.is_absolute() else ROOT / path).resolve()


def site_dir() -> Path:
    """Where quiz web pages go (renderer/html_quiz.py): QUIZ_SITE if set (relative paths are
    from the project folder), else site/ inside the library. Kept in git and served by GitHub Pages."""
    load_env()
    value = os.environ.get(SITE_ENV_VAR)
    return _project_path(value) if value else library_dir() / "site"


def library_dir() -> Path:
    """The library folder: QUIZ_LIBRARY if set (relative paths are from the project folder), else library/."""
    load_env()
    return _project_path(os.environ.get(ENV_VAR) or DEFAULT)


def show(path: Path) -> str:
    """A path for messages: relative to the project folder when inside it."""
    path = Path(path).resolve()
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)


# ----- branding (optional) ------------------------------------------------------------

DEFAULT_BRAND = {"tags": ["quiz"], "hashtags": ["#quiz"]}


def logo_path(library: Path | None = None) -> Path | None:
    """library/brand/logo.png if there is one. Without it, videos have no logo."""
    path = (library if library is not None else library_dir()) / "brand" / "logo.png"
    return path if path.exists() else None


def brand(library: Path | None = None) -> dict:
    """YouTube tags and hashtags from library/brand/brand.json, with plain defaults."""
    import json

    path = (library if library is not None else library_dir()) / "brand" / "brand.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {key: list(data.get(key, default)) for key, default in DEFAULT_BRAND.items()}


def site_title(library: Path | None = None) -> str:
    """The heading of the site's home page, from brand.json's "siteTitle" (default "Quizzes")."""
    import json

    path = (library if library is not None else library_dir()) / "brand" / "brand.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return str(data.get("siteTitle") or "").strip() or "Quizzes"


def credit(library: Path | None = None) -> str:
    """The credit line for web pages ("Created by ... All rights reserved."), from
    library/brand/brand.json's "credit". Empty when not set: pages then show no credit."""
    import json

    path = (library if library is not None else library_dir()) / "brand" / "brand.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return str(data.get("credit") or "").strip()
