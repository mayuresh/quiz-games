"""The library's logo: loaded before capture, clear of everything, shown at the right times.

The tests use the sample library's logo (tests/fixtures/library/brand/logo.png).
"""

import pytest

from content.validate import MAX_SUBTITLE, MAX_TITLE

ORIENTATIONS = ["horizontal", "vertical"]
LOGO_OPACITY = 0.85

_RECTS_JS = """sel => Array.from(document.querySelectorAll(sel)).map(e => {
    const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; })"""


def rects(page, selector):
    return page.evaluate(_RECTS_JS, selector)


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def logo_opacity(page, t):
    page.evaluate("t => Quiz.renderFrame(t)", t)
    return float(page.evaluate("getComputedStyle(document.getElementById('logo')).opacity"))


def test_every_logo_is_loaded_before_the_page_is_ready(open_page):
    page = open_page()
    sizes = page.evaluate("""Array.from(document.querySelectorAll('#stage .brand-logo'))
        .map(i => [i.complete, i.naturalWidth])""")
    assert len(sizes) == 3  # corner, intro card, outro card
    assert all(done and width > 0 for done, width in sizes), sizes


@pytest.mark.parametrize("orientation", ORIENTATIONS)
def test_corner_logo_never_touches_the_question_elements(open_page, orientation):
    page = open_page(orientation)
    first = page.evaluate("Quiz.timeline.questions[0]")
    # At full reveal the correct tile is scaled up (pop), its largest size.
    page.evaluate("t => Quiz.renderFrame(t)", first["revealAt"] + 1)
    logo = rects(page, "#logo")[0]
    stage = rects(page, "#stage")[0]
    assert stage[0] <= logo[0] and logo[2] <= stage[2] and stage[1] <= logo[1] and logo[3] <= stage[3]
    for selector in ["#counter", "#timer", "#q-text-box", "#choices li"]:
        for r in rects(page, selector):
            gap = 12  # keep a visible gap, not just no overlap
            grown = [r[0] - gap, r[1] - gap, r[2] + gap, r[3] + gap]
            assert not overlap(logo, grown), f"logo overlaps {selector} in {orientation}"


def test_corner_logo_hidden_on_cards_and_shown_during_questions(open_page):
    page = open_page()
    tl = page.evaluate("({q: Quiz.timeline.questions, outro: Quiz.timeline.outroStart, end: Quiz.duration})")
    first, last = tl["q"][0], tl["q"][-1]
    assert logo_opacity(page, 1.5) == 0                                  # intro card shows the big logo
    assert 0 < logo_opacity(page, first["start"] + 0.2) < LOGO_OPACITY   # fades in with question 1
    assert logo_opacity(page, first["countdownStart"] + 1) == pytest.approx(LOGO_OPACITY)
    assert logo_opacity(page, tl["q"][1]["start"] + 0.1) == pytest.approx(LOGO_OPACITY)  # stays on between questions
    assert logo_opacity(page, last["end"] - 0.01) == pytest.approx(LOGO_OPACITY)
    assert logo_opacity(page, tl["end"] - 0.1) == 0                      # outro card shows the big logo


@pytest.mark.parametrize("orientation", ORIENTATIONS)
def test_intro_card_with_logo_fits_at_the_longest_title_and_subtitle(open_page, sample_quiz, orientation):
    page = open_page(orientation)
    title = ("Electric Charges and Fields of the Solar System " * 2)[:MAX_TITLE].strip()
    subtitle = ("NCERT Class 12 Physics Chapter One Electric Charges " * 2)[:MAX_SUBTITLE].strip()
    page.evaluate("([q, o]) => Quiz.load(q, o)", [dict(sample_quiz, title=title, subtitle=subtitle), orientation])
    page.evaluate("Quiz.renderFrame(1.5)")
    stage = rects(page, "#stage")[0]
    margin = 60
    for selector in ["#intro .card-logo", "#intro-title", "#intro-subtitle", "#intro-count"]:
        r = rects(page, selector)[0]
        assert r[1] >= stage[1] + margin and r[3] <= stage[3] - margin, f"{selector} runs off the intro card"
