"""The site's own pages: the home page (index.html) and one page per quiz group.

    python renderer/site_index.py                 -> library/site/index.html + group pages
    python renderer/site_index.py --out somewhere/

They are also rebuilt automatically by renderer/html_quiz.py whenever quiz pages
are built, so they never go stale.

Everything comes from the quiz pages in the folder (each carries its quiz data), so
the site always matches exactly what is there. Grouping (renderer/grouping.py): a
quiz's group is its subtitle before " · ".

  - Each group gets a page, e.g. ncert-class-12-chemistry.html, listing its quizzes:
    a link to share with someone who wants only those quizzes.
  - The home page has one card per group of two or more quizzes, linking to the group
    page, and links one-off quizzes (no subtitle, or alone in their group) directly.
  - Group pages whose group no longer has quizzes are deleted. Only files this script
    made are ever deleted (recognised by their generator tag).

Order: groups by their oldest quiz ID; inside a group by the rest of the subtitle with
numbers in number order (Unit 9 before Unit 10), then by ID.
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
from renderer.grouping import HOME_PAGE, NO_GROUP, group_file, split_subtitle  # noqa: E402
from renderer.html_quiz import TEMPLATE_DIR, font_faces, write_if_changed  # noqa: E402

INDEX_NAME = HOME_PAGE
GENERATOR_HOME = "quiz-games renderer/site_index.py home"
GENERATOR_GROUP = "quiz-games renderer/site_index.py group"
_QUIZ_DATA = re.compile(r'<script type="application/json" id="quiz-data">(.*?)</script>', re.S)
esc = html.escape


@dataclass(frozen=True)
class Entry:
    id: str
    file: str
    title: str
    group: str | None
    detail: str
    questions: int
    seconds: int


@dataclass(frozen=True)
class Group:
    name: str
    file: str
    entries: tuple[Entry, ...]

    @property
    def questions(self) -> int:
        return sum(e.questions for e in self.entries)


def read_entries(folder: Path) -> list[Entry]:
    """One entry per quiz page (<ID>.html) in `folder`, read from the page's own quiz data."""
    entries = []
    for page in sorted(Path(folder).glob("*.html")):
        if not is_valid_id(page.stem):
            continue  # the site's own pages and anything else that isn't a quiz page
        match = _QUIZ_DATA.search(page.read_text(encoding="utf-8"))
        if not match:
            print(f"Skipping {page.name}: no quiz data in it (not made by html_quiz.py?)")
            continue
        data = json.loads(match.group(1))
        group, detail = split_subtitle(data.get("subtitle"))
        entries.append(Entry(data["id"], page.name, data["title"], group, detail,
                             len(data["questions"]), int(data["countdownSeconds"])))
    return entries


def _natural(text: str) -> list:
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower())
            for part in re.split(r"(\d+)", text) if part]


def groups_of(entries: list[Entry]) -> list[Group]:
    """Every named group (even of one quiz), oldest first, quizzes in natural order."""
    by_name: dict[str, list[Entry]] = {}
    for e in entries:
        if e.group:
            by_name.setdefault(e.group, []).append(e)
    groups = [Group(name, group_file(name), tuple(sorted(items, key=lambda e: (_natural(e.detail), e.id))))
              for name, items in by_name.items()]
    return sorted(groups, key=lambda g: min(e.id for e in g.entries))


def one_offs(entries: list[Entry], groups: list[Group]) -> list[Entry]:
    """Quizzes linked straight from the home page: no group, or alone in their group."""
    alone = {g.name for g in groups if len(g.entries) == 1}
    return sorted((e for e in entries if e.group is None or e.group in alone), key=lambda e: e.id)


def _count(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


# ----- HTML pieces ------------------------------------------------------------------------------

def _quiz_card(e: Entry, show_detail: bool = True) -> str:
    detail = f'<span class="card-detail">{esc(e.detail)}</span>' if show_detail and e.detail else ""
    return (f'      <li><a class="card" href="{esc(e.file)}">{detail}'
            f'<span class="card-title">{esc(e.title)}</span>'
            f'<span class="card-meta">{_count(e.questions, "question")} · {e.seconds} s each</span></a></li>')


def _group_card(g: Group) -> str:
    return (f'      <li><a class="card collection" href="{esc(g.file)}">'
            f'<span class="card-detail">{_count(len(g.entries), "quiz", "quizzes")}</span>'
            f'<span class="card-title">{esc(g.name)}</span>'
            f'<span class="card-meta">{_count(g.questions, "question")} · '
            f'<span class="card-go">See all &rarr;</span></span></a></li>')


def _section(heading: str, count: str, cards: list[str]) -> str:
    return (f'  <section class="group">\n'
            f'    <div class="group-head"><h2>{esc(heading)}</h2><span class="group-count">{esc(count)}</span></div>\n'
            f'    <ul class="cards">\n' + "\n".join(cards) + "\n    </ul>\n  </section>")


def _page(*, title: str, generator: str, eyebrow: str, heading: str, summary: str,
          sections: str, nav: str, credit: str) -> str:
    template = (TEMPLATE_DIR / "index.html").read_text(encoding="utf-8")
    css = (TEMPLATE_DIR / "index.css").read_text(encoding="utf-8")
    remote_js = (TEMPLATE_DIR / "remote.js").read_text(encoding="utf-8")  # TV remote + ?tv=1 (issue #63)
    footer = f"<footer>{esc(credit)}</footer>" if credit else ""
    visible = html.unescape(re.sub(r"<[^>]+>", " ", sections + nav))
    shown_text = visible + eyebrow + heading + summary + credit + template + string.printable
    values = {
        "TITLE": esc(title),
        "DESCRIPTION": esc(f"{heading}: {summary}"),
        "GENERATOR": generator,
        "EYEBROW": esc(eyebrow),
        "HEADING": esc(heading),
        "SUMMARY": esc(summary),
        "CSS": font_faces(shown_text) + "\n" + css,
        "NAV": nav,
        "SECTIONS": sections,
        "CREDIT": footer,
        "JS": remote_js,
    }
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: values[m.group(1)], template)


