"""The standalone HTML quiz page (renderer/html_quiz.py, issue #42).

Pages are built from the 10-question test fixture and opened from file://, exactly
as someone double-clicking the file would. Playwright's fake clock drives the
countdown so the timeout tests don't have to wait.
"""

import json
import os
import re
from pathlib import Path

import pytest

from content.library import credit, logo_path, site_dir
from renderer import html_quiz
from renderer.html_quiz import PageError, build_page, main, write_page
from tests.renderer.conftest import SAMPLE_QUIZ

COUNTDOWN_MS = 10_000  # the fixture's countdownSeconds
CREDIT = "Created by Test Quizzes. All rights reserved."


@pytest.fixture(scope="module")
def page_file(tmp_path_factory):
    return write_page(SAMPLE_QUIZ, tmp_path_factory.mktemp("page"), logo_path(), CREDIT)


@pytest.fixture
def quiz_page(browser, page_file):
    """quiz_page(width, height) -> the built page, opened from disk, with a fake clock."""
    pages = []

    def _open(width=1280, height=800, file=None, query=""):
        page = browser.new_page(viewport={"width": width, "height": height})
        pages.append(page)
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.clock.install()
        page.goto((file or page_file).as_uri() + query)
        return page

    yield _open
    for p in pages:
        p.close()


def click_answer(page, original_index):
    page.click(f".choice[data-index='{original_index}']")


def correct_index(page, i):
    return page.evaluate("i => QuizPage.data.questions[i].correctIndex", i)


# ----- the file itself ---------------------------------------------------------------------

def test_page_is_one_self_contained_file(page_file):
    text = page_file.read_text(encoding="utf-8")
    assert page_file.name == "TST-0001.html"
    assert "{{" not in text, "a template placeholder was left in the page"
    # Nothing is loaded from another file or the internet; links to sources are fine.
    assert not re.search(r"<script[^>]+src=", text)
    assert not re.search(r"<link[^>]+stylesheet", text)
    assert not re.search(r"url\((?!\"?data:)", text), "CSS must only use embedded data: URLs"
    assert text.count("data:font/woff;base64,") >= 1
    # The logo is a separate file beside the page, shared by every page in the folder.
    assert "data:image/png" not in text
    assert (page_file.parent / "logo.png").read_bytes() == logo_path().read_bytes()


def test_fonts_are_cut_down_to_the_quiz_letters(page_file):
    # The two full fonts are about 2.8 MB; the page should be far smaller.
    assert page_file.stat().st_size < 250_000


def test_fonts_are_compressed_woff(page_file):
    import base64
    data = re.search(r"data:font/woff;base64,([A-Za-z0-9+/=]+)", page_file.read_text(encoding="utf-8"))
    assert base64.b64decode(data.group(1))[:4] == b"wOFF"


def test_same_quiz_gives_the_same_page_every_time(monkeypatch):
    # Pages are kept in git: a rebuild must not change anything when the quiz hasn't,
    # even when it happens later (fontTools would otherwise stamp the time into the font).
    from fontTools.ttLib.tables import _h_e_a_d
    first = build_page(SAMPLE_QUIZ, credit=CREDIT)
    monkeypatch.setattr(_h_e_a_d, "timestampNow", lambda: 4_000_000_000)
    assert build_page(SAMPLE_QUIZ, credit=CREDIT) == first


def test_fallback_font_only_when_the_quiz_needs_it(tmp_path):
    quiz = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    plain = tmp_path / "plain.json"
    plain.write_text(json.dumps(quiz), encoding="utf-8")
    assert build_page(plain).count("data:font/woff") == 1  # Montserrat only

    quiz["questions"][0]["question"] = "What does the Greek letter α stand for here?"
    greek = tmp_path / "greek.json"
    greek.write_text(json.dumps(quiz), encoding="utf-8")
    assert build_page(greek).count("data:font/woff") == 2  # plus Noto Sans for the alpha


def test_quiz_text_cannot_break_out_of_the_page(tmp_path, browser):
    quiz = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    nasty = "Is </script><b>{{CSS}}</b> & \"quoted\" text safe?"
    quiz["questions"][0]["question"] = nasty
    quiz["title"] = "Fish & <Chips>"
    path = tmp_path / "nasty.json"
    path.write_text(json.dumps(quiz), encoding="utf-8")
    out = write_page(path, tmp_path)
    assert "<title>Fish &amp; &lt;Chips&gt; | Quiz</title>" in out.read_text(encoding="utf-8")

    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(out.as_uri())
    page.click("#start-btn")
    assert page.inner_text("#q-text") == nasty
    assert errors == []
    page.close()


