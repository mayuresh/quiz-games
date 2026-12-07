"""Tests for the browser preview: renderer/web/preview.js and renderer/preview.py (issue #11)."""

import json

from renderer.preview import main as preview_main
from renderer.server import ROOT, page_url

SAMPLE_QUIZ = ROOT / "tests" / "fixtures" / "sample-quiz.json"


def open_preview(browser, base_url, orientation="horizontal"):
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(page_url(base_url, SAMPLE_QUIZ, orientation, preview=True))
    page.evaluate("Quiz.whenReady()")
    page.wait_for_function("document.getElementById('pv-time').textContent.endsWith('2:26.0')")
    assert errors == []
    return page


def test_preview_bar_only_appears_in_preview_mode(browser, base_url):
    page = browser.new_page()
    page.goto(page_url(base_url, SAMPLE_QUIZ, "horizontal"))
    page.evaluate("Quiz.whenReady()")
    assert not page.is_visible("#preview-bar")
    page.close()

    page = open_preview(browser, base_url)
    assert page.is_visible("#preview-bar")
    page.close()


def test_preview_scales_the_frame_to_fit_the_window(browser, base_url):
    page = open_preview(browser, base_url, "vertical")
    box = page.evaluate("(() => { const r = document.getElementById('stage').getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; })()")
    left, top, width, height = box
    bar_height = page.evaluate("document.getElementById('preview-bar').offsetHeight")
    assert top >= 0 and left >= 0
    assert top + height <= 800 - bar_height + 1
    assert abs(width / height - 1080 / 1920) < 0.01
    page.close()


def test_preview_scene_buttons_and_keys(browser, base_url):
    page = open_preview(browser, base_url)
    time_label = lambda: page.text_content("#pv-time")  # noqa: E731

    page.click("#pv-next")
    assert time_label().startswith("0:03.0")  # question 1
    page.click("#pv-next")
    assert time_label().startswith("0:17.0")  # question 2
    page.click("#pv-prev")
    assert time_label().startswith("0:03.0")
    page.keyboard.press("ArrowRight")
    assert time_label().startswith("0:04.0")
    page.keyboard.press("End")
    assert time_label().startswith("2:26.0")
    page.close()


def test_preview_plays_in_real_time(browser, base_url):
    page = open_preview(browser, base_url)
    page.keyboard.press("Space")
    page.wait_for_timeout(600)
    page.keyboard.press("Space")
    shown = float(page.input_value("#pv-scrub"))
    assert 0.3 < shown < 2.0
    page.close()


def test_preview_script_requires_a_quiz(capsys):
    import pytest

    with pytest.raises(SystemExit) as exit_info:
        preview_main([])
    assert exit_info.value.code == 2  # argparse usage error
    assert "quiz" in capsys.readouterr().err


def test_preview_script_reports_unknown_quiz_id(capsys):
    assert preview_main(["ZZZ-9999"]) == 1
    assert "No quiz with ID ZZZ-9999" in capsys.readouterr().out


def test_preview_script_refuses_an_invalid_quiz(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"id": "TST-0001", "title": "x", "questions": []}), encoding="utf-8")
    assert preview_main([str(bad)]) == 1
    assert "not a valid quiz" in capsys.readouterr().out
