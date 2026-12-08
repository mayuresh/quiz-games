"""Render a quiz to an MP4 video.

Usage:
    python renderer/render.py AAA-0001                         # horizontal (16:9)
    python renderer/render.py AAA-0001 --orientation vertical  # 9:16
    python renderer/render.py AAA-0001 --both
    python renderer/render.py AAA-0001 --workers 4             # parallel browsers

Output: output/<ID>/<ID>-<orientation>.mp4 in the quiz library (H.264 + AAC, 30 fps),
e.g. library/output/AAA-0001/AAA-0001-horizontal.mp4.

How it works:
  1. The quiz is validated, and the quiz page reports its length and sound cues.
  2. The frames are split into contiguous chunks, one per worker. Each worker
     runs its own headless Chromium, draws every frame with Quiz.renderFrame(t),
     captures it as a JPEG and pipes it straight into its own ffmpeg, which
     encodes that chunk. (Frames are order-independent, so this is safe.)
  3. ffmpeg joins the chunks without re-encoding and adds the synthesized
     sound track built from the page's own timeline.
The video is written under a temporary name and renamed only on success.
"""

from __future__ import annotations

import argparse
import base64
import json
import multiprocessing
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so this works when run as a plain script

from content.quiz_ids import is_valid_id, resolve_quiz  # noqa: E402
from content.validate import validate_file  # noqa: E402
from renderer import audio  # noqa: E402
from content.library import library_dir  # noqa: E402
from renderer.server import page_url, start_server, url_path  # noqa: E402

FPS = 30
VIEWPORTS = {"horizontal": (1920, 1080), "vertical": (1080, 1920)}
JPEG_QUALITY = 95  # visually lossless; the video is H.264-compressed anyway
DEFAULT_WORKERS = 4  # see docs/runbook.html for the measurement behind this
# One encoding for every chunk, so they can be joined without re-encoding.
# Chrome's JPEGs are full-range BT.601 colour. HD players expect TV-range BT.709,
# so convert and label the video as such. accurate_rnd matters: without it the
# whole picture comes out about 3 levels darker than the page.
COLOR_FILTER = ("scale=in_range=full:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709"
                ":flags=accurate_rnd+full_chroma_int,format=yuv420p,"
                "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709")
X264_ARGS = ["-vf", COLOR_FILTER, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]


class RenderError(Exception):
    """Something the user can fix (missing ffmpeg, invalid quiz, ...)."""


# ----- small pure helpers (tested directly) --------------------------------------

def frame_count(duration: float) -> int:
    """Number of frames in a video `duration` seconds long."""
    return round(duration * FPS)


def frame_ranges(total: int, workers: int) -> list[tuple[int, int]]:
    """Split frames 0..total-1 into at most `workers` contiguous [start, end) ranges."""
    workers = max(1, min(workers, total))
    base, extra = divmod(total, workers)
    ranges, start = [], 0
    for i in range(workers):
        end = start + base + (1 if i < extra else 0)
        ranges.append((start, end))
        start = end
    return ranges


