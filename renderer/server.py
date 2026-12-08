"""Tiny local web server for the quiz page.

The browser can't load fonts or quiz JSON reliably from file:// URLs, so the
preview and the renderer serve the project folder over http://127.0.0.1 on a
random free port. It listens on this machine only.

The quiz library (content/library.py) is served under /library/, wherever it
is on disk, so a library outside the project folder works too.
"""

from __future__ import annotations

import functools
import posixpath
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlencode, urlsplit

from content.library import ROOT, library_dir, logo_path

LIBRARY_URL = "/library/"


class _QuietHandler(SimpleHTTPRequestHandler):
    # Fixed types: Windows can report wrong ones (e.g. .js as text/plain) from the registry.
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".html": "text/html",
        ".js": "text/javascript",
        ".css": "text/css",
        ".json": "application/json",
        ".ttf": "font/ttf",
    }

    library: Path = ROOT / "library"

    def translate_path(self, path):
        # /library/... comes from the library folder. ".." is resolved first (as the
        # base class does), so a request cannot climb out of either folder.
        clean = posixpath.normpath(unquote(urlsplit(path).path))
        local = Path(super().translate_path(path))
        if clean.startswith(LIBRARY_URL):
            return str(self.library / local.relative_to(Path(self.directory) / "library"))
        return str(local)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # always serve the latest edits
        super().end_headers()

    def log_message(self, format, *args):  # keep the terminal quiet
        pass


class _Server(ThreadingHTTPServer):
    # Python's default backlog is 5 waiting connections. The renderer opens many
    # browsers at once, and refused connections left pages without their scripts.
    request_queue_size = 256
    daemon_threads = True


def start_server(root: Path = ROOT, library: Path | None = None) -> tuple[ThreadingHTTPServer, str]:
    """Start serving `root`, and the library under /library/, in a background thread. Returns (server, base_url)."""
    lib = Path(library) if library is not None else library_dir()
    handler = functools.partial(type("_Handler", (_QuietHandler,), {"library": lib}), directory=str(root))
    httpd = _Server(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def url_path(path: Path, library: Path | None = None) -> str:
    """The server's path for a file in the library or the project folder; ValueError for anything else."""
    path, lib = Path(path).resolve(), (Path(library) if library is not None else library_dir()).resolve()
    if path.is_relative_to(lib):
        return LIBRARY_URL + path.relative_to(lib).as_posix()
    if path.is_relative_to(ROOT):
        return "/" + path.relative_to(ROOT).as_posix()
    raise ValueError(f"{path} must be inside the quiz library ({lib}) or the project folder ({ROOT})")


_LIBRARY_LOGO = object()


def page_url(base_url: str, quiz_path: Path, orientation: str, preview: bool = False,
             logo=_LIBRARY_LOGO, library: Path | None = None) -> str:
    """URL of the quiz page showing `quiz_path`.

    The logo is the library's brand/logo.png if it has one; pass a path to use
    another image, or None for no logo.
    """
    if logo is _LIBRARY_LOGO:
        logo = logo_path(library)
    query = {"quiz": url_path(quiz_path, library), "orientation": orientation}
    if logo is not None:
        query["logo"] = url_path(logo, library)
    if preview:
        query["preview"] = "1"
    return f"{base_url}/renderer/web/index.html?{urlencode(query)}"
