# PROJECT.md — Quiz Games

Project-specific context for Claude Code. Read alongside CLAUDE.md (universal rules).
Full design spec: [DESIGN.md](DESIGN.md).

## What this project is
An automated pipeline that turns a topic into a quiz video:
question → 4 choices → countdown timer → answer reveal.
One video = a whole quiz (multiple questions back-to-back), rendered in both
16:9 (horizontal/TV) and 9:16 (vertical/mobile) from the same content file.

## Status
Design agreed and all open items resolved (see DESIGN.md). Implementation not started yet.

## Structure
| Module | Folder | Purpose |
|---|---|---|
| Content | `content/` | Quiz Q&A data as JSON (one file per quiz), validated by `content/schema.json`. Drafted with Claude's help, then hand-reviewed by the user. |
| Renderer | `renderer/` | HTML/CSS/JS quiz page driven by a virtual clock (`renderFrame(t)`), captured frame-by-frame by `render.py` (Playwright for Python) and assembled to MP4 with ffmpeg. |

## Technology stack
- Pipeline and tooling: **Python** (owner's strongest language — keep all non-browser code in Python)
- Renderer page: plain HTML / CSS / JavaScript (no framework) — the only JavaScript in the project
- Capture: Playwright for Python (headless Chromium)
- Video assembly: ffmpeg
- Content: JSON + JSON Schema (`jsonschema`)
- Tests: pytest
- No Node.js / npm

## Visual theme
Dark modern: near-black background, white bold sans-serif, electric-yellow accent
(countdown ring and correct-answer highlight). Bundled open-licensed font. Colors and
fonts are CSS variables in `renderer/web/style.css`.

## Key commands
> Provisional — confirm once the renderer is scaffolded.
- Install:  `pip install -r requirements.txt` then `playwright install chromium`
- Test:     `pytest`
- Render:   `python renderer/render.py content/data/<quiz>.json --orientation horizontal|vertical`

## Prerequisites (per machine)
- git, GitHub CLI (`gh`, authenticated)
- Python 3 (version TBD at scaffolding)
- ffmpeg on PATH

## Git / GitHub
- Uses the full CLAUDE.md workflow: issues → feature branches → PRs → main.
- Remote: GitHub (private repo).

## Constraints and quirks
- Rendered videos (`renderer/output/`) and captured frames are large and are NOT committed to git.
- Sounds are synthesized in code — no licensed audio assets.
- Trivia accuracy matters: content files are always reviewed by the user before rendering.
- Scene timing lives only in the page (`quiz.js` exposes `getDuration()` etc.); `render.py` reads it rather than duplicating it.
- Living documents are in `docs/` (start at `docs/index.html`). The renderer is a command-line pipeline, not a server, so the runbook covers setup and rendering rather than start/stop/deploy.
