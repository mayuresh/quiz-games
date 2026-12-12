# PROJECT.md — Quiz Games

Project-specific context for Claude Code. Read alongside CLAUDE.md (universal rules).
Full design spec: [DESIGN.md](DESIGN.md).

## What this project is
An automated pipeline that turns a topic into a quiz video:
question → 4 choices → countdown timer → answer reveal.
One video = a whole quiz (multiple questions back-to-back), rendered in both
16:9 (horizontal/TV) and 9:16 (vertical/mobile) from the same content file.

## Status
Content module complete (schema, validator, quiz IDs, first quiz `AAA-0001`).
Renderer quiz page built and previewable (`renderer/web/`, `renderer/preview.py`). Rendering to MP4
with sound built (`renderer/render.py`, `renderer/audio.py`): a video takes roughly as long as it plays.

## Structure
| Module | Folder | Purpose |
|---|---|---|
| Content | `content/` | Quiz Q&A data as JSON (one file per quiz), validated by `content/schema.json`. Drafted with Claude's help, then hand-reviewed by the user. |
| Renderer | `renderer/` | HTML/CSS/JS quiz page driven by a virtual clock (`renderFrame(t)`), captured frame-by-frame by `render.py` (Playwright for Python) and assembled to MP4 with ffmpeg. |
| Web page | `renderer/html_quiz.py`, `renderer/html/` | Turns a quiz into one self-contained interactive HTML page (click to answer, countdown, score, review) in `library/site/`; fonts cut down with fontTools; logo shared beside the pages; credit line from `brand.json`. |
| Publisher | `publisher/` | Uploads rendered videos to the owner's YouTube channel and playlist (YouTube Data API v3); `library/uploads.csv` records every video so none is uploaded twice. |
| Library | `library/` | **Everything owner-specific**: quizzes, `quiz-index.csv`, the quiz table (`README.md`), brand (logo, YouTube tags), `uploads.csv`, rendered videos (`output/`, git-ignored), quiz web pages (`site/`, in git, served by GitHub Pages). `content/library.py` locates it (`QUIZ_LIBRARY` overrides). |

