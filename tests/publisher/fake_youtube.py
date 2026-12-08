"""A stand-in for the YouTube API client: records calls, never touches the network."""


class _Request:
    def __init__(self, response=None, chunks=None):
        self.response, self.chunks = response, chunks

    def execute(self):
        return self.response

    def next_chunk(self):
        step = self.chunks.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class _Status:
    def __init__(self, p):
        self.p = p

    def progress(self):
        return self.p


class _Resource:
    def __init__(self, fake, name):
        self.fake, self.name = fake, name

    def list(self, **kwargs):
        pages = self.fake.pages[self.name]
        return _Request({"items": pages[0]}) if pages else _Request({"items": []})

    def list_next(self, request, response):
        pages = self.fake.pages[self.name]
        i = next((n for n, p in enumerate(pages) if p is response["items"]), None)
        return _Request({"items": pages[i + 1]}) if i is not None and i + 1 < len(pages) else None

    def insert(self, **kwargs):
        self.fake.calls.append((self.name, kwargs))
        if self.name == "videos":
            return _Request(chunks=self.fake.upload_steps)
        return _Request({"id": f"new-{self.name}-{len(self.fake.calls)}"})


class FakeYouTube:
    def __init__(self, playlists=(), playlist_items=(), upload_steps=None):
        self.pages = {"playlists": [list(playlists)] if playlists else [], "playlistItems": [list(playlist_items)] if playlist_items else []}
        self.upload_steps = upload_steps if upload_steps is not None else [(_Status(0.5), None), (None, {"id": "VID1"})]
        self.calls = []

    def playlists(self):
        return _Resource(self, "playlists")

    def playlistItems(self):
        return _Resource(self, "playlistItems")

    def videos(self):
        return _Resource(self, "videos")


def playlist(pid, title, count=0):
    return {"id": pid, "snippet": {"title": title}, "contentDetails": {"itemCount": count}}


def item(video_id, title, position=0):
    return {"snippet": {"title": title, "position": position, "resourceId": {"videoId": video_id}}}


status = _Status
