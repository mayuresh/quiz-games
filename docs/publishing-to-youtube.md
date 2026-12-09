# Publishing to YouTube (optional)

`publisher/upload.py` uploads rendered videos to your YouTube channel and adds them to a playlist.
Videos are uploaded as **public**, **not made for kids**, category **Education**. The title, description
and tags come from the quiz, plus the tags and hashtags in your library's `brand/brand.json`.

Every video is recorded in your library's `uploads.csv`. That record stops a video being uploaded twice:
a quiz already in it is always skipped. If your library is in git, commit `uploads.csv` after uploading
so the record is backed up.

## One-time setup

YouTube only accepts uploads from programs you have authorised, so you create your own private
"app" in Google Cloud. This is free and takes about 15 minutes.

1. Open [Google Cloud Console](https://console.cloud.google.com/), signed in with the Google account that
   owns your channel, and **create a project** (any name, e.g. *Quiz publisher*).
2. **APIs & Services → Library → YouTube Data API v3 → Enable.**
3. **Google Auth Platform** (the OAuth consent screen) **→ Get started**: enter an app name and your email,
   and choose audience **External**. Then **Audience → Test users → add** your own Google account.
4. **Clients → Create client →** application type **Desktop app → Create**, then download the JSON file.
   Save it in the project folder as `secrets/youtube-client-secret.json`.
   The `secrets/` folder is ignored by git: **never commit or share this file.**
5. Sign in:
   ```bash
   python publisher/upload.py playlists
   ```
   Your browser opens. Choose your account (and channel, if asked), accept the *"Google hasn't verified
   this app"* warning (it's your own app), and allow access. The sign-in is saved in
   `secrets/youtube-token.json`, and the command lists your playlists with their IDs.

To keep these two files elsewhere, set `YOUTUBE_CLIENT_SECRET` and `YOUTUBE_TOKEN` in `.env`
(see `.env.example`).

## Uploading

```bash
python publisher/upload.py status                                   # what's rendered, what's online
python publisher/upload.py upload --playlist "My Quizzes" AAA-0001 AAA-0002 --dry-run   # preview titles and descriptions
python publisher/upload.py upload --playlist "My Quizzes" AAA-0001 AAA-0002             # upload
```

- `--playlist` takes the playlist's exact title or its ID. Add `--create-playlist` to create it if it
  doesn't exist.
- `--orientation vertical` uploads the 9:16 videos instead.
- **All or nothing:** if any quiz in the list isn't rendered, isn't valid, or is marked
  `Not yet reviewed by the owner` in its README, nothing is uploaded. To upload unreviewed quizzes
  anyway, add `--allow-unreviewed`.
- Each video's link is printed as it finishes. If a run stops part-way, run the same command again:
  finished videos are in the record and are skipped.

## Videos you uploaded by hand

To record videos already on YouTube without uploading them again:

```bash
python publisher/upload.py adopt --playlist "My Quizzes" AAA-0001 AAA-0002
```

This matches the playlist's videos to the quizzes by title (or by chapter number in the subtitle) and shows
the pairs. Nothing is saved until you run the same command again with `--yes`. If any quiz is unmatched or
ambiguous, nothing is saved.

## Limits and problems

- YouTube allows about **100 uploads a day** per Google Cloud project, and about 200 playlist additions a day.
- **"daily upload limit for your channel is reached"** (YouTube's `uploadLimitExceeded`): YouTube caps how many
  videos a channel may upload in a day, and the cap can be low for new or unverified channels (verifying your
  phone number at [youtube.com/verify](https://www.youtube.com/verify) can help). Wait about 24 hours and run the
  same command again; videos already uploaded are skipped.
- **`No OAuth client file`**: do the one-time setup; the file must be at `secrets/youtube-client-secret.json`.
- **`invalid_grant` or "token has been expired or revoked"**: while your Google app is in testing,
  sign-ins last about 7 days. Delete `secrets/youtube-token.json` and run `python publisher/upload.py playlists`
  to sign in again.
- **Uploaded video stuck as private**: YouTube can lock videos uploaded through an unverified Google Cloud
  project to private. Check YouTube Studio. If so, the project needs Google's API audit, or publish those
  videos by hand in Studio.
