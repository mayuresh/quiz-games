"""The site's home page: index.html listing every quiz page in the site folder.

    python renderer/site_index.py                 -> library/site/index.html
    python renderer/site_index.py --out somewhere/

It is also rebuilt automatically by renderer/html_quiz.py whenever quiz pages are
built, so it never goes stale.

The list comes from the quiz pages themselves (each carries its quiz data), so it
always matches exactly what is in the folder. Quizzes are grouped by subtitle:
the part before " · " ("NCERT Class 12 Chemistry · Unit 9" -> group
"NCERT Class 12 Chemistry", shown as "Unit 9"). Quizzes without a subtitle go in a
last group, "More quizzes". Groups are ordered by their oldest quiz ID; inside a
group, by the rest of the subtitle with numbers in number order (Unit 9 before
Unit 10), then by ID.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import string
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so this works when run as a plain script

from content.library import credit as library_credit, show, site_dir, site_title  # noqa: E402
from content.quiz_ids import is_valid_id  # noqa: E402
from renderer.html_quiz import TEMPLATE_DIR, font_faces, write_if_changed  # noqa: E402

INDEX_NAME = "index.html"
NO_GROUP = "More quizzes"
# "Group · detail"; en/em dashes and a bar are accepted too.
GROUP_SEPARATOR = re.compile(r"\s+[·–—|]\s+")
_QUIZ_DATA = re.compile(r'<script type="application/json" id="quiz-data">(.*?)</script>', re.S)


@dataclass(frozen=True)
class Entry:
    id: str
    file: str
    title: str
    group: str
    detail: str
    questions: int
    seconds: int


def split_subtitle(subtitle: str | None) -> tuple[str, str]:
    """('NCERT Class 12 Chemistry', 'Unit 9') from 'NCERT Class 12 Chemistry · Unit 9'."""
    if not subtitle or not subtitle.strip():
        return NO_GROUP, ""
    parts = GROUP_SEPARATOR.split(subtitle.strip(), maxsplit=1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def _natural(text: str) -> list:
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower())
            for part in re.split(r"(\d+)", text) if part]


def read_entries(folder: Path) -> list[Entry]:
    """One entry per quiz page (<ID>.html) in `folder`, read from the page's own quiz data."""
    entries = []
    for page in sorted(Path(folder).glob("*.html")):
        if not is_valid_id(page.stem):
            continue  # index.html and anything else that isn't a quiz page
        match = _QUIZ_DATA.search(page.read_text(encoding="utf-8"))
        if not match:
            print(f"Skipping {page.name}: no quiz data in it (not made by html_quiz.py?)")
            continue
        data = json.loads(match.group(1))
        group, detail = split_subtitle(data.get("subtitle"))
        entries.append(Entry(data["id"], page.name, data["title"], group, detail,
                             len(data["questions"]), int(data["countdownSeconds"])))
    return entries


def grouped(entries: list[Entry]) -> list[tuple[str, list[Entry]]]:
    groups: dict[str, list[Entry]] = {}
    for e in entries:
        groups.setdefault(e.group, []).append(e)
    for items in groups.values():
        items.sort(key=lambda e: (_natural(e.detail), e.id))
    return sorted(groups.items(), key=lambda kv: (kv[0] == NO_GROUP, min(e.id for e in kv[1])))


def _count(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def build_index(folder: Path, title: str = "Quizzes", credit: str = "") -> str:
    entries = read_entries(folder)
    groups = grouped(entries)
    esc = html.escape

    parts = []
    for name, items in groups:
        cards = []
        for e in items:
            detail = f'<span class="card-detail">{esc(e.detail)}</span>' if e.detail else ""
            cards.append(
                f'      <li><a class="card" href="{esc(e.file)}">{detail}'
                f'<span class="card-title">{esc(e.title)}</span>'
                f'<span class="card-meta">{_count(e.questions, "question")} · {e.seconds} s each</span></a></li>')
        parts.append(
            f'  <section class="group">\n'
            f'    <div class="group-head"><h2>{esc(name)}</h2>'
            f'<span class="group-count">{_count(len(items), "quiz", "quizzes")}</span></div>\n'
            f'    <ul class="cards">\n' + "\n".join(cards) + "\n    </ul>\n  </section>")
    if not entries:
        parts.append('  <p class="empty muted">No quizzes yet.</p>')

    n = len(entries)
    summary = (_count(n, "quiz", "quizzes") +
               (f" in {_count(len(groups), 'group')}" if len(groups) > 1 else "") + ". Pick one to play.")
    template = (TEMPLATE_DIR / "index.html").read_text(encoding="utf-8")
    css = (TEMPLATE_DIR / "index.css").read_text(encoding="utf-8")
    body = "\n".join(parts)
    footer = f"<footer>{esc(credit)}</footer>" if credit else ""
    shown_text = html.unescape(re.sub(r"<[^>]+>", " ", body)) + title + summary + credit + template + string.printable
    values = {
        "TITLE": esc(title),
        "DESCRIPTION": esc(f"{title}: {summary}"),
        "HEADING": esc(title),
        "SUMMARY": esc(summary),
        "CSS": font_faces(shown_text) + "\n" + css,
        "GROUPS": body,
        "CREDIT": footer,
    }
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: values[m.group(1)], template)


def write_index(folder: Path | None = None, title: str | None = None, credit: str | None = None) -> Path:
    """Write index.html into `folder` (default: the site folder) from the quiz pages there."""
    folder = Path(folder) if folder else site_dir()
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / INDEX_NAME
    page = build_index(folder,
                       site_title() if title is None else title,
                       library_credit() if credit is None else credit)
    write_if_changed(out, page)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make the site's home page listing every quiz page.")
    parser.add_argument("--out", type=Path, help="the folder of quiz pages (default: library/site/, or QUIZ_SITE)")
    args = parser.parse_args(argv)
    out = write_index(args.out)
    print(f"Home page: {show(out)} ({len(read_entries(out.parent))} quizzes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
