"""Every character in a quiz must render in a bundled font (issue #14).

If a character is missing from both Montserrat and the Noto Sans fallback,
the browser silently uses a system font: it looks mismatched and differs
between machines. These tests ask Chromium which fonts it actually used.
"""

import copy

# Chromium reports the font file's internal names (a variable font may call
# itself "Montserrat Thin"), so fonts are identified by PostScript name prefix.
BUNDLED_PREFIXES = {"Montserrat": "Montserrat", "NotoSans": "Noto Sans"}

# Symbols typical of physics, chemistry, astronomy, maths, money and names.
SCIENCE_QUESTION = (
    "Which value fits: θ ≈ 30°, λ = 500 nm, σ, ω, Δt, Ω, π, µ, α + β → γ, "
    "Fe²⁺ + Cl⁻, H₂O, √2 × 10⁻³ ± 5%, ε₀, ∞ ≠ 0, Σ, Φ, Ψ?"
)
SCIENCE_CHOICES = ["E = mc²", "F = G·m₁m₂/r²", "€5 or ₹500 or £4", "Schrödinger’s café"]


def used_fonts(page, selector):
    """Fonts Chromium used to draw the text inside `selector`.

    Returns a list of (bundled font name or None, raw CDP entry). None means a
    font that is not one of ours, i.e. a system fallback.
    """
    cdp = page.context.new_cdp_session(page)
    cdp.send("DOM.enable")
    cdp.send("CSS.enable")
    root = cdp.send("DOM.getDocument", {"depth": -1})["root"]["nodeId"]
    node = cdp.send("DOM.querySelector", {"nodeId": root, "selector": selector})["nodeId"]
    fonts = cdp.send("CSS.getPlatformFontsForNode", {"nodeId": node})["fonts"]
    cdp.detach()
    assert fonts, f"Chromium reported no fonts for {selector}"

    def bundled_name(f):
        if not f["isCustomFont"]:
            return None
        for prefix, name in BUNDLED_PREFIXES.items():
            if f["postScriptName"].startswith(prefix):
                return name
        return None

    return [(bundled_name(f), f) for f in fonts]


def load_question(page, sample_quiz, question, choices):
    quiz = copy.deepcopy(sample_quiz)
    quiz["questions"][0]["question"] = question
    quiz["questions"][0]["choices"] = choices
    page.evaluate("q => Quiz.load(q, 'horizontal')", quiz)
    page.evaluate("Quiz.renderFrame(8)")


def test_symbols_render_only_in_bundled_fonts(open_page, sample_quiz):
    page = open_page()
    load_question(page, sample_quiz, SCIENCE_QUESTION, SCIENCE_CHOICES)

    question_fonts = used_fonts(page, "#q-text")
    names = {name for name, _ in question_fonts}
    assert None not in names, f"a system font was used for question text: {question_fonts}"
    assert names == {"Montserrat", "Noto Sans"}, f"expected both bundled fonts, got {names}"

    for n in range(1, 5):
        fonts = used_fonts(page, f"#choices li:nth-child({n}) .label")
        assert None not in {name for name, _ in fonts}, f"choice {n} used a system font: {fonts}"


def test_plain_text_uses_only_montserrat(open_page):
    page = open_page()
    page.evaluate("Quiz.renderFrame(8)")
    assert {name for name, _ in used_fonts(page, "#q-text")} == {"Montserrat"}
