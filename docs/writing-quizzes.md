# Writing quizzes

A quiz is one JSON file, `quiz.json`, in its own folder in your library (`library/quizzes/<ID>/`).
One quiz becomes one video. Create quizzes with `content/new_quiz.py`, not by hand, so each one gets
a unique ID (see the [README](../README.md#making-your-own-quiz)).

You can edit `quiz.json` in any text editor. Editors that understand JSON, such as VS Code or
Notepad++, colour the text and point out missing commas.

## A complete example

```json
{
  "id": "AAA-0001",
  "title": "Planets of the Solar System",
  "subtitle": "General knowledge · Space",
  "settings": {
    "countdownSeconds": 10
  },
  "questions": [
    {
      "question": "Which planet is closest to the Sun?",
      "choices": ["Mercury", "Venus", "Earth", "Mars"],
      "correctIndex": 0,
      "source": "https://en.wikipedia.org/wiki/Mercury_(planet)"
    },
    {
      "question": "Which planet is the largest in the Solar System?",
      "choices": ["Saturn", "Neptune", "Jupiter", "Uranus"],
      "correctIndex": 2,
      "source": "https://en.wikipedia.org/wiki/Jupiter"
    }
  ]
}
```

A full version is in [`examples/example-quiz.json`](../examples/example-quiz.json).

## The quiz

| Field | Required | What it does |
|---|---|---|
| `id` | yes | The quiz's ID, e.g. `AAA-0001`. Written by `new_quiz.py` and must match the folder name. Never shown in the video. Don't change it |
| `title` | yes | Shown large on the opening card. Keep it under about 40 characters |
| `subtitle` | no | Shown smaller under the title, e.g. `"NCERT Class 12 Physics · Chapter 1"`. Under about 50 characters |
| `settings.countdownSeconds` | no | Seconds to answer each question in the video, 3 to 60. Default 10. Web pages always give 10 s (change it per visit with `?countdown=N` in the page address) |
| `allowedSources` | no | A list of web addresses. If present, every question's `source` must be one of them (see [Single-source quizzes](#single-source-quizzes)) |
| `attribution` | no | Credit for the material the quiz is based on, e.g. `"Based on the Fundamentals of Biochemical Engineering course slides, MIT ADT University (CC BY-NC-ND 4.0)."`. Shown on the quiz's web page and in the YouTube description |
| `questions` | yes | The list of questions, in the order they are shown. At least one |

## Each question

| Field | Required | What it does |
|---|---|---|
| `question` | yes | The question text |
| `choices` | yes | Exactly four answers, shown as A, B, C, D |
| `correctIndex` | yes | Which choice is right, **counting from 0**: `0` = A, `1` = B, `2` = C, `3` = D |
| `source` | yes* | A web link where the answer can be checked. Not shown in the video; it's for you and anyone checking your facts |
| `citation` | yes* | Instead of `source`, when the material isn't online: plain text saying where the answer is, e.g. `"Biochem Engineering Module 1, slide 8"`. Shown as text on the web page |

\* Each question needs a `source` or a `citation`.
| `image` | no | A picture shown with the question: a file name next to `quiz.json` (e.g. `"saturn.jpg"`, with the file in the same folder) or a full web address. Leave it out for no picture |

The text shrinks automatically to fit, but short questions and answers read best in a video.

## Getting the facts right

A published video can't be corrected, so check every answer before you render:

- **Open each `source` link** and confirm the correct answer, and that the three wrong choices really are wrong.
- **Spread the correct answers** across A–D, so viewers can't spot a pattern.
- **Prefer facts that don't change.** If a fact can change (office holders, records, rankings,
  populations, prices), put the date in the question: *"As of 2026, who is the Speaker of the US House
  of Representatives?"* The validator warns about words like "current" or "latest" without a date.

A useful habit: write in the quiz's `README.md` when you checked it. A line containing
`Not yet reviewed by the owner` marks the quiz as unchecked: the quiz table shows it as *Pending*, and the
YouTube publisher refuses to upload it unless you pass `--allow-unreviewed`.

## Single-source quizzes

For a quiz based on one book or document (say, a textbook chapter), list it in `allowedSources`. Then
link each question to the page where its answer is, with `#page=N`:

```json
"allowedSources": ["https://example.org/textbook/chapter1.pdf"],
...
"source": "https://example.org/textbook/chapter1.pdf#page=12"
```

The validator then rejects any question whose source is something else.

## Symbols, formulas and other languages

Type symbols directly: Greek letters (θ λ ω Δ Ω), superscripts and subscripts (mc², Fe²⁺, H₂O), °, ×,
√, ≈, and currencies (€ ₹ £). The bundled fonts cover them.

To keep a number on the same line as its unit (e.g. "500 nm"), put a non-breaking space between
them. In JSON, write it as `500 nm`.

## Checking a quiz

```bash
python content/validate.py <ID>
```

- `OK`: the quiz is ready. Lines starting with `!` under it are **warnings**: worth a look, but they
  don't stop anything.
- `FAIL`: each problem is listed with where it is, e.g. `questions[3].correctIndex`. Question numbers
  count from 0, so `questions[3]` is the fourth question.

Common mistakes:

| Message | Fix |
|---|---|
| `not valid JSON` | A missing or extra comma, or a missing quote, at or just before the line it names. The last item in a list or object has no comma after it |
| `must have exactly 4 choices` | Every question needs four choices |
| `does not match its folder name` | The `id` was changed. Put back the ID in the folder name |
| `has no questions yet` | Add at least one question |

`python content/validate.py --all` checks every quiz in the library and that `quiz-index.csv` matches
the folders. It also refreshes the quiz table in the library's `README.md`.
