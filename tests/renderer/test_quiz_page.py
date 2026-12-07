"""Tests for the quiz page: renderer/web/{timeline,quiz}.js (issue #11).

Uses the fixture quiz tests/fixtures/sample-quiz.json, never real content.
Timing for it (10 questions, 10 s countdown):
  intro 0-3 | question i starts at 3 + 14*i:
      fade-in 0.5 | countdown 10 | reveal 3 | fade-out 0.5
  | outro 143-146
"""

import copy

import pytest

from tests.renderer.pixels import image_difference

INTRO, PER_QUESTION = 3, 14


def q_start(i):
    return INTRO + PER_QUESTION * i


def render(page, t):
    page.evaluate("t => Quiz.renderFrame(t)", t)


def opacity(page, element_id):
    return float(page.evaluate("id => document.getElementById(id).style.opacity", element_id))


def tile_classes(page):
    return page.evaluate("Array.from(document.querySelectorAll('#choices li')).map(li => li.className)")


# --- timeline ----------------------------------------------------------------

def test_sample_quiz_duration_and_sound_events(open_page):
    page = open_page()
    assert page.evaluate("Quiz.duration") == 146
    events = page.evaluate("Quiz.events")
    ticks = [e["time"] for e in events if e["type"] == "tick"]
    reveals = [e["time"] for e in events if e["type"] == "reveal"]
    assert len(ticks) == 100 and len(reveals) == 10
    assert ticks[:3] == [3.5, 4.5, 5.5]
    assert reveals[0] == 13.5 and reveals[-1] == 139.5


def test_countdown_setting_changes_timeline(open_page, sample_quiz):
    page = open_page()
    quiz = copy.deepcopy(sample_quiz)
    quiz["settings"]["countdownSeconds"] = 5
    result = page.evaluate("q => Quiz.load(q, 'horizontal')", quiz)
    assert result["duration"] == 3 + 10 * (0.5 + 5 + 3 + 0.5) + 3
    assert sum(e["type"] == "tick" for e in result["events"]) == 50


# --- scenes ----------------------------------------------------------------------

def test_intro_shows_title_then_question_then_outro(open_page, sample_quiz):
    page = open_page()
    render(page, 1.5)
    assert opacity(page, "intro") == 1 and opacity(page, "question") == 0
    assert page.text_content("#intro-title") == sample_quiz["title"]
    assert page.text_content("#intro-count") == "10 questions"

    render(page, q_start(0) + 5)
    assert opacity(page, "intro") == 0 and opacity(page, "question") == 1

    render(page, 145.9)
    assert opacity(page, "outro") == 1 and opacity(page, "question") == 0


def visible(page, element_id):
    return page.evaluate("id => getComputedStyle(document.getElementById(id)).display !== 'none'", element_id)


def test_subtitle_shown_on_intro_only_when_set(open_page, sample_quiz):
    page = open_page()
    assert "subtitle" not in sample_quiz
    render(page, 1.5)
    assert not visible(page, "intro-subtitle")

    quiz = dict(sample_quiz, subtitle="NCERT Class 12 Physics · Chapter 1")
    page.evaluate("q => Quiz.load(q, 'horizontal')", quiz)
    render(page, 1.5)
    assert visible(page, "intro-subtitle")
    assert page.text_content("#intro-subtitle") == quiz["subtitle"]
    assert page.text_content("#outro-sub") == quiz["title"], "outro shows the title only"

    page.evaluate("q => Quiz.load(q, 'horizontal')", sample_quiz)  # reloading without one hides it again
    render(page, 1.5)
    assert not visible(page, "intro-subtitle")


@pytest.mark.parametrize("orientation,title_lines,subtitle_lines", [("horizontal", 2, 1), ("vertical", 3, 2)])
def test_length_limits_keep_intro_card_tidy(open_page, sample_quiz, orientation, title_lines, subtitle_lines):
    """The validator's MAX_TITLE/MAX_SUBTITLE were measured from these line counts.
    If the intro styling changes and this fails, re-measure and update the limits."""
    from content.validate import MAX_SUBTITLE, MAX_TITLE

    words = "Electric Charges and Fields of the Solar System Movies Physics Quiz Planets".split()

    def text_of(length):
        text = ""
        for w in words * 3:
            if len(text) + len(w) + 1 > length:
                break
            text = f"{text} {w}".strip()
        return text

    page = open_page(orientation)
    quiz = dict(sample_quiz, title=text_of(MAX_TITLE), subtitle=text_of(MAX_SUBTITLE))
    page.evaluate("([q, o]) => Quiz.load(q, o)", [quiz, orientation])
    render(page, 1.5)
    lines = page.evaluate("""() => ['intro-title', 'intro-subtitle'].map(id => {
        const e = document.getElementById(id);
        return Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight)); })""")
    assert lines[0] <= title_lines and lines[1] <= subtitle_lines, lines


def test_counter_and_text_follow_the_current_question(open_page, sample_quiz):
    page = open_page()
    render(page, q_start(0) + 5)
    assert page.text_content("#counter") == "Question 1 / 10"
    render(page, q_start(2) + 5)
    assert page.text_content("#counter") == "Question 3 / 10"
    assert page.text_content("#q-text") == sample_quiz["questions"][2]["question"]
    labels = page.evaluate("Array.from(document.querySelectorAll('#choices .label')).map(l => l.textContent)")
    assert labels == sample_quiz["questions"][2]["choices"]


