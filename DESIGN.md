# Quiz Video Generator — Design

Status: content module complete (tooling, quiz IDs, first quiz AAA-0001). Renderer quiz page built and previewable in the browser (#11); rendering to MP4 with sound built (#25): `render.py <ID>`.

## Concept
Automated pipeline that turns a topic into a quiz video: question → 4 choices → countdown timer → answer reveal. One video = a full quiz (multiple questions back-to-back), not one video per question.

## Architecture: one repo, the tools plus one library folder

Everything specific to one owner (quizzes, IDs, logo, YouTube tags, upload record, videos) lives in
`library/`; everything else is generic tooling that works with any library, or none (issue #37).

```
quiz-games/
  library/                      # the owner's material; delete it for a fresh start
    quiz-index.csv              # every quiz ID ever issued: id, title, created, status
    README.md                   # generated table of all quizzes
    quizzes/
      AAA-0001/                 # one folder per quiz, named by its ID alone
        quiz.json               # the quiz (carries the same id)
        README.md               # description and notes
    brand/                      # optional: logo.png (in the videos), brand.json (YouTube tags/hashtags)
    uploads.csv                 # what is on YouTube (publisher)
    output/                     # rendered videos, git-ignored
      AAA-0001/AAA-0001-horizontal.mp4
  content/                      # Module 1: quiz tools
    library.py                  # where the library is (library/ or QUIZ_LIBRARY), brand settings
    schema.json                 # JSON Schema for validation
    quiz_ids.py                 # ID format/sequence, index, library consistency checks
    new_quiz.py                 # CLI: issue the next ID, create folder + README + index row
    validate.py                 # CLI: by ID, by file, or --all; plain-English errors
  renderer/                     # Module 2: video rendering
    web/
      index.html                # the quiz player page (one video frame = #stage)
      timeline.js               # ALL timing: scenes, duration, tick/reveal sound times
      quiz.js                   # renderFrame(t): draws any instant from t; text fitting
      preview.js                # browser playback controls (?preview=1 only)
      style.css                 # dark modern theme; layouts for both aspect ratios
      fonts/                    # Montserrat + Noto Sans fallback (both SIL OFL), bundled
      sounds/
        tick.wav                # synthesized, not a licensed asset
        reveal.wav
    server.py                   # local http server for the page (127.0.0.1 only)
    preview.py                  # CLI: validate a quiz and open it in the browser
    render.py                   # Playwright (Python) capture + ffmpeg assembly
  publisher/                    # Module 3: YouTube upload
  examples/example-quiz.json    # a quiz for new users to copy (id EXA-0001)
  docs/                         # user guides (Markdown) and project docs (HTML)
  tests/                        # pytest tests, run against tests/fixtures/library, never the real library
    fixtures/sample-quiz.json   # test-only quiz (id TST-0001), never real content
  requirements.txt              # Python dependencies
  README.md                     # getting-started guide for anyone (no Claude needed)
  LICENSE                       # MIT, except the Quiz Quest name and logo
```

## Module 1 — Content generation
Not a standalone autonomous scraper. Topic-agnostic: any subject works (film, astronomy, physics, politics, ...). Workflow: user names a topic and question count → Claude researches via web search and reliable references suited to the topic → drafts the quiz in its ID folder → user hand-edits/approves in the JSON before it's used for rendering. Could later be packaged as a slash-command/skill.

**Quiz IDs (issue #13):**
- Format `AAA-1234`: three capital letters, hyphen, four digits. Sequence `AAA-0001` … `AAA-9999`, `AAB-0001` … `ZZZ-9999`; `-0000` is never used.
- Issued only by `content/new_quiz.py "<title>"`, which takes the next ID after the highest ever issued, creates `library/quizzes/<ID>/` with `quiz.json` (id + title, no questions yet) and `README.md`, and appends a row to `quiz-index.csv`.
- **Never reused:** a deleted quiz's folder is removed but its index row stays with status `retired`.
- Folder names are the ID alone; `README.md` inside describes the quiz; `library/quiz-index.csv` maps IDs to titles.
- Commands take the ID: `validate.py AAA-0001`, `preview.py AAA-0001` (and later `render.py AAA-0001`). Outputs go in `library/output/<ID>/` with the ID in each file name.
- **The ID never appears in the video.**
- Library checks (`validate.py --all`): every folder has an active index row and vice versa, quiz.json `id` matches its folder, titles match the index, READMEs exist, no duplicate or malformed IDs.

**Schema per quiz file:**
```json
{
  "id": "AAA-0001",
  "title": "Bollywood Movies of the 90s",
  "settings": { "countdownSeconds": 10 },
  "questions": [
    {
      "question": "Which 1995 film starred Shah Rukh Khan and Kajol?",
      "image": null,
      "choices": ["Darr", "Dilwale Dulhania Le Jayenge", "Baazigar", "Karan Arjun"],
      "correctIndex": 1,
      "source": "https://en.wikipedia.org/wiki/Dilwale_Dulhania_Le_Jayenge"
    }
  ]
}
```
- `id` is required and must match the quiz's folder name.
- `image` is optional (path/URL) per question.
- `source` is a web link where the owner can verify the correct answer. Not shown in the video. Each question needs a `source` or a `citation`.
- `citation` is plain text naming where the answer can be checked when the material has no web link, e.g. `"Biochem Engineering Module 1, slide 8"` (#57). Shown as text on the web page, not in the video.
- `attribution` is optional: credit for the material the quiz is based on (e.g. a course whose licence requires it). Shown on the web page's start screen and in the YouTube description (#57).
- `subtitle` is optional: shown smaller under the title on the intro card (not the outro), e.g. book and chapter. The validator warns when the title is over 40 characters or the subtitle over 50 (measured: ≤2/3 title lines and ≤1/2 subtitle lines, horizontal/vertical); a renderer test keeps those limits true if the styling changes.
- `allowedSources` is optional: a list of document URLs. When present, every question's `source` must be one of them (a `#page=N` fragment is allowed), so a quiz restricted to one book can't cite anything else. Not shown in the video.
- `countdownSeconds` is optional (3–60), defaults to 10.
- Exactly 4 choices; `correctIndex` 0–3 (A–D). Unknown/misspelled fields are rejected.

**Validation:** `content/schema.json` (JSON Schema) defines the structure; `content/validate.py` applies it plus checks a schema can't express (duplicate choices, duplicate questions, sources outside `allowedSources`) and prints plain-English errors. `validate.py --all` validates every quiz in the library and the library as a whole; run it before merging quiz changes (since #37 the test suite uses a sample library, not the real one).

**As-of rule:** questions prefer facts that don't change; a question that depends on time (office-holders, records, rankings, prices…) states its date, e.g. "As of 2026, …". `validate.py` prints a warning (not an error) for time-sensitive wording ("current", "now", "today", "latest", "incumbent", …) without "as of".

**Research workflow (manual for now):** ask Claude in a session for a topic and question count → Claude runs `new_quiz.py` to get the next ID, researches, fills in `library/quizzes/<ID>/quiz.json` with a source per question (following the as-of rule) and writes the README, runs the validator → owner checks every answer against its source and edits the JSON → merge via PR. Documented in `docs/runbook.html`; may become a `/make-quiz` skill once the workflow has been tried on a few quizzes.

## Module 2 — Video renderer
- **Page**: plain HTML/CSS/JS, no framework. A `renderFrame(t)` function drives every visual (question/choices fade-in, timer ring countdown, answer reveal highlight) purely from a time value — not real wall-clock — so capture is deterministic.
- **Capture**: Python + Playwright (`render.py`) steps `t` frame-by-frame at 30 fps and captures each frame; **ffmpeg** encodes the frames and adds the audio. Frame-stepping avoids flaky real-time recording and keeps audio perfectly in sync.
- **Speed (#25)**: one browser captured about 12 frames/s, so a 2.5-minute video took minutes. Frames are order-independent, so `render.py` splits them into contiguous chunks, one per worker process, each with its own browser and its own ffmpeg; the chunks are joined with `-c copy`. Frames are captured as JPEG q95 via CDP `Page.captureScreenshot` with `optimizeForSpeed` (visually lossless before H.264). Measured on the owner's laptop (i7-1255U), 42 s video: 1 worker 106 s, 2 → 53 s, 4 → 30–40 s, 6 → 31 s, 8 → 33 s; default 4. Rejected for now: capturing only the changing region (fragile coupling to layout), drawing frames in Python (would duplicate the page and lose preview = video).
- **Colour (#25)**: Chrome JPEGs are full-range BT.601; the video is converted to TV-range BT.709 with `accurate_rnd` (without it the picture is ~3 levels darker) and tagged BT.709. A test decodes frames at the chunk join and compares them with the page.
- **Timeline ownership**: `timeline.js` owns all scene timing. The page exposes `Quiz.duration` and `Quiz.events` (tick/reveal times for audio), which `render.py` reads via Playwright, so timing logic lives in one place (JavaScript) and Python never duplicates it.
- **Page API** (`window.Quiz`): `load(quiz, orientation)` → `{duration, events}`; `renderFrame(t)`; `whenReady()` (resolves once the `?quiz=` file, font and images are loaded). The page is served over a local http server (`renderer/server.py`) because fonts/JSON don't load reliably from `file://`.
- **Determinism rules**: no wall clock, no CSS transitions/animations; `renderFrame(t)` sets every visual property on every call. Text sizes are fitted once per question at load (largest size that fits, shrinking for long text), never per frame. Tested by drawing frames forwards and backwards and comparing screenshots (≤2/255 tolerance for Chromium anti-aliasing noise).
- **Test data**: renderer tests use their own fixture `tests/fixtures/sample-quiz.json` (10 general-knowledge questions), never real content, so real quizzes can be edited or deleted freely.
- **Preview**: `python renderer/preview.py <ID or file> [--orientation vertical]` validates the quiz, then opens the page with play/pause, scrub bar, scene jumps and an orientation switch. The preview only calls `renderFrame(t)`, so what you see is what gets captured. No sound in the preview yet.
- **Both orientations from one data file**: same `quiz.js`/data, two viewport sizes — 1920×1080 (horizontal/TV) and 1080×1920 (vertical/mobile) — CSS reflows for both. Run `render.py` twice (or with a flag) to get both MP4s.
- **Audio**: tick sound during countdown + reveal sting on answer reveal, both chosen. Default tones will be synthesized in Python with the standard-library `wave` module (no licensing concerns); can be swapped for real sound files later.
- **Logo (#29)**: the owner's Quiz Quest badge. Corner watermark bottom-right (top-right is the countdown ring in 16:9), 120 px at 85% opacity, from the first question's fade-in until the outro fades in; the intro and outro cards show it large instead (220 px horizontal, 300 px vertical), so two logos are never on screen together. The answer tiles were moved up (bottom padding 172 px horizontal, 190 px vertical) to keep it clear; a test checks it never touches the counter, timer, question or tiles (including the reveal pop) and that the intro still fits at the longest title and subtitle. The original PNG has a white square background, so the page uses a cut-out copy, `library/brand/logo.png`. Since #37 the logo is the library's, passed to the page as `?logo=`; a library without one gets videos without a logo.
- **Visual theme — dark modern**: near-black background with a soft top glow, white bold Montserrat text, one bright accent (electric yellow `#ffd60a`) for the countdown ring and the correct-answer highlight; the ring and number turn orange-red in the last 3 seconds. Fonts bundled in `renderer/web/fonts/` (SIL Open Font License) so frames render identically on any machine: **Montserrat** for all text, with **Noto Sans** as a fallback for characters Montserrat lacks (most Greek letters, superscript ⁺ ⁻), so science/maths quizzes never fall back to a system font. Both load before text is measured. A test asks Chromium which fonts it actually used and fails if any system font appears. Colors/fonts are CSS variables in `style.css`. Headings and answers use balanced line wrapping.
- **Pacing / timeline** (seconds):
  - Intro card 3 s: "Quiz time", quiz title, optional subtitle, question count.
  - Per question: fade-in 0.5 → countdown `countdownSeconds` (default 10, ticks once per second) → reveal 3 (correct tile turns yellow with a small pop, others dim; reveal sting) → fade-out 0.5. "Question N / total" at the top.
  - Outro card 3 s: "Thanks for playing!" + quiz title.
  - Sample quiz: 3 + 10 × 14 + 3 = **146 s**.
- **Layouts**: horizontal = counter left, timer right, question centered, 2×2 answer grid. Vertical = counter and timer stacked at top, question centered, 4 answers stacked. Optional question image is shown above the question text (basic support; image sourcing deferred).

## Decisions made
1. One project, two modules (not two separate repos).
2. Renderer approach: HTML/CSS/JS page captured to video (not Remotion, not pure Python/MoviePy).
3. One video = whole quiz; number of questions configurable.
4. Countdown duration configurable per quiz, default 10s.
5. Must support both horizontal (16:9, TV) and vertical (9:16, mobile) output from the same quiz content.
6. Pacing: question + choices appear together, then countdown starts (not staggered).
7. Questions support an optional image field.
8. Audio: ticking countdown sound + answer reveal sting. No background music decided yet.
9. Content review: plain JSON hand-editing, no fancy review UI (CSV dropped, see 13).
10. Renderer and tooling language: **Python** (Playwright for Python, pytest). Chosen for long-term maintainability because the owner is most comfortable in Python; only the in-browser quiz page is JavaScript. No Node.js/npm needed. (Issue #3)
11. Visual theme: **dark modern** — near-black background, white bold sans-serif, electric-yellow accent; bundled font; tunable via CSS variables. (Issue #3)
12. Every question carries a required `source` link for fact-checking. (Issue #7)
13. Quizzes are edited as JSON only — no CSV/Excel round-trip. (Issue #7)
14. The research workflow stays a documented manual process for now; a `/make-quiz` skill may come later. Image sourcing is deferred (copyright questions). (Issue #7)
15. Videos open with a ~3 s intro card (title + question count) and close with a ~3 s outro card. (Issue #11)
16. Per-question pacing: 0.5 s fade-in, countdown, 3 s reveal hold, 0.5 s transition (~14 s per question at the default countdown); "Question N / total" counter shown. (Issue #11)
17. Font: Montserrat (SIL OFL), bundled. (Issue #11)
18. Noto Sans (SIL OFL) bundled as fallback font, so any topic's symbols (Greek, superscripts, ...) render in bundled fonts. Montserrat stays the main font. (Issue #14)
19. Quizzes can be on any topic; nothing in the system is topic-specific. (Issue #13 discussion)
20. As-of rule for time-sensitive facts, with a validator warning as a safety net. (Issue #16)
21. Every quiz has a unique, never-reused ID `AAA-1234`, issued sequentially by `new_quiz.py`. (Issue #13)
22. One folder per quiz named by the ID alone, with a README inside; `quiz-index.csv` maps IDs to titles (in `library/` since #37). (Issue #13)
23. Commands and output names use the ID; the ID never appears in the video. (Issue #13)
24. A quiz can be restricted to named documents (e.g. one textbook chapter) with `allowedSources`; the validator enforces it by exact document match. (Issue #19)
25. Titles stay short (warning over 40 characters); context such as book/chapter goes in an optional `subtitle` on the intro card (warning over 50). Warnings, not errors, since longer text still renders. (Issue #23)

26. Module 3, `publisher/`: uploads rendered videos to the owner's YouTube channel (public, not made for kids, Education) and adds them to a playlist. `library/uploads.csv` (in git) records every video so none is uploaded twice; videos uploaded by hand are "adopted" into the log after the owner confirms the matches. OAuth secrets live in git-ignored `secrets/`. (Issue #35)
27. Owner-specific material lives only in `library/` (quizzes, index, quiz table, brand, upload log, videos); `QUIZ_LIBRARY` can point elsewhere. Tools and tests work with any library or none; tests use `tests/fixtures/library`. Video tags/hashtags come from `library/brand/brand.json`. Relative question images resolve beside `quiz.json`. User guides are Markdown (README, `docs/*.md`) so GitHub displays them, and nothing requires Claude. MIT licence, excluding the Quiz Quest name and logo. (Issue #37)
28. Material without a public web link (e.g. the owner's course slides, kept out of git in `reference-docs/`) is cited per question with a plain-text `citation` instead of a `source` link, and credited with the quiz's `attribution`. (Issue #57)
29. The web pages' countdown is a site-wide 10 s (`WEB_COUNTDOWN`), independent of the quiz's `countdownSeconds`, which sets the video's. A visitor or link can change it with `?countdown=N` (3–60 whole seconds); anything else is ignored. (Issue #65)
30. TV use (issue #63): arrow keys / a TV remote's D-pad move the focus on every quiz and list page, for everyone (`renderer/html/remote.js`). The 10-foot layout is turned on with `?tv=1` rather than guessed from the browser, and kept on links within the site. The TV's own browser (e.g. TV Bro, home page or bookmark set to the site with `?tv=1`) is how the owner plays them; the planned Android TV wrapper app was cancelled on 2026-12-12 as unnecessary. Watch mode is a second start button (Play quiz / Watch), also `?watch=1`: hands-free, a 4 s reveal, no score.

## Open items
None.

## Next steps
1. ~~Scaffold `renderer/web` (index.html/quiz.js/style.css) with a static sample question, frame-driven animation.~~ Done: quiz page + preview (#11).
2. ~~Build `renderer/render.py`: capture frames, synthesize tick/reveal sounds, assemble MP4 with ffmpeg.~~ Done (#25); first video: `AAA-0003` (#26).
3. ~~Generate a first real quiz content file via Module 1 workflow to use as test data.~~ Done: `AAA-0001` (#8; moved into the ID system in #13).
4. Render first test video in both orientations, review, iterate on style.
