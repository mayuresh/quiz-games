"""Publish rendered quiz videos to YouTube and keep them in a playlist.

Usage:
    python publisher/upload.py playlists
        List your channel's playlists.
    python publisher/upload.py adopt --playlist "<title or id>" AAA-0004 AAA-0005 ...
        Record videos you uploaded by hand (matched to these quizzes by title or chapter);
        shows the matches and writes nothing unless you add --yes.
    python publisher/upload.py upload --playlist "<title or id>" AAA-0012 AAA-0013 ... [--dry-run]
        Upload each quiz's video (public, not made for kids), add it to the playlist, log it.
        Quizzes already in the log are skipped. --create-playlist makes the playlist if missing.
    python publisher/upload.py status [IDs...]
        Which quizzes are rendered and uploaded.

Everything uploaded or adopted is recorded in uploads.csv in the library folder (kept in git).
Video tags and hashtags come from the library's brand/brand.json, if it has one.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so this works when run as a plain script

from content.library import brand, library_dir, show  # noqa: E402
from content.quiz_ids import quiz_path, read_index  # noqa: E402
from content.validate import validate_file  # noqa: E402
from publisher import log, metadata, youtube  # noqa: E402
from publisher.youtube import PublishError  # noqa: E402

NOT_REVIEWED = "Not yet reviewed by the owner"


def video_path(quiz_id: str, orientation: str) -> Path:
    """Where render.py puts the video: output/<ID>/ in the library."""
    return library_dir() / "output" / quiz_id / f"{quiz_id}-{orientation}.mp4"


def load_quiz(quiz_id: str) -> dict:
    return json.loads(quiz_path(quiz_id).read_text(encoding="utf-8"))


def is_reviewed(quiz_id: str) -> bool:
    readme = quiz_path(quiz_id).with_name("README.md")
    return not (readme.exists() and NOT_REVIEWED in readme.read_text(encoding="utf-8"))


# ----- matching hand-uploaded videos to quizzes (pure, tested) ----------------------

def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower().replace("&", "and"))


def _chapter(text: str) -> str | None:
    m = re.search(r"\b(?:chapter|ch)\.?\s*(\d+)\b", text, re.I)
    return m.group(1) if m else None


def match_videos(videos: list[dict], quizzes: dict[str, dict]) -> tuple[dict[str, dict], list[str]]:
    """Pair playlist videos with quizzes. Returns ({quiz_id: video}, problems).

    A video matches a quiz if its title contains the quiz title, or names the same
    chapter as the quiz's subtitle. Anything ambiguous or unmatched is a problem,
    and the caller must not record anything while there are problems.
    """
    matches: dict[str, dict] = {}
    problems: list[str] = []
    for v in videos:
        hits = [qid for qid, q in quizzes.items()
                if _key(q["title"]) in _key(v["title"])
                or (_chapter(q.get("subtitle", "")) and _chapter(q.get("subtitle", "")) == _chapter(v["title"]))]
        if len(hits) == 1:
            if hits[0] in matches:
                problems.append(f"{hits[0]} matches two videos: '{matches[hits[0]]['title']}' and '{v['title']}'")
            matches[hits[0]] = v
        elif len(hits) > 1:
            problems.append(f"'{v['title']}' matches several quizzes: {', '.join(hits)}")
    for qid in quizzes:
        if qid not in matches:
            problems.append(f"{qid} ({quizzes[qid]['title']}): no video in the playlist matches")
    return matches, problems


# ----- commands ---------------------------------------------------------------------------

def cmd_playlists(args, yt) -> int:
    for p in youtube.my_playlists(yt):
        print(f"{p['id']}  {p['count']:>3} videos  {p['title']}")
    return 0


def cmd_adopt(args, yt) -> int:
    rows = log.read_log()
    already = [q for q in args.quizzes if log.find(q, args.orientation, rows)]
    if already:
        print(f"Already in the log, leave them out: {', '.join(already)}")
        return 1
    pid = youtube.resolve_playlist(yt, args.playlist)
    matches, problems = match_videos(youtube.playlist_videos(yt, pid), {q: load_quiz(q) for q in args.quizzes})
    for qid in args.quizzes:
        if qid in matches:
            print(f"{qid}  ->  {matches[qid]['video_id']}  {matches[qid]['title']}")
    for p in problems:
        print(f"  ! {p}")
    if problems:
        print("Nothing recorded. Fix the titles on YouTube or adopt fewer quizzes, then try again.")
        return 1
    if not args.yes:
        print("Check the matches above, then run the same command with --yes to record them.")
        return 0
    today = dt.date.today().isoformat()
    for qid in args.quizzes:
        log.append({"quiz_id": qid, "orientation": args.orientation, "video_id": matches[qid]["video_id"],
                    "playlist_id": pid, "date": today, "how": "adopted"})
    print(f"Recorded {len(args.quizzes)} videos in {show(log.log_path())}.")
    return 0


def plan_uploads(args) -> list[tuple[str, Path, dict]]:
    """Check everything before uploading anything. Returns [(quiz_id, file, body)] still to upload."""
    rows = log.read_log()
    branding = brand()
    todo, errors = [], []
    for qid in args.quizzes:
        if log.find(qid, args.orientation, rows):
            print(f"{qid}: already on YouTube (in the log), skipped")
            continue
        path = video_path(qid, args.orientation)
        if not quiz_path(qid).exists():
            errors.append(f"{qid}: no such quiz")
            continue
        errs = validate_file(quiz_path(qid))
        if errs:
            errors.append(f"{qid}: not a valid quiz ({errs[0]})")
        if not path.exists():
            errors.append(f"{qid}: not rendered yet ({show(path)} missing)")
        if not is_reviewed(qid) and not args.allow_unreviewed:
            errors.append(f"{qid}: answers not yet reviewed by the owner (its README says so); "
                          "review first, or pass --allow-unreviewed")
        todo.append((qid, path, metadata.video_body(load_quiz(qid), "public", branding)))
    if errors:
        raise PublishError("Nothing uploaded:\n  - " + "\n  - ".join(errors))
    return todo


def cmd_upload(args, yt) -> int:
    todo = plan_uploads(args)
    if args.dry_run or not todo:
        for qid, path, body in todo:
            print(f"--- {qid}  {path.name}\nTitle: {body['snippet']['title']}\n{body['snippet']['description']}\n")
        return 0
    pid = youtube.resolve_playlist(yt, args.playlist, create=args.create_playlist)
    for qid, path, body in todo:
        print(f"{qid}: uploading {path.name} ...")
        video_id = youtube.upload_video(yt, path, body, progress=lambda f: print(f"\r  {f:.0%}", end="", flush=True))
        log.append({"quiz_id": qid, "orientation": args.orientation, "video_id": video_id, "playlist_id": pid,
                    "date": dt.date.today().isoformat(), "how": "uploaded", "file_sha256": log.sha256(path)})
        youtube.add_to_playlist(yt, pid, video_id)
        print(f"\r  https://youtu.be/{video_id}  (added to the playlist)")
    return 0


def cmd_status(args, yt=None) -> int:
    rows = log.read_log()
    ids = args.quizzes or [r["id"] for r in read_index() if r["status"] == "active"]
    for qid in ids:
        entry = log.find(qid, args.orientation, rows)
        rendered = "rendered" if video_path(qid, args.orientation).exists() else "not rendered"
        online = f"https://youtu.be/{entry['video_id']} ({entry['how']})" if entry else "not on YouTube"
        print(f"{qid}  {rendered:<12}  {online}")
    return 0


def main(argv: list[str] | None = None, connect=youtube.connect) -> int:
    parser = argparse.ArgumentParser(description="Publish quiz videos to YouTube.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("playlists", help="list your playlists")
    for name in ("adopt", "upload", "status"):
        p = sub.add_parser(name)
        p.add_argument("quizzes", nargs="*" if name == "status" else "+", metavar="ID")
        p.add_argument("--orientation", choices=["horizontal", "vertical"], default="horizontal")
        if name != "status":
            p.add_argument("--playlist", required=True, help="playlist title or id")
    sub.choices["adopt"].add_argument("--yes", action="store_true", help="record the matches")
    up = sub.choices["upload"]
    up.add_argument("--dry-run", action="store_true", help="show what would be uploaded; do not connect")
    up.add_argument("--create-playlist", action="store_true", help="create the playlist if it does not exist")
    up.add_argument("--allow-unreviewed", action="store_true", help="upload quizzes not yet reviewed by the owner")
    args = parser.parse_args(argv)

    commands = {"playlists": cmd_playlists, "adopt": cmd_adopt, "upload": cmd_upload, "status": cmd_status}
    try:
        if args.command == "status" or (args.command == "upload" and args.dry_run):
            return commands[args.command](args, None)
        return commands[args.command](args, connect())
    except PublishError as e:
        print(e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