def test_invalid_quiz_is_refused(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"id": "TST-0001", "title": "x", "questions": []}', encoding="utf-8")
    with pytest.raises(PageError, match="not a valid quiz"):
        build_page(bad)


def test_local_image_is_put_inside_the_page(tmp_path):
    quiz = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    quiz["questions"][0]["image"] = "pic.png"
    (tmp_path / "pic.png").write_bytes(logo_path().read_bytes())
    data = html_quiz.page_data(quiz, tmp_path, with_logo=False)
    assert data["questions"][0]["image"].startswith("data:image/png;base64,")
    assert "logo" not in data
    quiz["questions"][0]["image"] = "missing.png"
    with pytest.raises(PageError, match="Image not found"):
        html_quiz.page_data(quiz, tmp_path)


def test_citation_and_attribution_show_as_plain_text(tmp_path, quiz_page):
    # Material with no web link (issue #57): the answer's citation is shown as text, not a link,
    # and the material's credit is on the start screen.
    quiz = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    quiz["attribution"] = "Based on Example Course slides (CC BY-NC-ND)."
    for i, q in enumerate(quiz["questions"]):
        del q["source"]
        q["citation"] = f"Module 1, slide {i + 3}"
    path = tmp_path / quiz["id"] / "quiz.json"  # a quiz lives in a folder named after its ID
    path.parent.mkdir()
    path.write_text(json.dumps(quiz), encoding="utf-8")
    page = quiz_page(file=write_page(path, tmp_path / "site", None, CREDIT))
    assert page.inner_text("#start-attribution") == quiz["attribution"]
    page.click("#start-btn")
    click_answer(page, correct_index(page, 0))
    assert page.is_hidden("#source")
    assert page.inner_text("#citation") == "Source: Module 1, slide 3"
    for i in range(10):
        if i:
            click_answer(page, correct_index(page, i))
        page.click("#next-btn")
    page.click("#review-btn")
    assert page.locator(".r-item a.r-note").count() == 0
    assert page.locator(".r-item p.r-note").first.inner_text() == "Source: Module 1, slide 3"
    assert page.errors == []


def test_command_line(tmp_path, capsys):
    assert main([str(SAMPLE_QUIZ), "--out", str(tmp_path), "--no-logo"]) == 0
    assert (tmp_path / "TST-0001.html").exists()
    assert not (tmp_path / "logo.png").exists()
    assert '"logo"' not in (tmp_path / "TST-0001.html").read_text(encoding="utf-8")
    assert main(["ZZZ-9999", "--out", str(tmp_path)]) == 1
    assert "No quiz with ID ZZZ-9999" in capsys.readouterr().out


def test_pages_go_to_the_site_folder_which_can_be_moved(tmp_path, monkeypatch):
    monkeypatch.delenv("QUIZ_SITE", raising=False)
    assert site_dir() == Path(os.environ["QUIZ_LIBRARY"]).resolve() / "site"
    monkeypatch.setenv("QUIZ_SITE", str(tmp_path / "my-pages"))
    assert site_dir() == tmp_path / "my-pages"
    assert main([str(SAMPLE_QUIZ)]) == 0
    assert (tmp_path / "my-pages" / "TST-0001.html").exists()
    assert (tmp_path / "my-pages" / "logo.png").exists()


def test_credit_comes_from_the_library_brand(tmp_path):
    assert credit(tmp_path) == ""  # no brand.json: no credit line
    (tmp_path / "brand").mkdir()
    (tmp_path / "brand" / "brand.json").write_text('{"credit": " Made by Me. "}', encoding="utf-8")
    assert credit(tmp_path) == "Made by Me."


# ----- playing it ----------------------------------------------------------------------------

def test_start_screen(quiz_page, sample_quiz):
    page = quiz_page()
    assert page.inner_text("#start-title") == sample_quiz["title"]
    assert "10 questions" in page.inner_text("#start-info")
    page.wait_for_selector("#start .brand-logo", state="visible")  # logo.png beside the page
    assert page.is_hidden("#question")
    assert page.inner_text("#credit") == CREDIT


