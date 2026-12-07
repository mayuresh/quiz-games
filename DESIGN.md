# Quiz Video Generator — Design

Status: design agreed and all open items resolved; implementation not started yet.

## Concept
Automated pipeline that turns a topic into a quiz video: question → 4 choices → countdown timer → answer reveal. One video = a full quiz (multiple questions back-to-back), not one video per question.

## Architecture: one repo, two modules

```
quiz-games/
  content/                      # Module 1: quiz content
    data/
      bollywood-90s.json        # one file per quiz
    schema.json                 # JSON Schema for validation
  renderer/                     # Module 2: video rendering
    web/
      index.html                # the quiz player page
      quiz.js                   # scene logic, driven by a virtual clock
      style.css                 # layout — must adapt to both aspect ratios
      fonts/                    # bundled open-licensed font (deterministic rendering)
      sounds/
        tick.wav                # synthesized, not a licensed asset
        reveal.wav
    render.py                   # Playwright (Python) capture + ffmpeg assembly
    output/
      bollywood-90s-horizontal.mp4
      bollywood-90s-vertical.mp4
  tests/                        # pytest tests
  requirements.txt              # Python dependencies
  README.md
```

## Module 1 — Content generation
Not a standalone autonomous scraper. Workflow: user names a topic (e.g. "90s Bollywood movies, 10 questions") → Claude researches via web search/IMDB/Wikipedia → drafts a JSON file into `content/data/` → user hand-edits/approves in the JSON/CSV before it's used for rendering. Could later be packaged as a slash-command/skill.

**Schema per quiz file:**
```json
{
  "title": "Bollywood Movies of the 90s",
  "settings": { "countdownSeconds": 10 },
  "questions": [
    {
      "question": "Which 1995 film starred Shah Rukh Khan and Kajol?",
      "image": null,
      "choices": ["Darr", "Dilwale Dulhania Le Jayenge", "Baazigar", "Karan Arjun"],
      "correctIndex": 1
    }
  ]
}
```
- `image` is optional (path/URL) per question.
- `countdownSeconds` defaults to 10, overridable per quiz.

## Module 2 — Video renderer
- **Page**: plain HTML/CSS/JS, no framework. A `renderFrame(t)` function drives every visual (question/choices fade-in, timer ring countdown, answer reveal highlight) purely from a time value — not real wall-clock — so capture is deterministic.
- **Capture**: Python + Playwright (`render.py`) loads the page, steps `t` frame-by-frame (e.g. 30fps), screenshots each frame; **ffmpeg** assembles the PNG sequence + audio into an MP4. Frame-stepping avoids flaky real-time recording and keeps audio perfectly in sync.
- **Timeline ownership**: the page owns scene timing. It exposes `getDuration()` (and the reveal/tick timestamps needed for audio), which `render.py` reads via Playwright, so timing logic lives in one place (JavaScript) and Python never duplicates it.
- **Both orientations from one data file**: same `quiz.js`/data, two viewport sizes — 1920×1080 (horizontal/TV) and 1080×1920 (vertical/mobile) — CSS reflows for both. Run `render.py` twice (or with a flag) to get both MP4s.
- **Audio**: tick sound during countdown + reveal sting on answer reveal, both chosen. Default tones will be synthesized in Python with the standard-library `wave` module (no licensing concerns); can be swapped for real sound files later.
- **Visual theme — dark modern**: near-black background, white bold sans-serif text, one bright accent (electric yellow) used for the countdown ring and the correct-answer highlight. The font is bundled in `renderer/web/fonts/` (open-licensed, e.g. Inter or Montserrat) rather than relying on system fonts, so frames render identically on any machine. Colors/fonts are CSS variables so the theme is easy to tune after the first render.
- **Pacing**: question + all 4 choices appear together, countdown starts immediately, then correct choice highlights on reveal, short pause, then next question.

## Decisions made
1. One project, two modules (not two separate repos).
2. Renderer approach: HTML/CSS/JS page captured to video (not Remotion, not pure Python/MoviePy).
3. One video = whole quiz; number of questions configurable.
4. Countdown duration configurable per quiz, default 10s.
5. Must support both horizontal (16:9, TV) and vertical (9:16, mobile) output from the same quiz content.
6. Pacing: question + choices appear together, then countdown starts (not staggered).
7. Questions support an optional image field.
8. Audio: ticking countdown sound + answer reveal sting. No background music decided yet.
9. Content review: plain JSON/CSV hand-editing, no fancy review UI.
10. Renderer and tooling language: **Python** (Playwright for Python, pytest). Chosen for long-term maintainability because the owner is most comfortable in Python; only the in-browser quiz page is JavaScript. No Node.js/npm needed. (Issue #3)
11. Visual theme: **dark modern** — near-black background, white bold sans-serif, electric-yellow accent; bundled font; tunable via CSS variables. (Issue #3)

## Open items
None.

## Next steps
1. Scaffold `renderer/web` (index.html/quiz.js/style.css) with a static sample question, frame-driven animation.
2. Scaffold `renderer/render.py` (Playwright + ffmpeg pipeline).
3. Generate a first real quiz content file via Module 1 workflow to use as test data.
4. Render first test video in both orientations, review, iterate on style.
