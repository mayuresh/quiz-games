"""The site's own pages (renderer/site_index.py): the home page (#44) and a page per quiz
group (#48), all made from the quiz pages in the folder and rebuilt with them."""

import json
import re

import pytest

from content.library import site_title
from renderer.grouping import group_file, split_subtitle
from renderer.html_quiz import main as build_pages, page_data, write_if_changed, write_page
from renderer.site_index import build_index, groups_of, one_offs, read_entries, write_index, write_site
from tests.renderer.conftest import SAMPLE_QUIZ


@pytest.mark.parametrize("subtitle, expected", [
    ("NCERT Class 12 Chemistry · Unit 9", ("NCERT Class 12 Chemistry", "Unit 9")),
    ("Physics – Chapter 2", ("Physics", "Chapter 2")),
    ("Just a subtitle", ("Just a subtitle", "")),
    (None, (None, "")),
    ("   ", (None, "")),
])
def test_group_comes_from_the_subtitle(subtitle, expected):
    assert split_subtitle(subtitle) == expected


@pytest.mark.parametrize("group, file", [
    ("NCERT Class 12 Chemistry", "ncert-class-12-chemistry.html"),
    ("  Maths & Science: Part 1 ", "maths-science-part-1.html"),
    ("Index", "index-quizzes.html"),  # never the home page
    ("!!!", "group.html"),
    ("हिंदी फ़िल्में", "हिंदी-फ़िल्में.html"),
])
def test_group_page_names(group, file):
    assert group_file(group) == file


def _make_site(tmp_path, quizzes, logo=None):
    base = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    for quiz_id, title, subtitle in quizzes:
        quiz = dict(base, id=quiz_id, title=title)
        quiz.pop("subtitle", None)
        if subtitle:
            quiz["subtitle"] = subtitle
        path = src / f"{quiz_id}.json"
        path.write_text(json.dumps(quiz), encoding="utf-8")
        write_page(path, tmp_path / "site", logo)
    return tmp_path / "site"


@pytest.fixture
def site(tmp_path):
    """Chemistry units 10 and 9 (a collection), physics chapter 1 alone, and a quiz without subtitle."""
    folder = _make_site(tmp_path, [
        ("TST-0001", "Biomolecules", "NCERT Chemistry · Unit 10"),
        ("TST-0002", "Charges", "NCERT Physics · Chapter 1"),
        ("TST-0003", "Amines", "NCERT Chemistry · Unit 9"),
        ("TST-0004", "Films & <Songs>", None),
    ])
    (folder / "notes.html").write_text("<p>not a quiz page</p>", encoding="utf-8")
    return folder


def test_groups_and_one_offs(site):
    entries = read_entries(site)
    groups = groups_of(entries)
    assert [g.name for g in groups] == ["NCERT Chemistry", "NCERT Physics"]
    # Unit 9 before Unit 10 (numbers in number order), whatever the IDs.
    assert [e.id for e in groups[0].entries] == ["TST-0003", "TST-0001"]
    assert groups[0].questions == 20
    # Alone in its group, or no group at all: linked straight from the home page.
    assert [e.id for e in one_offs(entries, groups)] == ["TST-0002", "TST-0004"]


def test_home_page_links_collections_and_one_offs(site, browser):
    home = write_index(site, title="My Quizzes", credit="Made by me.")
    text = home.read_text(encoding="utf-8")
    links = re.findall(r'href="([^"]+)"', text)
    assert links == ["ncert-chemistry.html", "TST-0002.html", "TST-0004.html"]
    assert "TST-0001.html" not in text  # reached through the chemistry page
    assert "notes.html" not in text
    assert "Films &amp; &lt;Songs&gt;" in text  # quiz text is escaped
    assert "{{" not in text

    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(home.as_uri())
    assert page.inner_text("h1") == "My Quizzes"
    assert page.locator(".group h2").all_inner_texts() == ["Quiz collections", "More quizzes"]
    # (text_content: inner_text would give the card's CSS capitals)
    assert "NCERT Physics · Chapter 1" in page.text_content("a[href='TST-0002.html']")
    assert page.inner_text("footer") == "Made by me."

    page.click("text=NCERT Chemistry")
    assert page.url.endswith("ncert-chemistry.html")
    assert page.inner_text("h1") == "NCERT Chemistry"
    assert page.locator(".card").all_inner_texts()[0].startswith("UNIT 9")
    page.click("text=Amines")
    assert page.url.endswith("TST-0003.html")
    page.go_back()
    page.click("text=All My Quizzes quizzes")
    assert page.url.endswith("index.html")
    assert errors == []
    page.close()


def test_every_named_group_gets_a_page_and_old_ones_are_removed(site):
    home, pages = write_site(site, title="Q", credit="")
    assert sorted(p.name for p in pages) == ["ncert-chemistry.html", "ncert-physics.html"]
    # The physics quiz goes away: its group page goes too, but nobody else's files do.
    (site / "TST-0002.html").unlink()
    (site / "my-own-page.html").write_text("<p>keep me</p>", encoding="utf-8")
    home, pages = write_site(site, title="Q", credit="")
    assert [p.name for p in pages] == ["ncert-chemistry.html"]
    assert not (site / "ncert-physics.html").exists()
    assert (site / "my-own-page.html").exists() and (site / "notes.html").exists()