## Technology stack
- Pipeline and tooling: **Python** (owner's strongest language — keep all non-browser code in Python)
- Renderer page: plain HTML / CSS / JavaScript (no framework) — the only JavaScript in the project
- Capture: Playwright for Python (headless Chromium)
- Video assembly: ffmpeg
- Content: JSON + JSON Schema (`jsonschema`)
- Tests: pytest
- No Node.js / npm

## Visual theme
Dark modern: near-black background, white bold Montserrat (bundled, SIL OFL) with Noto Sans
(bundled) as fallback for symbols Montserrat lacks, electric-yellow accent (countdown ring and
correct-answer highlight), orange-red ring in the last 3 seconds.
Colors and fonts are CSS variables in `renderer/web/style.css`.
Branding: the owner's **Quiz Quest** logo, in `library/brand/`: original `QuizQuestLogo.png` (white square background) and
`logo.png`, the round badge cut out with a transparent background (480 px, command in the runbook). YouTube tags and
hashtags in `library/brand/brand.json`. A library without a logo renders videos without one.
Large on the intro and outro cards; small (120 px, 85% opacity) in the bottom-right corner during the questions.

## Key commands
All Python runs in the project virtual environment `.venv` (git-ignored). Claude should call
`.\.venv\Scripts\python.exe` directly rather than relying on activation.
- Set up:    `python -m venv .venv`, then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`,
             then `.\.venv\Scripts\python.exe -m playwright install chromium`
- Test:      `.\.venv\Scripts\python.exe -m pytest` (renderer tests drive headless Chromium, ~15 s)
- New quiz:  `.\.venv\Scripts\python.exe content\new_quiz.py "<title>" --description "<one or two sentences>"`
             (the ONLY way to issue a quiz ID; never pick or edit IDs by hand; also adds it to library/README.md's table)
- Validate:  `.\.venv\Scripts\python.exe content\validate.py <ID>` or `--all` (every quiz + index; also refreshes the quiz
             table in library/README.md). Run `--all` before committing quiz changes: the test suite no longer checks real quizzes.
- Quiz table: `.\.venv\Scripts\python.exe content\readme_index.py` (`--check` only reports). Generated: never edit it by hand.
- Preview:   `.\.venv\Scripts\python.exe renderer\preview.py <ID> [--orientation vertical]`
             (opens the browser and blocks until Ctrl+C — don't run it in the foreground from Claude)
- Render:    `.\.venv\Scripts\python.exe renderer\render.py <ID> [--orientation vertical | --both] [--workers N]`
             → `library/output/<ID>/<ID>-horizontal.mp4` (4 parallel browsers by default)
- Web page:  `.\.venv\Scripts\python.exe renderer\html_quiz.py <ID>... | --all [--out <folder>] [--no-logo]`
             (also refreshes the site home page `index.html` and one page per subtitle group, e.g. `ncert-class-12-chemistry.html`;
             `renderer\site_index.py` does only that)
             → `library/site/<ID>.html` (+ shared `logo.png`): one self-contained interactive page. TV remote (arrows + OK) works on
             every page; `?tv=1` gives the 10-foot TV layout, `?watch=1` hands-free watch mode (`renderer/html/remote.js`, issue #63). The site folder (`QUIZ_SITE`)
             is committed and published to GitHub Pages by `.github/workflows/pages.yml` (repo variable `PAGES_DIR`).

- Publish:   `.\.venv\Scripts\python.exe publisher\upload.py upload --playlist "<title or id>" <ID>... [--dry-run]`
             (also `playlists`, `status`, and `adopt ... [--yes]` for videos uploaded by hand). Needs the one-time
             Google setup in the runbook; secrets in git-ignored `secrets/`. Uploading is public and outward-facing:
             Claude runs it only when the owner asks, after showing a `--dry-run`. Commit `library/uploads.csv` after.

## Prerequisites (per machine)
- git, GitHub CLI (`gh`, authenticated)
- Python 3.13 (Windows `py` launcher also has 3.12; the venv uses 3.13)
- ffmpeg (`winget install Gyan.FFmpeg`; found on PATH, in winget's links folder, or via the `FFMPEG` env var)

## Git / GitHub
- Uses the full CLAUDE.md workflow: issues → feature branches → PRs → main.
- Remote: GitHub (private repo).

## Constraints and quirks
- Rendered videos (`library/output/`) and captured frames are large and are NOT committed to git.
- Sounds are synthesized in code — no licensed audio assets.
- Trivia accuracy matters: every question needs a `source` link (or, for material with no web link, a plain-text `citation`), and the owner checks every answer before rendering.
- `reference-docs/` holds the owner's source material (e.g. course slide PDFs). It is git-ignored: never commit anything from it. Quizzes are edited as JSON only.
- Quiz IDs (`AAA-1234`, sequential, never reused): each quiz lives in `library/quizzes/<ID>/` (`quiz.json` + `README.md`)
  and is listed in `library/quiz-index.csv`. To delete a quiz, remove its folder and set its index status to `retired` —
  never delete the row; also delete its page `library/site/<ID>.html` and run `renderer\site_index.py`. To rename, change the title in both `quiz.json` and the index (the validator flags mismatches).
  The ID never appears in the video. Everything produced for a quiz carries its ID.
- The system is topic-agnostic and owner-agnostic: never hardcode a particular quiz, subject, logo or channel in the tools;
  owner material goes in `library/` only. Tests run against `tests/fixtures/library` (set in `tests/conftest.py`), never the real
  library, and must pass with `library/` deleted.
- User-facing guides are Markdown (`README.md`, `docs/writing-quizzes.md`, `docs/publishing-to-youtube.md`) so GitHub displays
  them, and must work for someone without Claude. Keep them in step with the commands. HTML docs in `docs/` are the project's
  living documents (requirements, architecture, runbook, changelog).
- Tests live in `tests/` mirroring the source folders (e.g. `tests/content/test_validate.py`); `pytest.ini` puts the project root on the import path.
- Scene timing lives only in `renderer/web/timeline.js` (exposed as `Quiz.duration` / `Quiz.events`); `render.py` reads it rather than duplicating it.
- Frame determinism: `renderFrame(t)` must not use the wall clock or CSS transitions, and must set every visual property each call. `tests/renderer/test_quiz_page.py::test_frames_do_not_depend_on_drawing_order` guards this.
- The quiz page must be served over http (`renderer/server.py`), not opened as a file.
- `render.py` runs every browser in worker processes (spawn); never use Playwright in its main process (it clashes with the
  test session's browser). Don't switch git branches while a render runs: it reads files from the working folder.
- Video colour: keep the BT.601-full → BT.709-TV conversion with `accurate_rnd` in `render.py` (`COLOR_FILTER`);
  `tests/renderer/test_render.py` fails if the video drifts from the page.
- Living documents are in `docs/` (start at `docs/index.html`). The renderer is a command-line pipeline, not a server, so the runbook covers setup and rendering rather than start/stop/deploy.
