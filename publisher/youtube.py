"""Sign-in and the few YouTube Data API v3 calls the publisher needs.

Every function takes the API client (`yt`) as its first argument, so tests pass
a fake one and never touch the network.

Credentials never go in git:
  YOUTUBE_CLIENT_SECRET  the OAuth client file from Google Cloud
                         (default: secrets/youtube-client-secret.json)
  YOUTUBE_TOKEN          where the sign-in is remembered after the first time
                         (default: secrets/youtube-token.json)
"""

from __future__ import annotations

import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/youtube"]  # upload videos and manage playlists
RETRY_STATUS = {500, 502, 503, 504}


class PublishError(Exception):
    """Something the user can fix (missing client file, file not rendered, ...)."""


def _path(var: str, default: str) -> Path:
    from content.library import load_env

    load_env()  # the variables may be set in .env
    p = Path(os.environ.get(var) or default)
    return p if p.is_absolute() else ROOT / p


def connect():
    """An authorised YouTube client. The first run opens the browser to sign in."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    secret = _path("YOUTUBE_CLIENT_SECRET", "secrets/youtube-client-secret.json")
    token = _path("YOUTUBE_TOKEN", "secrets/youtube-token.json")
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    if not creds or not creds.valid:
        if not secret.exists():
            raise PublishError(f"No OAuth client file at {secret}. See 'Publishing to YouTube' in docs/runbook.html.")
        creds = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES).run_local_server(port=0)
        token.parent.mkdir(parents=True, exist_ok=True)
        token.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def _all_pages(resource, **kwargs) -> list[dict]:
    items, request = [], resource.list(**kwargs)
    while request is not None:
        response = request.execute()
        items += response.get("items", [])
        request = resource.list_next(request, response)
    return items


def my_playlists(yt) -> list[dict]:
    """[{id, title, count}] for the signed-in channel."""
    items = _all_pages(yt.playlists(), part="snippet,contentDetails", mine=True, maxResults=50)
    return [{"id": p["id"], "title": p["snippet"]["title"], "count": p["contentDetails"]["itemCount"]} for p in items]


def playlist_videos(yt, playlist_id: str) -> list[dict]:
    """[{video_id, title, position}] in playlist order."""
    items = _all_pages(yt.playlistItems(), part="snippet", playlistId=playlist_id, maxResults=50)
    return [{"video_id": i["snippet"]["resourceId"]["videoId"], "title": i["snippet"]["title"],
             "position": i["snippet"]["position"]} for i in items]


def resolve_playlist(yt, name_or_id: str, create: bool = False, privacy: str = "public") -> str:
    """Playlist id for an id or an exact title; creates it (by title) only when asked."""
    playlists = my_playlists(yt)
    for p in playlists:
        if name_or_id in (p["id"], p["title"]):
            return p["id"]
    if not create:
        names = ", ".join(f"'{p['title']}'" for p in playlists) or "none"
        raise PublishError(f"No playlist '{name_or_id}' on your channel (you have: {names}).")
    body = {"snippet": {"title": name_or_id}, "status": {"privacyStatus": privacy}}
    return yt.playlists().insert(part="snippet,status", body=body).execute()["id"]


def add_to_playlist(yt, playlist_id: str, video_id: str) -> None:
    body = {"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}}
    yt.playlistItems().insert(part="snippet", body=body).execute()


def upload_video(yt, path: Path, body: dict, progress=None, tries: int = 5, wait: float = 2.0) -> str:
    """Upload in resumable chunks, retrying server hiccups. Returns the new video id."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    media = MediaFileUpload(str(path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response, failures = None, 0
    while response is None:
        try:
            status, response = request.next_chunk()
            failures = 0
            if status and progress:
                progress(status.progress())
        except (HttpError, ConnectionError, TimeoutError) as e:
            code = getattr(getattr(e, "resp", None), "status", None)
            if isinstance(e, HttpError) and "uploadLimitExceeded" in str(e.content or b""):
                raise PublishError(
                    f"YouTube's daily upload limit for your channel is reached, so {path.name} was not uploaded. "
                    "Try again in about 24 hours with the same command: videos already uploaded are "
                    "recorded and will be skipped.") from e
            if isinstance(e, HttpError) and code not in RETRY_STATUS:
                raise PublishError(f"YouTube refused the upload of {path.name}: {e}") from e
            failures += 1
            if failures > tries:
                raise PublishError(f"Upload of {path.name} kept failing: {e}") from e
            time.sleep(wait * 2 ** (failures - 1))
    if "id" not in response:
        raise PublishError(f"Unexpected response uploading {path.name}: {response}")
    return response["id"]
