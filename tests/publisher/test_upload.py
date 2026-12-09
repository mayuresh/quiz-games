"""Upload flow, playlist handling and adopting hand-uploaded videos, with a fake YouTube (issue #35)."""

import json
import shutil
from pathlib import Path

import httplib2
import pytest
from googleapiclient.errors import HttpError

from publisher import log, upload, youtube
from publisher.youtube import PublishError
from fake_youtube import FakeYouTube, item, playlist, status

FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "sample-quiz.json"


@pytest.fixture
def lib(tmp_path, monkeypatch):
    """A tiny quiz library in tmp_path: quizzes, rendered videos and an empty upload log."""
    def add(qid, title="Sample", subtitle=None, rendered=True, reviewed=True):
        q = json.loads(FIXTURE.read_text(encoding="utf-8"))
        q.update(id=qid, title=title)
        if subtitle:
            q["subtitle"] = subtitle
        folder = tmp_path / "quizzes" / qid
        folder.mkdir(parents=True)
        (folder / "quiz.json").write_text(json.dumps(q), encoding="utf-8")
        (folder / "README.md").write_text("ok\n" if reviewed else f"**{upload.NOT_REVIEWED}.**\n", encoding="utf-8")
        if rendered:
            video = upload.video_path(qid, "horizontal")
            video.parent.mkdir(parents=True)
            video.write_bytes(b"not really a video " + qid.encode())
    monkeypatch.setenv("QUIZ_LIBRARY", str(tmp_path))  # quizzes, output/ and uploads.csv all live here
    monkeypatch.setattr(youtube.time, "sleep", lambda s: None)
    return add


def run(argv, yt):
    return upload.main(argv, connect=lambda: yt)


# ----- uploading ---------------------------------------------------------------------------

def test_upload_logs_video_and_adds_it_to_playlist(lib, capsys):
    lib("TST-0001")
    yt = FakeYouTube(playlists=[playlist("PL1", "My quizzes")])
    assert run(["upload", "--playlist", "My quizzes", "TST-0001"], yt) == 0
    (name, video), (name2, added) = yt.calls
    assert name == "videos" and video["body"]["status"]["privacyStatus"] == "public"
    assert name2 == "playlistItems" and added["body"]["snippet"] == {
        "playlistId": "PL1", "resourceId": {"kind": "youtube#video", "videoId": "VID1"}}
    row = log.find("TST-0001", "horizontal", log.read_log())
    assert row["video_id"] == "VID1" and row["how"] == "uploaded" and len(row["file_sha256"]) == 64
    assert "https://youtu.be/VID1" in capsys.readouterr().out


def test_logged_quiz_is_never_uploaded_again(lib):
    lib("TST-0001")
    log.append({"quiz_id": "TST-0001", "orientation": "horizontal", "video_id": "OLD"})
    yt = FakeYouTube(playlists=[playlist("PL1", "My quizzes")])
    assert run(["upload", "--playlist", "PL1", "TST-0001"], yt) == 0
    assert yt.calls == []


def test_one_bad_quiz_stops_the_whole_upload(lib, capsys):
    lib("TST-0001")
    lib("TST-0002", rendered=False)
    lib("TST-0003", reviewed=False)
    yt = FakeYouTube(playlists=[playlist("PL1", "My quizzes")])
    assert run(["upload", "--playlist", "PL1", "TST-0001", "TST-0002", "TST-0003", "TST-0009"], yt) == 1
    out = capsys.readouterr().out
    assert "TST-0002: not rendered yet" in out and "TST-0003: answers not yet reviewed" in out
    assert "TST-0009: no such quiz" in out
    assert yt.calls == [] and log.read_log() == []


def test_allow_unreviewed(lib):
    lib("TST-0003", reviewed=False)
    yt = FakeYouTube(playlists=[playlist("PL1", "My quizzes")])
    assert run(["upload", "--playlist", "PL1", "--allow-unreviewed", "TST-0003"], yt) == 0
    assert log.find("TST-0003", "horizontal", log.read_log())


def test_dry_run_does_not_connect(lib, capsys):
    lib("TST-0001", title="Optics")
    def no_connect():
        raise AssertionError("dry run must not sign in")
    assert upload.main(["upload", "--playlist", "PL1", "--dry-run", "TST-0001"], connect=no_connect) == 0
    assert "Title: Optics Quiz" in capsys.readouterr().out


def test_missing_playlist_is_an_error_unless_created(lib):
    lib("TST-0001")
    yt = FakeYouTube(playlists=[playlist("PL1", "Other")])
    assert run(["upload", "--playlist", "New list", "TST-0001"], yt) == 1
    assert yt.calls == []
    assert run(["upload", "--playlist", "New list", "--create-playlist", "TST-0001"], yt) == 0
    assert yt.calls[0][0] == "playlists" and yt.calls[0][1]["body"]["status"]["privacyStatus"] == "public"


