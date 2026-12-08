"""The renderer works with any library: no logo, a library outside the project, images beside a quiz."""

import json
import shutil
import urllib.request

import pytest

from renderer.server import ROOT, page_url, start_server, url_path

SAMPLE_QUIZ = ROOT / "tests" / "fixtures" / "sample-quiz.json"


def open_quiz(browser, url):
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.evaluate("Quiz.whenReady()")
    assert errors == [], errors
    return page


def test_without_a_logo_the_page_shows_none(browser, base_url):
    page = open_quiz(browser, page_url(base_url, SAMPLE_QUIZ, "horizontal", logo=None))
    shown = page.evaluate("Array.from(document.querySelectorAll('.brand-logo')).map(i => getComputedStyle(i).display)")
    assert shown == ["none", "none", "none"]
    page.evaluate("Quiz.renderFrame(1.5)")  # drawing frames still works
    page.close()


def test_library_outside_the_project_is_served_with_images_beside_the_quiz(browser, tmp_path):
    folder = tmp_path / "quizzes" / "AAA-0001"
    folder.mkdir(parents=True)
    quiz = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    quiz["questions"][0]["image"] = "pic.png"  # relative to quiz.json
    (folder / "quiz.json").write_text(json.dumps(quiz), encoding="utf-8")
    shutil.copy(ROOT / "tests" / "fixtures" / "library" / "brand" / "logo.png", folder / "pic.png")

    httpd, base = start_server(library=tmp_path)
    try:
        page = open_quiz(browser, page_url(base, folder / "quiz.json", "horizontal", library=tmp_path))
        src = page.evaluate("Quiz.renderFrame(Quiz.timeline.questions[0].start + 1) || document.getElementById('q-image').src")
        assert src.endswith("/library/quizzes/AAA-0001/pic.png")
        assert page.evaluate("document.getElementById('q-image').naturalWidth") > 0
        page.close()
        # ".." cannot climb out of the library
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{base}/library/../../{tmp_path.name}/quizzes/AAA-0001/quiz.json")
    finally:
        httpd.shutdown()


def test_a_quiz_outside_library_and_project_is_refused(tmp_path):
    with pytest.raises(ValueError, match="must be inside"):
        url_path(tmp_path / "elsewhere.json", library=tmp_path / "library")