def test_timer_counts_down_then_hides_at_reveal(open_page):
    page = open_page()
    start = q_start(0) + 0.5
    for offset, shown in [(0, "10"), (2.5, "8"), (9.9, "1")]:
        render(page, start + offset)
        assert page.text_content("#timer-num") == shown
    render(page, start + 8)
    assert "urgent" in page.get_attribute("#timer", "class")
    render(page, start + 10.5)
    assert page.text_content("#timer-num") == ""


def test_correct_answer_highlighted_only_after_reveal(open_page, sample_quiz):
    page = open_page()
    for i in (0, 3):  # correctIndex 0 and 3
        correct = sample_quiz["questions"][i]["correctIndex"]
        reveal = q_start(i) + 10.5

        render(page, reveal - 0.1)
        assert tile_classes(page) == ["", "", "", ""]

        render(page, reveal + 1)
        classes = tile_classes(page)
        assert classes[correct] == "correct"
        assert all(c == "dim" for j, c in enumerate(classes) if j != correct)


# --- layout ----------------------------------------------------------------------

@pytest.mark.parametrize("orientation,size", [("horizontal", [1920, 1080]), ("vertical", [1080, 1920])])
def test_stage_is_exactly_one_video_frame(open_page, orientation, size):
    page = open_page(orientation)
    assert page.evaluate("(() => { const r = document.getElementById('stage').getBoundingClientRect(); return [r.width, r.height]; })()") == size


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_every_sample_question_fits_on_screen(open_page, orientation):
    page = open_page(orientation)
    for i in range(10):
        render(page, q_start(i) + 5)
        fits = page.evaluate("Quiz.debug.fits()")
        assert fits["question"], f"question {i} text overflows ({orientation})"
        assert all(fits["choices"]), f"question {i} choices overflow ({orientation})"


@pytest.mark.parametrize("orientation", ["horizontal", "vertical"])
def test_long_text_shrinks_to_fit(open_page, sample_quiz, orientation):
    page = open_page(orientation)
    quiz = copy.deepcopy(sample_quiz)
    q = quiz["questions"][0]
    q["question"] = (
        "Which planet in our Solar System, despite being only the second-closest to the Sun, "
        "has the hottest average surface temperature because its thick carbon dioxide "
        "atmosphere traps heat in a runaway greenhouse effect?"
    )
    q["choices"] = [
        "Venus, the second planet from the Sun",
        "Mercury, the closest planet to the Sun",
        "Mars, the fourth planet from the Sun",
        "Jupiter, the largest planet in the system",
    ]
    page.evaluate("([q, o]) => Quiz.load(q, o)", [quiz, orientation])
    render(page, q_start(0) + 5)
    fits = page.evaluate("Quiz.debug.fits()")
    assert fits["question"] and all(fits["choices"])
    sizes = page.evaluate("Quiz.debug.sizes()")
    assert sizes[0]["question"] < sizes[1]["question"], "long question should use a smaller font"


def test_question_image_is_shown_and_text_still_fits(open_page, sample_quiz):
    page = open_page()
    quiz = copy.deepcopy(sample_quiz)
    # A 4x3 grey PNG as a data URL, so the test needs no image file.
    quiz["questions"][0]["image"] = (
        "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAQAAAADCAIAAAA7ljmRAAAAEklEQVR4nGNo"
        "aGhgwA0YBkwSAHfYEwFAuF2qAAAAAElFTkSuQmCC"
    )
    page.evaluate("q => Quiz.load(q, 'horizontal')", quiz)
    render(page, q_start(0) + 5)
    assert page.evaluate("!document.getElementById('q-image').hidden")
    assert page.evaluate("Quiz.debug.fits().question")
    render(page, q_start(1) + 5)
    assert page.evaluate("document.getElementById('q-image').hidden")


# --- determinism -------------------------------------------------------------------

def test_frames_do_not_depend_on_drawing_order(open_page):
    """renderFrame(t) must not depend on what was drawn before (capture order, seeking).

    Draws a set of moments forwards, then backwards, and requires the screenshots
    to match. Leftover state from a previous frame (e.g. a highlight or a
    transform that isn't reset) makes the two passes differ.

    Tolerance: Chromium's rasteriser can shade a few anti-aliased edge pixels
    1 level differently after an element was scaled, even with identical page
    state. That is invisible, so up to 2/255 on up to 1000 pixels is allowed;
    real leftover-state bugs change thousands of pixels by large amounts.
    """
    page = open_page()
    probes = [
        0.5,                   # intro fading in
        q_start(1) + 11,       # just after reveal: highlight, pop, empty timer
        q_start(4) + 3,        # mid-countdown of another question
        q_start(4) + 11.5,     # reveal with a different correct tile
        q_start(9) + 13.8,     # fading out
        145,                   # outro
    ]
    forward = {}
    for t in probes:
        render(page, t)
        forward[t] = page.screenshot()
    for t in reversed(probes):
        render(page, t)
        diff = image_difference(page, forward[t], page.screenshot())
        assert diff["maxDelta"] <= 2 and diff["pixels"] <= 1000, (
            f"frame at t={t} depends on drawing order: {diff}"
        )