# ----- retries -----------------------------------------------------------------------------

def http_error(code, content=b"{}"):
    return HttpError(httplib2.Response({"status": code}), content)


def test_upload_retries_server_errors(tmp_path, monkeypatch):
    monkeypatch.setattr(youtube.time, "sleep", lambda s: None)
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    seen = []
    yt = FakeYouTube(upload_steps=[http_error(503), ConnectionError(), (status(0.5), None), (None, {"id": "V"})])
    assert youtube.upload_video(yt, f, {}, progress=seen.append) == "V"
    assert seen == [0.5]


def test_upload_gives_up_on_client_errors_and_persistent_failures(tmp_path, monkeypatch):
    monkeypatch.setattr(youtube.time, "sleep", lambda s: None)
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    with pytest.raises(PublishError, match="refused"):
        youtube.upload_video(FakeYouTube(upload_steps=[http_error(403)]), f, {})
    with pytest.raises(PublishError, match="kept failing"):
        youtube.upload_video(FakeYouTube(upload_steps=[http_error(500)] * 3), f, {}, tries=2)


def test_daily_upload_limit_is_explained(tmp_path):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    limit = http_error(400, b'{"error": {"errors": [{"reason": "uploadLimitExceeded"}]}}')
    with pytest.raises(PublishError, match="daily upload limit.*24 hours"):
        youtube.upload_video(FakeYouTube(upload_steps=[limit]), f, {})


# ----- adopting videos uploaded by hand ----------------------------------------------------

def test_match_by_title_or_chapter():
    quizzes = {"A": {"title": "Electric Charges and Fields", "subtitle": "Physics · Chapter 1"},
               "B": {"title": "Current Electricity", "subtitle": "Physics · Chapter 3"}}
    videos = [{"video_id": "v1", "title": "Electric charges & fields quiz"},
              {"video_id": "v3", "title": "Class 12 Physics Ch 3"}]
    matches, problems = upload.match_videos(videos, quizzes)
    assert problems == []
    assert matches == {"A": videos[0], "B": videos[1]}


def test_ambiguous_or_missing_matches_are_problems():
    quizzes = {"A": {"title": "Optics", "subtitle": "Chapter 9"}, "B": {"title": "Ray Optics", "subtitle": "Chapter 9"}}
    matches, problems = upload.match_videos([{"video_id": "v", "title": "Ray Optics"}], quizzes)
    assert any("several quizzes" in p for p in problems)
    _, problems = upload.match_videos([], {"A": {"title": "Optics"}})
    assert problems == ["A (Optics): no video in the playlist matches"]


def test_adopt_shows_matches_and_records_only_with_yes(lib, capsys):
    lib("TST-0001", title="Alpha", subtitle="Book · Chapter 1")
    lib("TST-0002", title="Beta", subtitle="Book · Chapter 2")
    yt = FakeYouTube(playlists=[playlist("PL1", "Quiz list", 2)],
                     playlist_items=[item("v1", "Alpha | Chapter 1"), item("v2", "Chapter 2: Beta")])
    assert run(["adopt", "--playlist", "Quiz list", "TST-0001", "TST-0002"], yt) == 0
    assert "TST-0002  ->  v2" in capsys.readouterr().out
    assert log.read_log() == []
    assert run(["adopt", "--playlist", "Quiz list", "--yes", "TST-0001", "TST-0002"], yt) == 0
    rows = log.read_log()
    assert [(r["quiz_id"], r["video_id"], r["how"], r["playlist_id"]) for r in rows] == [
        ("TST-0001", "v1", "adopted", "PL1"), ("TST-0002", "v2", "adopted", "PL1")]
    assert yt.calls == []  # nothing uploaded or changed on YouTube


def test_adopt_records_nothing_when_a_quiz_is_unmatched(lib):
    lib("TST-0001", title="Alpha")
    lib("TST-0002", title="Beta")
    yt = FakeYouTube(playlists=[playlist("PL1", "Quiz list")], playlist_items=[item("v1", "Alpha")])
    assert run(["adopt", "--playlist", "PL1", "--yes", "TST-0001", "TST-0002"], yt) == 1
    assert log.read_log() == []


def test_status_needs_no_sign_in(lib, capsys):
    lib("TST-0001")
    log.append({"quiz_id": "TST-0001", "orientation": "horizontal", "video_id": "V", "how": "adopted"})
    assert upload.main(["status", "TST-0001"], connect=None) == 0
    assert "https://youtu.be/V (adopted)" in capsys.readouterr().out


def test_playlists_follow_every_page():
    yt = FakeYouTube()
    yt.pages["playlists"] = [[playlist("P1", "one", 3)], [playlist("P2", "two", 5)]]
    assert youtube.my_playlists(yt) == [{"id": "P1", "title": "one", "count": 3}, {"id": "P2", "title": "two", "count": 5}]