def build_index(folder: Path, title: str = "Quizzes", credit: str = "") -> str:
    """The home page: a card per group of two or more quizzes, then the one-off quizzes."""
    entries = read_entries(folder)
    groups = groups_of(entries)
    collections = [g for g in groups if len(g.entries) > 1]
    singles = one_offs(entries, groups)

    sections = []
    if collections:
        sections.append(_section("Quiz collections", _count(len(collections), "collection"),
                                 [_group_card(g) for g in collections]))
    if singles:
        # A one-off from a named group shows its group name, as its subtitle would.
        cards = [_quiz_card(e) if e.group is None else
                 _quiz_card(Entry(e.id, e.file, e.title, e.group, " · ".join(filter(None, [e.group, e.detail])),
                                  e.questions, e.seconds))
                 for e in singles]
        sections.append(_section(NO_GROUP if collections else "Quizzes",
                                 _count(len(singles), "quiz", "quizzes"), cards))
    if not entries:
        sections.append('  <p class="empty muted">No quizzes yet.</p>')

    n = len(entries)
    summary = _count(n, "quiz", "quizzes") + (
        f" in {_count(len(collections), 'collection')}" if collections else "") + ". Pick one to play."
    if collections and singles:
        summary = (f"{_count(n, 'quiz', 'quizzes')}: {_count(len(collections), 'collection')} "
                   f"and {_count(len(singles), 'single quiz', 'single quizzes')}. Pick one to play.")
    return _page(title=title, generator=GENERATOR_HOME, eyebrow="Quiz time", heading=title,
                 summary=summary, sections="\n".join(sections), nav="", credit=credit)


def build_group_page(group: Group, site_name: str = "Quizzes", credit: str = "") -> str:
    """One group's page: its quizzes, and a link back to the home page."""
    nav = f'  <nav class="nav"><a href="{HOME_PAGE}">&larr; All {esc(site_name)} quizzes</a></nav>'
    summary = (f"{_count(len(group.entries), 'quiz', 'quizzes')} · "
               f"{_count(group.questions, 'question')}. Pick one to play.")
    sections = _section("Quizzes", _count(len(group.entries), "quiz", "quizzes"),
                        [_quiz_card(e) for e in group.entries])
    return _page(title=f"{group.name} | {site_name}", generator=GENERATOR_GROUP, eyebrow=site_name,
                 heading=group.name, summary=summary, sections=sections, nav=nav, credit=credit)


def _made_by_us(path: Path, generator: str) -> bool:
    try:
        return f'<meta name="generator" content="{generator}">' in path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def write_site(folder: Path | None = None, title: str | None = None,
               credit: str | None = None) -> tuple[Path, list[Path]]:
    """Write the home page and the group pages into `folder` (default: the site folder),
    and delete group pages left over from groups that are gone. Returns (home, group pages)."""
    folder = Path(folder) if folder else site_dir()
    folder.mkdir(parents=True, exist_ok=True)
    title = site_title() if title is None else title
    credit = library_credit() if credit is None else credit

    groups = groups_of(read_entries(folder))
    pages = []
    for g in groups:
        out = folder / g.file
        if out.exists() and not _made_by_us(out, GENERATOR_GROUP) and not is_valid_id(out.stem):
            print(f"Not writing {out.name}: a file of that name is already there and wasn't made by this script")
            continue
        write_if_changed(out, build_group_page(g, title, credit))
        pages.append(out)
    for old in folder.glob("*.html"):
        if old not in pages and _made_by_us(old, GENERATOR_GROUP):
            old.unlink()
            print(f"Removed {old.name}: its group has no quizzes any more")

    home = folder / INDEX_NAME
    write_if_changed(home, build_index(folder, title, credit))
    return home, pages


def write_index(folder: Path | None = None, title: str | None = None, credit: str | None = None) -> Path:
    """Write the home page and group pages; returns the home page's path."""
    return write_site(folder, title, credit)[0]


def report(home: Path, pages: list[Path]) -> str:
    return (f"Home page: {show(home)} ({len(read_entries(home.parent))} quizzes)"
            + "".join(f"\nGroup page: {show(p)}" for p in pages))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Make the site's home page and a page per quiz group.")
    parser.add_argument("--out", type=Path, help="the folder of quiz pages (default: library/site/, or QUIZ_SITE)")
    args = parser.parse_args(argv)
    print(report(*write_site(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