def test_missing_logo_is_simply_left_out_and_credit_still_shows(quiz_page, page_file, tmp_path):
    lone = tmp_path / page_file.name
    lone.write_bytes(page_file.read_bytes())  # no logo.png in this folder
    page = quiz_page(file=lone)
    page.wait_for_load_state("load")
    assert page.is_hidden("#start .brand-logo")
    assert page.inner_text("#credit") == CREDIT
    page.click("#start-btn")
    page.click(f".choice[data-index='{correct_index(page, 0)}']")
    assert page.errors == []


def test_right_answer_turns_yellow_and_scores(quiz_page):
    page = quiz_page()
    page.click("#start-btn")
    right = correct_index(page, 0)
    click_answer(page, right)
    assert "correct" in page.get_attribute(f".choice[data-index='{right}']", "class")
    assert page.inner_text("#verdict") == "Correct!"
    assert page.evaluate("QuizPage.score()") == 1
    assert page.get_attribute("#source", "href").startswith("https://")
    assert page.is_disabled(".choice")


def test_wrong_answer_is_red_and_shows_the_right_one(quiz_page):
    page = quiz_page()
    page.click("#start-btn")
    right = correct_index(page, 0)
    wrong = (right + 1) % 4
    click_answer(page, wrong)
    assert "wrong" in page.get_attribute(f".choice[data-index='{wrong}']", "class")
    assert "correct" in page.get_attribute(f".choice[data-index='{right}']", "class")
    assert page.inner_text("#verdict") == "Not quite"
    assert page.evaluate("QuizPage.score()") == 0


def test_web_countdown_is_the_site_setting_not_the_quiz_setting(tmp_path):
    # Issue #65: every web page gives WEB_COUNTDOWN seconds; the quiz's own countdownSeconds
    # (5 s for the NCERT sets) is for the video only.
    quiz = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    quiz.setdefault("settings", {})["countdownSeconds"] = 5
    assert html_quiz.page_data(quiz, tmp_path)["countdownSeconds"] == html_quiz.WEB_COUNTDOWN == 10


def test_countdown_can_be_changed_in_the_page_address(quiz_page):
    page = quiz_page(query="?countdown=20")
    assert "20 seconds each" in page.inner_text("#start-info")
    page.click("#start-btn")
    page.clock.run_for(19_000)
    assert page.is_hidden("#after"), "still answering at 19 s of a 20 s countdown"
    page.clock.run_for(1500)
    assert page.inner_text("#verdict") == "Time's up!"


@pytest.mark.parametrize("value", ["2", "61", "abc", "7.5", ""])
def test_a_bad_countdown_in_the_address_is_ignored(quiz_page, value):
    page = quiz_page(query=f"?countdown={value}")
    assert "10 seconds each" in page.inner_text("#start-info")
    assert page.errors == []


def test_running_out_of_time_counts_as_wrong(quiz_page):
    page = quiz_page()
    page.click("#start-btn")
    page.clock.run_for(COUNTDOWN_MS - 1500)
    assert page.is_hidden("#after"), "still answering before the countdown ends"
    assert page.inner_text("#timer-num") == "2"
    page.clock.run_for(2000)
    assert page.inner_text("#verdict") == "Time's up!"
    assert page.evaluate("QuizPage.state.answers[0]") == -1
    right = correct_index(page, 0)
    assert "correct" in page.get_attribute(f".choice[data-index='{right}']", "class")
    click_answer_was_blocked = page.evaluate("document.querySelector('.choice').disabled")
    assert click_answer_was_blocked


def test_full_quiz_score_and_review(quiz_page):
    page = quiz_page()
    page.click("#start-btn")
    for i in range(10):
        right = correct_index(page, i)
        click_answer(page, right if i < 7 else (right + 1) % 4)  # 7 right, 3 wrong
        page.click("#next-btn")
    assert page.is_visible("#end")
    assert page.inner_text("#final-score").replace("\n", "") == "7 / 10"
    assert "70% correct" in page.inner_text("#final-percent")

    page.click("#review-btn")
    assert page.locator(".r-item").count() == 10
    assert page.locator(".r-tag.good").count() == 7
    assert page.locator(".r-choices li.wrong").count() == 3
    assert page.locator(".r-choices li.correct").count() == 10

    page.click("#review-again-btn")
    assert page.is_visible("#question")
    assert page.evaluate("QuizPage.score()") == 0
    assert page.evaluate("QuizPage.state.answers.length") == 0
    assert page.errors == []


def test_keyboard_answers_and_moves_on(quiz_page):
    page = quiz_page()
    page.click("#start-btn")
    order = page.evaluate("QuizPage.state.order[0]")
    page.keyboard.press("b")
    assert page.evaluate("QuizPage.state.answers[0]") == order[1]
    page.keyboard.press("Enter")
    assert page.evaluate("QuizPage.state.index") == 1


