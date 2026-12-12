"""Turn a quiz into one self-contained, interactive HTML page.

    python renderer/html_quiz.py AAA-0015            -> library/site/AAA-0015.html (+ logo.png)
    python renderer/html_quiz.py AAA-0012 AAA-0013 --out somewhere/
    python renderer/html_quiz.py --all              -> a page for every active quiz

Every run also refreshes the folder's home page (index.html) and its group pages
(renderer/site_index.py). A quiz's score screen links to its group page.

The page is a single file: styles, script, quiz data and fonts are all inside
it, so it opens straight from disk (double-click) and can be put on any static
host. Pages go to the site folder (content.library.site_dir: library/site/, or
QUIZ_SITE), which is kept in git and published by GitHub Pages.

The logo is NOT inside the page: the page shows logo.png from its own folder if
it is there (this script copies the library's logo beside the pages), so a
folder of pages downloads the logo once. The library's credit line
(brand.json "credit", e.g. "Created by ... All rights reserved.") is always
shown at the bottom. The player clicks an answer, sees right or
wrong at once, has a countdown per question (WEB_COUNTDOWN seconds, or ?countdown=N
in the address; running out counts as wrong), and gets a score and a review at the end. See docs/requirements.html.

The page template lives in renderer/html/ (page.html, page.css, page.js, and remote.js for TV remotes and ?tv=1).
The bundled fonts are cut down to just the letters the quiz uses (fontTools),
which keeps a page around 100 KB instead of about 4 MB.
"""

from __future__ import annotations

import argparse
import base64
import html
import io
import json
import mimetypes
import re
import shutil
import string
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so this works when run as a plain script

from content.library import credit as library_credit, logo_path, show, site_dir  # noqa: E402
from content.quiz_ids import is_valid_id, read_index, resolve_quiz  # noqa: E402
from content.validate import validate_file  # noqa: E402
from renderer.grouping import HOME_PAGE, group_file, split_subtitle  # noqa: E402

TEMPLATE_DIR = ROOT / "renderer" / "html"
FONTS_DIR = ROOT / "renderer" / "web" / "fonts"
MAIN_FONT = ("Montserrat", FONTS_DIR / "Montserrat-Variable.ttf", "100 900")
FALLBACK_FONT = ("Noto Sans", FONTS_DIR / "NotoSans-Variable.ttf", "100 900")
# Seconds per question on every web page (issue #65). A quiz's settings.countdownSeconds sets the
# video's countdown only. Anyone can override this per visit with ?countdown=N in the page address
# (page.js accepts COUNTDOWN_MIN to COUNTDOWN_MAX, the same range the quiz schema allows).
WEB_COUNTDOWN = 10
LOGO_NAME = "logo.png"  # the page looks for this file in its own folder


class PageError(Exception):
    """The quiz cannot be turned into a page (invalid quiz, missing image, ...)."""


# ----- pieces of the page ------------------------------------------------------------------

def data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def _image_src(value: str, quiz_dir: Path) -> str:
    """A full URL is kept as a link; a file beside quiz.json is put inside the page."""
    if re.match(r"^(https?:|data:)", value, re.I):
        return value
    path = (quiz_dir / value).resolve()
    if not path.is_file():
        raise PageError(f"Image not found: {path}")
    return data_uri(path)


def page_data(quiz: dict, quiz_dir: Path, with_logo: bool = True, credit: str = "") -> dict:
    """Only what the page needs, in the shape page.js reads."""
    questions = []
    for q in quiz["questions"]:
        item = {"question": q["question"], "choices": q["choices"], "correctIndex": q["correctIndex"]}
        if q.get("source"):
            item["source"] = q["source"]
        if q.get("citation"):
            item["citation"] = q["citation"]
        if q.get("image"):
            item["image"] = _image_src(q["image"], quiz_dir)
        questions.append(item)
    data = {
        "id": quiz["id"],
        "title": quiz["title"],
        "countdownSeconds": WEB_COUNTDOWN,
        "questions": questions,
    }
    if quiz.get("subtitle"):
        data["subtitle"] = quiz["subtitle"]
    if quiz.get("attribution"):
        data["attribution"] = quiz["attribution"]
    # Where the score screen's "more quizzes" button goes: the quiz's group page
    # (renderer/grouping.py), or the site's home page for a quiz without a group.
    group, _ = split_subtitle(quiz.get("subtitle"))
    data["more"] = ({"label": f"More {group} quizzes", "href": group_file(group)} if group
                    else {"label": "More quizzes", "href": HOME_PAGE})
    if with_logo:
        data["logo"] = LOGO_NAME
    if credit:
        data["credit"] = credit
    return data


def subset_font(path: Path, text: str) -> bytes | None:
    """The font cut down to the characters of `text` it has, as WOFF; None if it has none of them."""
    from fontTools import subset
    from fontTools.ttLib import TTFont

    # recalcTimestamp=False: the same quiz always gives the same bytes, so rebuilt pages
    # in the site folder only show up as changed in git when something really changed.
    font = TTFont(path, recalcTimestamp=False)
    cmap = font.getBestCmap()
    chars = "".join(sorted({c for c in text if ord(c) in cmap}))
    if not chars.strip():
        return None
    options = subset.Options()
    options.layout_features = ["*"]
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=chars)
    subsetter.subset(font)
    font.flavor = "woff"  # zlib-compressed
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def font_faces(text: str) -> str:
    """@font-face rules with the fonts inside: Montserrat for everything it has,
    Noto Sans only for the characters Montserrat lacks (Greek letters and the like)."""
    from fontTools.ttLib import TTFont

    rules = []
    main_cmap = TTFont(MAIN_FONT[1]).getBestCmap()
    missing = "".join(c for c in set(text) if ord(c) not in main_cmap and not c.isspace())
    for (family, path, weight), chars in ((MAIN_FONT, text), (FALLBACK_FONT, missing)):
        woff = subset_font(path, chars) if chars else None
        if woff:
            src = "data:font/woff;base64," + base64.b64encode(woff).decode("ascii")
            rules.append(f'@font-face {{ font-family: "{family}"; src: url("{src}") format("woff"); '
                         f"font-weight: {weight}; font-style: normal; font-display: block; }}")
    return "\n".join(rules)


