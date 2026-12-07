# PROJECT.md — Quiz Games

Project-specific context for Claude Code. Read alongside CLAUDE.md (universal rules).
Full design spec: [DESIGN.md](DESIGN.md).

## What this project is
An automated pipeline that turns a topic into a quiz video:
question → 4 choices → countdown timer → answer reveal.
One video = a whole quiz (multiple questions back-to-back), rendered in both
16:9 (horizontal/TV) and 9:16 (vertical/mobile) from the same content file.

## Status
Design agreed (see DESIGN.md). Implementation not started yet.

## Structure
| Module | Folder | Purpose |
|---|---|---|
| Content | `content/` | Quiz Q&A data as JSON (one file per quiz), validated by `content/schema.json`. Drafted with Claude's help, then hand-reviewed by the user. |
| Renderer | `renderer/` | HTML/CSS/JS quiz page driven by a virtual clock (`renderFrame(t)`), captured frame-by-frame with Playwright and assembled to MP4 with ffmpeg. |

## Technology stack
- Renderer page: plain HTML / CSS / JavaScript (no framework)
- Capture: Node.js + Playwright (leaning — not yet confirmed vs Python)
- Video assembly: ffmpeg
- Content: JSON + JSON Schema

## Key commands
> TBD — fill in once the renderer is scaffolded.
- Install:  `TBD` (likely `npm install`)
- Test:     `TBD` (likely `npm test`)
- Render:   `TBD` (likely `node renderer/render.js <quiz-file> --orientation horizontal|vertical`)

## Prerequisites (per machine)
- git, GitHub CLI (`gh`, authenticated)
- Node.js (version TBD)
- ffmpeg on PATH

## Git / GitHub
- Uses the full CLAUDE.md workflow: issues → feature branches → PRs → main.
- Remote: GitHub (private repo).

## Constraints and quirks
- Rendered videos (`renderer/output/`) and captured frames are large and are NOT committed to git.
- Sounds are synthesized in code — no licensed audio assets.
- Trivia accuracy matters: content files are always reviewed by the user before rendering.
- Open design items: visual theme (default: dark background, bold sans-serif, bright accent) and Node vs Python for the renderer.
- docs/*.html living documents (CLAUDE.md Section 6) not created yet.
