"""The site's home page (renderer/site_index.py, issue #44): every quiz page in the folder,
grouped by subtitle, rebuilt whenever quiz pages are built."""

import json
import re

import pytest

from content.library import site_title
from renderer.html_quiz import main as build_pages, write_if_changed, write_page
from renderer.site_index import NO_GROUP, build_index, grouped, read_entries, split_subtitle, write_index
from tests.renderer.conftest import SAMPLE_QUIZ


@pytest.mark.parametrize("subtitle, expected", [
    ("NCERT Class 12 Chemistry · Unit 9", ("NCERT Class 12 Chemistry", "Unit 9")),
    ("Physics – Chapter 2", ("Physics", "Chapter 2")),
    ("Just a subtitle", ("Just a subtitle", "")),
    (None, (NO_GROUP, "")),
    ("   ", (NO_GROUP, "")),
])
def test_group_comes_from_the_subtitle(subtitle, expected):
    assert split_subtitle(subtitle) == expected


@pytest.fixture
def site(tmp_path):
    """A folder of pages: chemistry units 10 and 9, a physics chapter, and one without subtitle."""
    base = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    quizzes = [
        ("TST-0001", "Biomolecules", "NCERT Chemistry · Unit 10"),
        ("TST-0002", "Charges", "NCERT Physics · Chapter 1"),
        ("TST-0003", "Amines", "NCERT Chemistry · Unit 9"),
        ("TST-0004", "Films & <Songs>", None),
    ]
    src = tmp_path / "src"
    src.mkdir()
    for quiz_id, title, subtitle in quizzes:
        quiz = dict(base, id=quiz_id, title=title)
        if subtitle:
            quiz["subtitle"] = subtitle
        path = src / f"{quiz_id}.json"
        path.write_text(json.dumps(quiz), encoding="utf-8")
        write_page(path, tmp_path / "site")
    (tmp_path / "site" / "notes.html").write_text("<p>not a quiz page</p>", encoding="utf-8")
    return tmp_path / "site"


def test_groups_and_order(site):
    groups = grouped(read_entries(site))
    assert [name for name, _ in groups] == ["NCERT Chemistry", "NCERT Physics", NO_GROUP]
    # Unit 9 before Unit 10 (numbers in number order), whatever the IDs.
    assert [e.detail for e in groups[0][1]] == ["Unit 9", "Unit 10"]
    assert [e.id for e in groups[0][1]] == ["TST-0003", "TST-0001"]


def test_index_page_links_every_quiz(site, browser):
    out = write_index(site, title="My Quizzes", credit="Made by me.")
    assert out.name == "index.html"
    text = out.read_text(encoding="utf-8")
    assert sorted(re.findall(r'href="([^"]+)"', text)) == [f"TST-000{i}.html" for i in range(1, 5)]
    assert "notes.html" not in text
    assert "Films &amp; &lt;Songs&gt;" in text  # quiz text is escaped
    assert "{{" not in text

    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(out.as_uri())
    assert page.locator(".group h2").all_inner_texts() == ["NCERT Chemistry", "NCERT Physics", NO_GROUP]
    assert page.inner_text("h1") == "My Quizzes"
    assert "4 quizzes in 3 groups" in page.inner_text(".hero")
    assert page.inner_text("footer") == "Made by me."
    page.click("text=Amines")
    assert page.url.endswith("TST-0003.html")
    assert errors == []
    page.close()


def test_logo_only_when_present(site, browser):
    write_index(site, credit="")
    page = browser.new_page()
    page.goto((site / "index.html").as_uri())
    page.wait_for_load_state("load")
    assert page.is_hidden(".logo")  # write_page was given no logo, so there is no logo.png
    assert page.locator("footer").count() == 0
    page.close()


def test_empty_folder(tmp_path):
    assert "No quizzes yet." in build_index(tmp_path)


def test_building_pages_refreshes_the_index(tmp_path):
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