def test_choices_are_shuffled_but_questions_keep_their_order(quiz_page, sample_quiz):
    page = quiz_page()
    page.click("#start-btn")
    orders = page.evaluate("QuizPage.state.order")
    assert all(sorted(o) == [0, 1, 2, 3] for o in orders)
    # Ten identity orders by chance: 1 in 24^10.
    assert any(o != [0, 1, 2, 3] for o in orders)
    assert page.inner_text("#q-text") == sample_quiz["questions"][0]["question"]
    labels = page.locator(".choice").all_inner_texts()
    shown = [t.split("\n")[-1] for t in labels]
    assert shown == [sample_quiz["questions"][0]["choices"][k] for k in orders[0]]


def test_countdown_pauses_while_the_tab_is_hidden(quiz_page):
    # Frames stop while a tab is hidden; the next frame's big jump is not counted.
    page = quiz_page()
    page.click("#start-btn")
    page.clock.run_for(1000)
    before = page.evaluate("QuizPage.elapsed")
    page.clock.pause_at(page.evaluate("Date.now()") + 60_000)  # a minute passes with no frames
    page.clock.resume()
    page.clock.run_for(100)
    assert page.evaluate("QuizPage.elapsed") - before < 0.5
    assert page.is_hidden("#after")


def test_mute_button_remembers_the_choice(quiz_page):
    page = quiz_page()
    page.click("#mute-btn")
    assert page.evaluate("QuizPage.muted") is True
    assert page.get_attribute("#mute-btn", "aria-pressed") == "true"
    page.keyboard.press("m")
    assert page.evaluate("QuizPage.muted") is False


@pytest.mark.parametrize("size", [(390, 844), (1920, 1080)])
def test_fits_phone_and_desktop_without_sideways_scrolling(quiz_page, size):
    page = quiz_page(*size)
    page.click("#start-btn")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    mute = page.locator("#mute-btn").bounding_box()
    score = page.locator("#score-now").bounding_box()
    assert mute["y"] + mute["height"] <= score["y"] or mute["x"] >= score["x"] + score["width"]


# ----- TV remote, TV mode and watch mode (issue #63) -----------------------------------------

WATCH_REVEAL_MS = 4_000  # page.js WATCH_REVEAL


def focused_id(page):
    return page.evaluate("document.activeElement && (document.activeElement.id || document.activeElement.dataset.index)")


def test_remote_arrows_pick_an_answer_and_ok_goes_on(quiz_page):
    page = quiz_page()
    page.click("#start-btn")
    order = page.evaluate("QuizPage.state.order[0]")  # shown position -> original index
    page.keyboard.press("Enter")  # nothing focused yet: a stray OK must not answer
    assert page.is_hidden("#after")
    page.keyboard.press("ArrowRight")  # first press: focus lands on choice A
    assert focused_id(page) == str(order[0])
    page.keyboard.press("ArrowRight")  # A -> B (2 x 2 grid)
    assert focused_id(page) == str(order[1])
    page.keyboard.press("ArrowDown")   # B -> D
    assert focused_id(page) == str(order[3])
    page.keyboard.press("ArrowLeft")   # D -> C
    assert focused_id(page) == str(order[2])
    page.keyboard.press("Enter")       # OK answers with the focused choice
    assert page.evaluate("QuizPage.state.answers[0]") == order[2]
    assert focused_id(page) == "next-btn"
    page.keyboard.press("Enter")
    assert page.evaluate("QuizPage.state.index") == 1


def test_ok_presses_the_button_the_remote_is_on(quiz_page):
    # After an answer, Enter normally goes on; if the remote has moved to the sound button,
    # OK must press that instead of skipping the question.
    page = quiz_page()
    page.click("#start-btn")
    page.keyboard.press("a")
    page.focus("#mute-btn")
    page.keyboard.press("Enter")
    assert page.evaluate("QuizPage.muted") is True
    assert page.evaluate("QuizPage.state.index") == 0


def test_start_screen_remote_moves_between_play_and_watch(quiz_page):
    page = quiz_page()
    page.keyboard.press("ArrowDown")
    assert focused_id(page) == "start-btn"
    page.keyboard.press("ArrowRight")
    assert focused_id(page) == "watch-btn"
    page.keyboard.press("ArrowLeft")
    assert focused_id(page) == "start-btn"