def find_tool(name: str) -> str:
    """Path of ffmpeg / ffprobe: $FFMPEG's folder, then PATH, then the winget links folder."""
    candidates = []
    if os.environ.get("FFMPEG"):
        candidates.append(Path(os.environ["FFMPEG"]).with_name(name + Path(os.environ["FFMPEG"]).suffix))
    found = shutil.which(name)
    if found:
        candidates.append(Path(found))
    if os.environ.get("LOCALAPPDATA"):
        candidates.append(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet" / "Links" / f"{name}.exe")
    for c in candidates:
        if c.is_file():
            return str(c)
    raise RenderError(f"{name} not found. Install it (Windows: winget install Gyan.FFmpeg) "
                      f"or set FFMPEG to the full path of ffmpeg.")


# ----- worker: capture and encode one chunk ----------------------------------------

_progress = None  # shared frame counter, set in each worker process


def _init_worker(counter) -> None:
    global _progress
    _progress = counter


def _open_quiz_page(browser, url: str, orientation: str):
    w, h = VIEWPORTS[orientation]
    page = browser.new_page(viewport={"width": w, "height": h})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    info = page.evaluate("Quiz.whenReady()")
    if errors or not info:
        raise RenderError(f"The quiz page failed to load: {errors or 'no quiz data'}")
    return page, info


def _page_info(url: str, orientation: str) -> dict:
    """The quiz's {duration, events}, as reported by the page itself."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            return _open_quiz_page(browser, url, orientation)[1]
        finally:
            browser.close()


def _encode_chunk(url: str, orientation: str, start: int, end: int, out: str, ffmpeg: str) -> str:
    from playwright.sync_api import sync_playwright

    cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
           "-c:v", "mjpeg", "-i", "-", *X264_ARGS, out]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page, _ = _open_quiz_page(browser, url, orientation)
            cdp = page.context.new_cdp_session(page)
            enc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                for n in range(start, end):
                    page.evaluate("t => Quiz.renderFrame(t)", n / FPS)
                    shot = cdp.send("Page.captureScreenshot", {
                        "format": "jpeg", "quality": JPEG_QUALITY, "optimizeForSpeed": True})
                    enc.stdin.write(base64.b64decode(shot["data"]))
                    if _progress is not None:
                        with _progress.get_lock():
                            _progress.value += 1
            finally:
                enc.stdin.close()
                err = enc.stderr.read().decode(errors="replace")
                enc.wait()
            if enc.returncode != 0:
                raise RenderError(f"ffmpeg failed encoding frames {start}-{end - 1}: {err}")
        finally:
            browser.close()
    return out


# ----- the whole render -------------------------------------------------------------

@dataclass
class RenderResult:
    path: Path
    duration: float
    frames: int
    workers: int
    capture_seconds: float
    total_seconds: float


def render(quiz_path: Path, orientation: str = "horizontal", workers: int = DEFAULT_WORKERS,
           output_dir: Path | None = None, show_progress: bool = False) -> RenderResult:
    """Render `quiz_path` to an MP4 and return where it went and how long it took."""
    started = time.perf_counter()
    quiz_path = Path(quiz_path).resolve()
    errors = validate_file(quiz_path)
    if errors:
        raise RenderError(f"{quiz_path} is not a valid quiz:\n  - " + "\n  - ".join(errors))
    try:
        url_path(quiz_path)
    except ValueError as e:
        raise RenderError(str(e)) from None
    ffmpeg = find_tool("ffmpeg")

    quiz_id = json.loads(quiz_path.read_text(encoding="utf-8"))["id"]
    out_dir = Path(output_dir) if output_dir else library_dir() / "output" / quiz_id
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / f"{quiz_id}-{orientation}.mp4"

    httpd, base = start_server()
    work = Path(tempfile.mkdtemp(prefix=f".{quiz_id}-{orientation}-", dir=out_dir))
    try:
        url = page_url(base, quiz_path, orientation)
        # All browser work happens in worker processes, never in this one.
        with ProcessPoolExecutor(1, mp_context=multiprocessing.get_context("spawn")) as pool:  # ask the page for its length and sound cues
            info = pool.submit(_page_info, url, orientation).result()
        total = frame_count(info["duration"])
        ranges = frame_ranges(total, workers)

        # Capture + encode the chunks in parallel.
        cap_start = time.perf_counter()
        counter = multiprocessing.get_context("spawn").Value("i", 0)
        chunks = [str(work / f"chunk{i:02d}.mp4") for i in range(len(ranges))]
        with ProcessPoolExecutor(len(ranges), mp_context=multiprocessing.get_context("spawn"),
                                 initializer=_init_worker, initargs=(counter,)) as pool:
            futures = [pool.submit(_encode_chunk, url, orientation, s, e, c, ffmpeg)
                       for (s, e), c in zip(ranges, chunks)]
            while not all(f.done() for f in futures):
                if show_progress:
                    done = counter.value
                    el = time.perf_counter() - cap_start
                    print(f"\r  frames {done}/{total}  ({done / el if el else 0:.1f} frames/s)",
                          end="", flush=True)
                time.sleep(0.5)
            for f in futures:
                f.result()  # re-raise any worker error
        capture_seconds = time.perf_counter() - cap_start
        if show_progress:
            print(f"\r  frames {total}/{total} captured in {capture_seconds:.1f} s"
                  f" ({total / capture_seconds:.1f} frames/s)      ")

        # Sound track exactly as long as the video.
        wav = work / "audio.wav"
        audio.write_wav(wav, audio.build_track(info["events"], total / FPS))

        # Join the chunks (no re-encode) and add the sound.
        concat = work / "chunks.txt"
        concat.write_text("".join(f"file '{Path(c).as_posix()}'\n" for c in chunks), encoding="utf-8")
        partial = work / f"{quiz_id}-{orientation}.partial.mp4"
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat),
               "-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(partial)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RenderError(f"ffmpeg failed joining the video: {res.stderr}")
        os.replace(partial, final)
    finally:
        httpd.shutdown()
        shutil.rmtree(work, ignore_errors=True)

    return RenderResult(final, total / FPS, total, len(ranges), capture_seconds,
                        time.perf_counter() - started)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a quiz to an MP4 video.")
    parser.add_argument("quiz", help="quiz ID (e.g. AAA-0001) or path to a quiz JSON file")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--orientation", choices=list(VIEWPORTS), default="horizontal")
    group.add_argument("--both", action="store_true", help="render horizontal and vertical")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS,
                        help=f"parallel browsers (default {DEFAULT_WORKERS})")
    args = parser.parse_args(argv)

    quiz = resolve_quiz(args.quiz)
    if is_valid_id(args.quiz) and not quiz.exists():
        print(f"No quiz with ID {args.quiz} (looked for {quiz}).")
        return 1
    orientations = list(VIEWPORTS) if args.both else [args.orientation]
    for orientation in orientations:
        print(f"Rendering {args.quiz} ({orientation}, {args.workers} workers)")
        try:
            r = render(quiz, orientation, args.workers, show_progress=True)
        except RenderError as e:
            print(f"Cannot render: {e}")
            return 1
        print(f"  {r.path}")
        print(f"  {r.duration:.1f} s video, {r.frames} frames, made in {r.total_seconds:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
