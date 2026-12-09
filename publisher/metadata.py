"""What a quiz video says about itself on YouTube: title, description, tags and settings.

Pure functions of quiz.json and the library's brand settings (tags, hashtags;
see content/library.py), so they are tested without YouTube.
Owner decisions (issue #35): public, not made for kids, category Education.
"""

from __future__ import annotations

from content.library import DEFAULT_BRAND

CATEGORY_EDUCATION = "27"  # YouTube's id for the Education category
MAX_TITLE = 100            # YouTube limits
MAX_DESCRIPTION = 5000
MAX_TAGS_CHARS = 450       # YouTube allows 500 characters of tags in total; keep a margin


def clean(text: str) -> str:
    """YouTube rejects < and > in titles and descriptions."""
    return text.replace("<", "‹").replace(">", "›").strip()


def video_title(quiz: dict) -> str:
    """'<title> | <subtitle> Quiz', dropping the subtitle if that is over YouTube's limit."""
    title = clean(quiz["title"])
    if quiz.get("subtitle"):
        full = f"{title} | {clean(quiz['subtitle'])} Quiz"
        if len(full) <= MAX_TITLE:
            return full
    return f"{title} Quiz"[:MAX_TITLE]


def description(quiz: dict, brand: dict | None = None) -> str:
    n = len(quiz["questions"])
    countdown = (quiz.get("settings") or {}).get("countdownSeconds", 10)
    lines = [
        f"{clean(quiz['title'])}: a {n}-question quiz" + (f" on {clean(quiz['subtitle'])}." if quiz.get("subtitle") else "."),
        "",
        f"Each question has four choices and a {countdown}-second countdown, then the answer is revealed. "
        "Pause the video if you need more time.",
    ]
    sources = quiz.get("allowedSources") or []
    if sources:
        lines += ["", "Every question is based only on this source:", *sources]
    if quiz.get("attribution"):
        lines += ["", clean(quiz["attribution"])]
    lines +=["", " ".join((brand or DEFAULT_BRAND)["hashtags"])]
    return clean("\n".join(lines))[:MAX_DESCRIPTION]


def tags(quiz: dict, brand: dict | None = None) -> list[str]:
    words = [*(brand or DEFAULT_BRAND)["tags"], clean(quiz["title"])]
    if quiz.get("subtitle"):
        words += [clean(part) for part in quiz["subtitle"].split("·")]
    out, used = [], 0
    for w in dict.fromkeys(t for t in words if t):  # keep order, drop repeats
        if used + len(w) > MAX_TAGS_CHARS:
            break
        out.append(w)
        used += len(w)
    return out


def video_body(quiz: dict, privacy: str = "public", brand: dict | None = None) -> dict:
    """The request body for videos.insert."""
    return {
        "snippet": {
            "title": video_title(quiz),
            "description": description(quiz, brand),
            "tags": tags(quiz, brand),
            "categoryId": CATEGORY_EDUCATION,
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
            "embeddable": True,
        },
    }