def test_a_file_with_the_group_page_name_is_not_overwritten(tmp_path, capsys):
    folder = _make_site(tmp_path, [("TST-0001", "A", "Mine · 1")])
    (folder / "mine.html").write_text("<p>hand made</p>", encoding="utf-8")
    write_site(folder, title="Q", credit="")
    assert (folder / "mine.html").read_text(encoding="utf-8") == "<p>hand made</p>"
    assert "Not writing mine.html" in capsys.readouterr().out


def test_quiz_page_links_to_its_group_or_home():
    quiz = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    quiz["subtitle"] = "NCERT Class 12 Chemistry · Unit 9"
    assert page_data(quiz, SAMPLE_QUIZ.parent)["more"] == {
        "label": "More NCERT Class 12 Chemistry quizzes", "href": "ncert-class-12-chemistry.html"}
    quiz.pop("subtitle")
    assert page_data(quiz, SAMPLE_QUIZ.parent)["more"] == {"label": "More quizzes", "href": "index.html"}


def test_score_screen_button_goes_to_the_group_page(site, browser):
    write_site(site, title="Q", credit="")
    page = browser.new_page()
    page.goto((site / "TST-0003.html").as_uri())
    page.click("#start-btn")
    for _ in range(10):
        page.keyboard.press("1")
        page.click("#next-btn")
    assert page.inner_text("#more-link") == "More NCERT Chemistry quizzes"
    page.click("#more-link")
    assert page.url.endswith("ncert-chemistry.html")
    page.close()


def test_empty_folder(tmp_path):
    assert "No quizzes yet." in build_index(tmp_path)


def test_building_pages_refreshes_the_site(tmp_path):
    assert build_pages([str(SAMPLE_QUIZ), "--out", str(tmp_path)]) == 0
    assert 'href="TST-0001.html"' in (tmp_path / "index.html").read_text(encoding="utf-8")


def test_unchanged_files_are_left_alone_even_with_windows_line_endings(tmp_path):
    # git on Windows checks files out with CRLF; rewriting them would show as a change.
    path = tmp_path / "page.html"
    path.write_bytes(b"one\r\ntwo\r\n")
    assert write_if_changed(path, "one\ntwo\n") is False
    assert path.read_bytes() == b"one\r\ntwo\r\n"
    assert write_if_changed(path, "one\nthree\n") is True
    assert path.read_bytes() == b"one\nthree\n"


def test_site_title_from_brand(tmp_path):
    assert site_title(tmp_path) == "Quizzes"
    (tmp_path / "brand").mkdir()
    (tmp_path / "brand" / "brand.json").write_text('{"siteTitle": "Fun Facts"}', encoding="utf-8")
    assert site_title(tmp_path) == "Fun Facts"


# ----- TV remote and TV mode (issue #63) ------------------------------------------------------

def test_list_pages_work_with_a_tv_remote(site, browser):
    home = write_index(site, title="My Quizzes")
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    # Without ?tv=1: links unchanged, arrows still move between cards.
    page.goto(home.as_uri())
    assert page.get_attribute("a.card", "href") == "ncert-chemistry.html"
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement.getAttribute('href')") == "ncert-chemistry.html"

    # With ?tv=1: TV layout, focus starts on the first card, links keep TV mode.
    page.goto(home.as_uri() + "?tv=1")
    assert page.evaluate("document.documentElement.classList.contains('tv')")
    assert page.evaluate("document.activeElement.getAttribute('href')") == "ncert-chemistry.html?tv=1"
    hrefs = page.eval_on_selector_all("a.card", "els => els.map(a => a.getAttribute('href'))")
    assert hrefs == ["ncert-chemistry.html?tv=1", "TST-0002.html?tv=1", "TST-0004.html?tv=1"]
    page.keyboard.press("ArrowDown")  # collections row -> the more-quizzes row
    assert page.evaluate("document.activeElement.getAttribute('href')") == "TST-0002.html?tv=1"
    page.keyboard.press("ArrowRight")
    assert page.evaluate("document.activeElement.getAttribute('href')") == "TST-0004.html?tv=1"
    page.keyboard.press("ArrowUp")
    assert page.evaluate("document.activeElement.getAttribute('href')") == "ncert-chemistry.html?tv=1"

    page.keyboard.press("Enter")  # OK opens the group page, still in TV mode
    page.wait_for_url("**/ncert-chemistry.html?tv=1")
    assert page.evaluate("document.documentElement.classList.contains('tv')")
    page.keyboard.press("Enter")  # first quiz in the group (Unit 9)
    page.wait_for_url("**/TST-0003.html?tv=1")
    assert page.evaluate("document.documentElement.classList.contains('tv')")
    assert errors == []
    page.close()
