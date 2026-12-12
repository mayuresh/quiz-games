# Quiz Games

Turn a list of questions into a quiz video: each question appears with four choices and a countdown,
then the correct answer is revealed with a sound. One video holds a whole quiz, as a 16:9 (TV, YouTube)
or 9:16 (phone, Shorts) MP4. Optionally, upload the videos to YouTube and keep them in a playlist.

| Countdown | Answer revealed |
|---|---|
| ![A question with its countdown running](docs/images/countdown.png) | ![The correct answer highlighted](docs/images/reveal.png) |

You write the questions in a simple text file (JSON). The tools check the quiz, show you a preview in
your browser, and render the video. Everything runs on your own computer, and you don't need any AI tool
or online service.

**Contents:** [What's in this project](#whats-in-this-project) ·
[Install](#install-once-per-computer) · [Your first video](#your-first-video) ·
[Starting your own library](#starting-your-own-library) · [Everyday commands](#everyday-commands) ·
[Customising](#customising) · [Troubleshooting](#troubleshooting) · [Licence](#licence)

---

## What's in this project

| Folder | What it is |
|---|---|
| `content/` | Tools to create and check quizzes, and the quiz format (`schema.json`) |
| `renderer/` | The video maker (a web page draws each frame, a headless browser captures it, ffmpeg makes the MP4), and the maker of playable single-file quiz web pages |
| `publisher/` | Optional: uploads videos to YouTube |
| `examples/` | An example quiz to copy |
| `docs/` | Guides: [writing quizzes](docs/writing-quizzes.md), [publishing to YouTube](docs/publishing-to-youtube.md) |
| `tests/` | Automated checks for the tools |
| **`library/`** | **The original author's own quizzes, logo and YouTube record.** Delete it to start your own (see below) |

The tools never depend on what's in `library/`. Everything that belongs to one person's channel lives in
that folder and nowhere else.

---

## Install (once per computer)

You need **Python**, **ffmpeg** and about 500 MB of disk space. The steps take about 10 minutes.

### 1. Install Python and ffmpeg

<details open>
<summary><b>Windows</b></summary>

1. Install **Python 3.13** (the version it is tested with) from [python.org/downloads](https://www.python.org/downloads/).
   In the installer, tick **"Add python.exe to PATH"**.
2. Install **ffmpeg**. Open PowerShell and run:
   ```powershell
   winget install Gyan.FFmpeg
   ```
3. **Close PowerShell and open a new one**, then check both work:
   ```powershell
   python --version
   ffmpeg -version
   ```
</details>

<details>
<summary><b>macOS</b></summary>

With [Homebrew](https://brew.sh):
```bash
brew install python@3.13 ffmpeg
```
In step 3, create the environment with `python3.13 -m venv .venv` (macOS's own `python3` may be too old).
After activating it, `python` is the right version.
</details>

<details>
<summary><b>Linux (Debian / Ubuntu)</b></summary>

```bash
sudo apt install python3 python3-venv ffmpeg
```
Python 3.12 or newer is needed (3.13 is the version it is tested with); check with `python3 --version`.
After activating the environment in step 3, `python` is the right version.
</details>

### 2. Get the project

Either download it from GitHub (green **Code** button → **Download ZIP**, then unzip it), or with git:
```bash
git clone https://github.com/mayuresh/quiz-games.git
cd quiz-games
```

### 3. Set up the project's Python environment

Run these **inside the project folder**. They create a private Python environment in `.venv` so nothing
is installed system-wide.

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
```
If PowerShell refuses to run `Activate.ps1`, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install --with-deps chromium
```

The last command downloads the headless browser that draws the video frames (about 150 MB).

> **Every time you open a new terminal**, activate the environment again before using the tools:
> `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (macOS/Linux).
> Your prompt then starts with `(.venv)`. All commands below assume this.

### 4. Check that everything works

```bash
python -m pytest
```
This takes about a minute and should end with `passed` and no `failed`.

---

## Your first video

Try the example quiz first:

```bash
python content/validate.py examples/example-quiz.json      # check it: should print OK
python renderer/preview.py examples/example-quiz.json      # watch it in your browser (Ctrl+C to stop)
python renderer/render.py examples/example-quiz.json       # make the MP4
```

The video is saved in `library/output/EXA-0001/EXA-0001-horizontal.mp4` (`EXA-0001` is the example's ID). Add `--orientation vertical`
for a 9:16 phone video, or `--both` for both. Rendering takes about as long as the video plays.

### Making your own quiz

1. **Create the quiz.** This gives it an ID such as `AAA-0001` and makes its folder:
   ```bash
   python content/new_quiz.py "Planets of the Solar System" --description "Five easy questions about the planets"
   ```
2. **Write the questions.** Open the new `library/quizzes/<ID>/quiz.json` in any text editor
   (Notepad, VS Code, TextEdit…). Copy the `questions` from `examples/example-quiz.json` as a starting
   point and change them. Keep the `"id"` that was created for you.
   [Writing quizzes](docs/writing-quizzes.md) explains every field.
3. **Check it:**
   ```bash
   python content/validate.py <ID>
   ```
   `OK` means it's ready. `FAIL` lists each problem and where it is, e.g.
   `questions[3].choices: must have exactly 4 choices`. (Question numbers count from 0.)
4. **Preview it:** `python renderer/preview.py <ID>`. Your browser opens with play/pause and a scrub bar.
   Edit the JSON and refresh the browser to see changes. Press **Ctrl+C** in the terminal to stop.
5. **Render it:** `python renderer/render.py <ID>`. The video is saved in `library/output/<ID>/`.

---

## Starting your own library

`library/` comes with the original author's quizzes and Quiz Quest branding. To start your own:

1. **Delete the `library/` folder.**
2. Create your first quiz with `content/new_quiz.py` as above. A new `library/` is made for you,
   starting at `AAA-0001`.

Without a logo, videos simply have none. To add your own, see [Customising](#customising).

**Keeping your library somewhere else** (for example, in its own git repository or a synced folder):
copy `.env.example` to `.env` in the project folder and set
```
QUIZ_LIBRARY=D:/My Quizzes
```
(any folder; relative paths are from the project folder). Every tool then uses that folder instead of
`library/`.

What a library holds:

| Path | What it is |
|---|---|
| `quizzes/<ID>/quiz.json` | A quiz. `README.md` beside it holds your notes |
| `quiz-index.csv` | Every quiz ID ever issued (opens in Excel) |
| `README.md` | A table of all your quizzes, kept up to date automatically |
| `brand/logo.png`, `brand/brand.json` | Optional logo, YouTube tags/hashtags, and the credit line on web pages |
| `site/` | Quiz web pages made by `renderer/html_quiz.py`, published to GitHub Pages (move it with `QUIZ_SITE`) |
| `uploads.csv` | Which videos are on YouTube (made by the publisher) |
| `output/` | Rendered videos. Not kept in git; back them up yourself |

---

## Everyday commands

Run from the project folder with the environment activated.

| Task | Command |
|---|---|
| Create a quiz | `python content/new_quiz.py "<title>" --description "<one or two sentences>"` |
| Check one quiz | `python content/validate.py <ID>` |
| Check the whole library | `python content/validate.py --all` (also refreshes the table in `library/README.md`) |
| Preview | `python renderer/preview.py <ID> [--orientation vertical]` |
| Render | `python renderer/render.py <ID> [--orientation vertical \| --both] [--workers N]` |
| Web page | `python renderer/html_quiz.py <ID> ...` (or `--all`), which also refreshes the home page `index.html` and a page per group of quizzes (e.g. `ncert-class-12-chemistry.html`): one self-contained, playable `<ID>.html` in `library/site/` (open it; on GitHub it is published to GitHub Pages, see the [runbook](docs/runbook.html)) |
| Publish to YouTube | `python publisher/upload.py upload --playlist "<name>" <ID> ...` (see [the guide](docs/publishing-to-youtube.md)) |
| Run the tests | `python -m pytest` |

Instead of an ID, `validate`, `preview` and `render` also accept a path to a quiz file.

**Renaming a quiz:** change `"title"` in its `quiz.json` *and* in `quiz-index.csv`. The validator tells you
if the two differ. **Deleting a quiz:** delete its folder and change its status in `quiz-index.csv` from
`active` to `retired`. Don't delete the row: it stops the ID from being used again. If it has a web page, delete
`library/site/<ID>.html` and run `python renderer/site_index.py` to update the home page. Never change IDs by
hand; always create quizzes with `new_quiz.py`.

---

## Customising

- **Logo:** put a square PNG with a transparent background, about 480×480 px, at `library/brand/logo.png`.
  It appears large on the opening and closing cards and as a small watermark in the corner during
  the questions. Remove the file for no logo.
- **YouTube tags and hashtags, and the web pages' credit line and home page heading:** `library/brand/brand.json`:
  ```json
  {
    "tags": ["quiz", "My Channel"],
    "hashtags": ["#quiz", "#MyChannel"],
    "credit": "Created by My Channel. All rights reserved.",
    "siteTitle": "My Channel"
  }
  ```
- **Colours and fonts:** variables at the top of `renderer/web/style.css` (`--accent` is the yellow,
  `--bg` the background). Change a value, refresh the preview, then run the tests, which check that
  every question still fits on screen.
- **Logo size and position:** `--logo-size` and `--logo-margin` in `renderer/web/style.css`.
- **Countdown length:** for videos, per quiz in `quiz.json` (`settings.countdownSeconds`, 3–60, default 10). Web pages give 10 s to every quiz (`WEB_COUNTDOWN` in `renderer/html_quiz.py`); add `?countdown=N` (3–60) to a page's address to change it for that visit, e.g. `AAA-0031.html?countdown=20`.
- **On a TV:** add `?tv=1` to the address for the big-screen layout (e.g. the site's home page `…/?tv=1`); a TV remote's arrows and OK work on every page. **Watch** on a quiz's start screen (or `?watch=1`) plays it hands-free like the videos.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `No module named 'jsonschema'` (or `playwright`, `pytest`) | The environment isn't active. Run the activate command from step 3 of [Install](#install-once-per-computer) |
| `ffmpeg not found` | Install ffmpeg and open a **new** terminal. Or set the `FFMPEG` environment variable to the full path of the ffmpeg program |
| `Executable doesn't exist` (Playwright) | `python -m playwright install chromium` |
| Validator says `not valid JSON` | Usually a missing or extra comma, or a missing quote, at or just before the line it names |
| Validator warns `may go out of date` | The question says "current", "latest" etc. Add a date: "As of 2026, …". (Harmless for things like electric current) |
| Long title warning | Titles over 40 characters crowd the opening card. Move details to `"subtitle"` |
| Rendering is slow or the computer runs out of memory | Use fewer browsers: `--workers 2` |
| Render fails with `Quiz is not defined` | Try `--workers 2`; if it persists, please report it |

More detail on how it all works: [DESIGN.md](DESIGN.md) and the [docs](docs/index.html) folder.

---

## For contributors

- Run `python -m pytest` before every change. The tests use their own sample library
  (`tests/fixtures/library`) and never your quizzes.
- `CLAUDE.md`, `PROJECT.md` and `DESIGN.md` are notes for people who develop this project with
  [Claude Code](https://claude.com/claude-code). You don't need them, or Claude, to use or change the tools.

## Licence

The code is under the [MIT licence](LICENSE). The Quiz Quest name and logo in `library/brand/` are not.
The bundled fonts (Montserrat, Noto Sans) are under the SIL Open Font License.