def test_tv_mode_from_the_address(quiz_page):
    page = quiz_page(1920, 1080, query="?tv=1")
    assert page.evaluate("document.documentElement.classList.contains('tv')")
    assert focused_id(page) == "start-btn"  # the remote starts on Play
    page.keyboard.press("Enter")
    assert page.is_visible("#question")
    # 10-foot text: much bigger than the same screen without ?tv=1.
    tv_size = page.evaluate("parseFloat(getComputedStyle(document.querySelector('#q-text')).fontSize)")
    plain = quiz_page(1920, 1080)
    plain.click("#start-btn")
    plain_size = plain.evaluate("parseFloat(getComputedStyle(document.querySelector('#q-text')).fontSize)")
    assert tv_size > plain_size * 1.2
    # A TV can't open the source page usefully, so the link is left out.
    page.keyboard.press("a")
    assert page.is_hidden("#source")
    assert page.errors == []


@pytest.mark.parametrize("size", [(1920, 1080), (960, 540)])
def test_tv_question_fits_the_screen_without_scrolling(quiz_page, size):
    page = quiz_page(*size, query="?tv=1")
    page.keyboard.press("Enter")
    page.keyboard.press("a")  # with the answer and Next button showing
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight + 1")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    mute = page.locator("#mute-btn").bounding_box()
    score = page.locator("#score-now").bounding_box()
    assert mute["y"] + mute["height"] <= score["y"] or mute["x"] >= score["x"] + score["width"]


def test_tv_mode_is_kept_on_links_to_other_pages(tmp_path, browser):
    # A quiz in a group: its score screen links to the group page.
    quiz = json.loads(SAMPLE_QUIZ.read_text(encoding="utf-8"))
    quiz["subtitle"] = "NCERT Physics · Chapter 1"
    path = tmp_path / "q.json"
    path.write_text(json.dumps(quiz), encoding="utf-8")
    out = write_page(path, tmp_path / "site", None)
    page = browser.new_page()
    page.goto(out.as_uri() + "?tv=1")
    assert page.get_attribute("#more-link", "href") == "ncert-physics.html?tv=1"
    page.goto(out.as_uri())
    assert page.get_attribute("#more-link", "href") == "ncert-physics.html"
    page.close()


def test_watch_mode_reveals_and_moves_on_by_itself(quiz_page):
    page = quiz_page()
    page.click("#watch-btn")
    assert page.is_visible("#question")
    assert page.inner_text("#score-now").upper() == "WATCHING"
    assert page.is_disabled(".choice")
    page.keyboard.press("1")  # nobody answers while watching
    assert page.is_hidden("#after")
    page.clock.run_for(COUNTDOWN_MS + 500)
    right = correct_index(page, 0)
    shown = page.evaluate("QuizPage.state.order[0]").index(right)
    assert page.inner_text("#verdict") == f"Answer: {'ABCD'[shown]}"
    assert "correct" in page.get_attribute(f".choice[data-index='{right}']", "class")
    assert page.evaluate("QuizPage.state.index") == 0
    page.clock.run_for(WATCH_REVEAL_MS)
    assert page.evaluate("QuizPage.state.index") == 1, "moved on by itself"
    assert page.is_hidden("#after")
    assert page.evaluate("QuizPage.state.answers.length") == 0
    assert page.errors == []


def test_watch_mode_ok_skips_ahead_and_ends_without_a_score(quiz_page):
    page = quiz_page()
    page.click("#watch-btn")
    for i in range(10):
        page.clock.run_for(COUNTDOWN_MS + 200)
        assert page.is_visible("#after")
        page.keyboard.press("Enter")  # don't wait for the reveal to time out
    assert page.is_visible("#end")
    assert page.inner_text("#end .eyebrow").upper() == "QUIZ COMPLETE"
    assert page.is_hidden("#final-score")
    assert page.is_hidden("#review-btn")
    assert page.is_visible("#watch-again-btn")
    page.click("#again-btn")  # "Play it yourself"
    assert page.is_visible("#question")
    assert page.evaluate("QuizPage.state.watch") is False
    assert page.is_enabled(".choice")
    assert page.errors == []


def test_watch_mode_straight_from_the_address(quiz_page):
    page = quiz_page(query="?watch=1&tv=1")
    assert page.is_visible("#question")
    assert page.evaluate("QuizPage.state.watch") is True
    assert page.evaluate("document.documentElement.classList.contains('tv')")
