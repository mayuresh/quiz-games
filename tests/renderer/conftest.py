"""Shared fixtures: one local server and one headless browser for all renderer tests."""

import json

import pytest
from playwright.sync_api import sync_playwright

from content.validate import validate_file
from renderer.server import ROOT, page_url, start_server

# Tests use their own fixed quiz, never real content, so real quizzes can be
# edited or deleted freely. The tests rely on it having 10 questions.
SAMPLE_QUIZ = ROOT / "tests" / "fixtures" / "sample-quiz.json"
VIEWPORTS = {"horizontal": (1920, 1080), "vertical": (1080, 1920)}


@pytest.fixture(scope="session")
def base_url():
    httpd, url = start_server()
    yield url
    httpd.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(scope="session")
def sample_quiz():
    assert validate_file(SAMPLE_QUIZ) == [], "the test fixture quiz itself must be valid"
    quiz = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    assert len(quiz["questions"]) == 10, "renderer tests assume a 10-question fixture"
    return quiz


@pytest.fixture
def open_page(browser, base_url):
    """open_page(orientation) -> a page showing the sample quiz, ready to render."""
    pages = []

    def _open(orientation="horizontal", quiz_path=SAMPLE_QUIZ):
        w, h = VIEWPORTS[orientation]
        page = browser.new_page(viewport={"width": w, "height": h})
        pages.append(page)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(page_url(base_url, quiz_path, orientation))
        page.evaluate("Quiz.whenReady()")
        assert errors == [], f"JavaScript errors on the page: {errors}"
        return page

    yield _open
    for p in pages:
        p.close()
