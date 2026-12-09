"""What each video says about itself on YouTube (issue #35)."""

import json
from pathlib import Path

from publisher import log, metadata

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "sample-quiz.json"


def quiz(**changes):
    q = json.loads(FIXTURE.read_text(encoding="utf-8"))
    q.update(changes)
    return q


def test_title_includes_subtitle_when_it_fits():
    assert metadata.video_title(quiz(title="Optics", subtitle="Physics · Chapter 9")) == "Optics | Physics · Chapter 9 Quiz"


def test_title_drops_subtitle_when_too_long_and_never_exceeds_limit():
    t = metadata.video_title(quiz(title="T" * 60, subtitle="S" * 60))
    assert t == "T" * 60 + " Quiz"
    assert len(metadata.video_title(quiz(title="T" * 200))) == metadata.MAX_TITLE


def test_angle_brackets_are_replaced():
    q = quiz(title="a < b > c")
    assert "<" not in metadata.video_title(q) and ">" not in metadata.description(q)


def test_description_counts_questions_and_lists_sources():
    q = quiz(subtitle="Book · Ch 1", allowedSources=["https://example.org/book.pdf"], settings={"countdownSeconds": 5})
    d = metadata.description(q)
    assert d.startswith(f"{q['title']}: a 10-question quiz on Book · Ch 1.")
    assert "5-second countdown" in d
    assert "https://example.org/book.pdf" in d


def test_description_carries_the_attribution():
    q = quiz(attribution="Based on Example Course slides (CC BY-NC-ND).")
    assert "Based on Example Course slides (CC BY-NC-ND)." in metadata.description(q)
    assert "Based on" not in metadata.description(quiz())


BRAND = {"tags": ["quiz", "My Channel"], "hashtags": ["#quiz", "#MyChannel"]}


def test_tags_and_hashtags_come_from_the_library_brand():
    q = quiz(title="Planets")
    assert metadata.tags(q, BRAND)[:3] == ["quiz", "My Channel", "Planets"]
    assert metadata.description(q, BRAND).endswith("#quiz #MyChannel")
    # Without brand settings: plain defaults, no channel name.
    assert metadata.tags(q) == ["quiz", "Planets"]
    assert metadata.description(q).endswith("#quiz")


def test_tags_are_unique_and_within_youtube_limit():
    t = metadata.tags(quiz(title="quiz", subtitle="A · B"), BRAND)
    assert t == ["quiz", "My Channel", "A", "B"]
    long = metadata.tags(quiz(subtitle=" · ".join("x" * 100 + str(i) for i in range(10))))
    assert sum(map(len, long)) <= metadata.MAX_TAGS_CHARS


def test_video_body_is_public_education_not_for_kids():
    body = metadata.video_body(quiz())
    assert body["status"]["privacyStatus"] == "public"
    assert body["status"]["selfDeclaredMadeForKids"] is False
    assert body["snippet"]["categoryId"] == "27"


def test_log_round_trip(tmp_path):
    path = tmp_path / "uploads.csv"
    assert log.read_log(path) == []
    log.append({"quiz_id": "TST-0001", "orientation": "horizontal", "video_id": "abc"}, path)
    log.append({"quiz_id": "TST-0002", "orientation": "vertical", "video_id": "def"}, path)
    rows = log.read_log(path)
    assert log.find("TST-0002", "vertical", rows)["video_id"] == "def"
    assert log.find("TST-0002", "horizontal", rows) is None
    assert path.read_text(encoding="utf-8").count("quiz_id") == 1  # header written once


def test_sha256(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"abc")
    assert log.sha256(f) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