def _all_text(value) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "".join(_all_text(v) for k, v in value.items() if k not in ("logo", "image", "source"))
    if isinstance(value, list):
        return "".join(_all_text(v) for v in value)
    return str(value)


def _script_json(data: dict) -> str:
    """JSON that is safe inside <script>: no "<" can end the script element early."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def build_page(quiz_path: Path, with_logo: bool = True, credit: str = "") -> str:
    """The complete HTML page for the quiz at `quiz_path`. With `with_logo`, it shows
    logo.png from its own folder when that file is there."""
    quiz_path = Path(quiz_path).resolve()
    if not quiz_path.exists():
        raise PageError(f"No quiz file at {quiz_path}")
    errors = validate_file(quiz_path)
    if errors:
        raise PageError(f"{quiz_path} is not a valid quiz:\n  - " + "\n  - ".join(errors))
    quiz = json.loads(quiz_path.read_text(encoding="utf-8"))
    data = page_data(quiz, quiz_path.parent, with_logo, credit)

    template = (TEMPLATE_DIR / "page.html").read_text(encoding="utf-8")
    css = (TEMPLATE_DIR / "page.css").read_text(encoding="utf-8")
    js = (TEMPLATE_DIR / "page.js").read_text(encoding="utf-8")
    remote_js = (TEMPLATE_DIR / "remote.js").read_text(encoding="utf-8")
    # Every character that can appear on screen: the quiz, the page's own words, and digits/ASCII.
    text = _all_text(data) + template + js + css + string.printable

    description = (f"{quiz['title']}: a {len(quiz['questions'])}-question quiz"
                   + (f" on {quiz['subtitle']}" if quiz.get("subtitle") else "") + ".")
    values = {
        "TITLE": html.escape(f"{quiz['title']} | Quiz"),
        "DESCRIPTION": html.escape(description),
        "QUIZ_ID": html.escape(quiz["id"]),
        "CSS": font_faces(text) + "\n" + css,
        "JS": js,
        "REMOTE_JS": remote_js,
        "QUIZ_JSON": _script_json(data),
    }
    # One pass, so text inside the quiz can never be mistaken for a {{PLACEHOLDER}}.
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: values[m.group(1)], template)


def write_if_changed(path: Path, text: str) -> bool:
    """Write `text` unless the file already holds it. Line endings don't count: git on Windows
    may have checked the file out with CRLF, and rewriting it would look like a change."""
    path = Path(path)
    if path.exists() and path.read_text(encoding="utf-8").replace("\r\n", "\n") == text:
        return False
    path.write_text(text, encoding="utf-8", newline="\n")
    return True


def write_page(quiz_path: Path, out_dir: Path | None = None, logo: Path | None = None,
               credit: str = "") -> Path:
    """Build the page and write it to `out_dir` (default: the site folder) as <ID>.html.
    With `logo`, that image is copied beside it as logo.png (only if it changed)."""
    page = build_page(quiz_path, with_logo=logo is not None, credit=credit)
    quiz_id = json.loads(Path(quiz_path).read_text(encoding="utf-8"))["id"]
    out_dir = Path(out_dir) if out_dir else site_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    if logo is not None:
        target = out_dir / LOGO_NAME
        if not target.exists() or target.read_bytes() != Path(logo).read_bytes():
            shutil.copyfile(logo, target)
    out = out_dir / f"{quiz_id}.html"
    write_if_changed(out, page)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Make a self-contained interactive HTML page for each quiz, then refresh the "
                    "folder's home page (index.html) listing them all.")
    parser.add_argument("quiz", nargs="*", help="quiz ID (e.g. AAA-0001) or path to a quiz JSON file")
    parser.add_argument("--all", action="store_true", help="every active quiz in the library")
    parser.add_argument("--out", type=Path,
                        help="folder for the pages (default: library/site/, or QUIZ_SITE)")
    parser.add_argument("--no-logo", action="store_true", help="no logo on the pages, and none copied")
    args = parser.parse_args(argv)
    if args.all:
        args.quiz = args.quiz + [r["id"] for r in read_index() if r["status"] == "active"]
    if not args.quiz:
        parser.error("give one or more quiz IDs, or --all")

    logo = None if args.no_logo else logo_path()
    credit = library_credit()
    failed = 0
    for arg in args.quiz:
        quiz = resolve_quiz(arg)
        if is_valid_id(arg) and not quiz.exists():
            print(f"No quiz with ID {arg} (looked for {show(quiz)}).")
            failed += 1
            continue
        try:
            out = write_page(quiz, args.out, logo, credit)
        except PageError as e:
            print(f"Cannot make a page for {arg}: {e}")
            failed += 1
            continue
        print(f"{arg}: {show(out)} ({out.stat().st_size / 1024:.0f} KB)")

    # Keep the home page in step with the pages now in the folder.
    from renderer.site_index import report, write_site
    print(report(*write_site(args.out)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
