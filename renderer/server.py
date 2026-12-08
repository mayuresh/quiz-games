"""Tiny local web server for the quiz page.

The browser can't load fonts or quiz JSON reliably from file:// URLs, so the
preview and the renderer serve the project folder over http://127.0.0.1 on a
random free port. It listens on this machine only.
"""

from __future__ import annotations

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent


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


def start_server(root: Path = ROOT) -> tuple[ThreadingHTTPServer, str]:
    """Start serving `root` in a background thread. Returns (server, base_url)."""
    handler = functools.partial(_QuietHandler, directory=str(root))
    httpd = _Server(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


def page_url(base_url: str, quiz_path: Path, orientation: str, preview: bool = False) -> str:
    """URL of the quiz page showing `quiz_path` (which must be inside the project)."""
    rel = Path(quiz_path).resolve().relative_to(ROOT).as_posix()
    query = {"quiz": "/" + rel, "orientation": orientation}
    if preview:
        query["preview"] = "1"
    return f"{base_url}/renderer/web/index.html?{urlencode(query)}"
