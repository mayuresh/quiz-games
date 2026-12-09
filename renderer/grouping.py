"""How quizzes are grouped on the quiz site, shared by the quiz pages and the site pages.

A quiz's group is the part of its subtitle before " · " ("NCERT Class 12 Chemistry · Unit 9"
-> group "NCERT Class 12 Chemistry", detail "Unit 9"). Each group has its own page, named
after the group: "ncert-class-12-chemistry.html". Renaming the subtitle renames the page.
Quizzes without a subtitle have no group.
"""

from __future__ import annotations

import re
import unicodedata

NO_GROUP = "More quizzes"  # heading for quizzes without a group
HOME_PAGE = "index.html"
# "Group · detail"; en/em dashes and a bar are accepted too.
GROUP_SEPARATOR = re.compile(r"\s+[·–—|]\s+")


def split_subtitle(subtitle: str | None) -> tuple[str | None, str]:
    """(group, detail): ('NCERT Class 12 Chemistry', 'Unit 9'); (None, '') without a subtitle."""
    if not subtitle or not subtitle.strip():
        return None, ""
    parts = GROUP_SEPARATOR.split(subtitle.strip(), maxsplit=1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def group_file(group: str) -> str:
    """The group page's file name: lower case, words joined by hyphens, e.g. 'ncert-class-12-chemistry.html'."""
    # Letters, combining marks and digits of any language are kept: Hindi vowel signs
    # (ि ं ्) are marks, which a plain \w regex would wrongly treat as separators.
    kept = "".join(c if unicodedata.category(c)[0] in "LMN" else "-" for c in group.lower())
    slug = re.sub(r"-+", "-", kept).strip("-") or "group"
    if slug == "index":  # never overwrite the home page
        slug = "index-quizzes"
    return f"{slug}.html"
