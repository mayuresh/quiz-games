"""render.py: frame splitting, ffmpeg lookup, and one real end-to-end render (~15 s)."""

import json
import subprocess
from array import array

import pytest

from renderer import audio, render
from renderer.server import ROOT

from tests.renderer.pixels import image_difference

RENDER_QUIZ = ROOT / "tests" / "fixtures" / "render-quiz.json"
WORKERS = 2  # two chunks joined at frame 300 (t = 10 s, mid fade), where every frame differs


# ----- pure helpers -------------------------------------------------------------

@pytest.mark.parametrize("total,workers", [(600, 3), (601, 4), (10, 4), (3, 8), (1, 1)])
def test_frame_ranges_cover_every_frame_once_in_order(total, workers):
    ranges = render.frame_ranges(total, workers)
    frames = [n for s, e in ranges for n in range(s, e)]
    assert frames == list(range(total))
    assert len(ranges) == min(workers, total)
    sizes = [e - s for s, e in ranges]
    assert max(sizes) - min(sizes) <= 1


def test_frame_count_is_30_per_second():
    assert render.frame_count(20.0) == 600


def test_missing_ffmpeg_is_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.delenv("FFMPEG", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(render.shutil, "which", lambda name: None)
    with pytest.raises(render.RenderError, match="winget install"):
        render.find_tool("ffmpeg")


def test_invalid_quiz_is_refused_and_nothing_is_written(tmp_path):
    bad = ROOT / "tests" / "fixtures" / "render-quiz.json"
    data = json.loads(bad.read_text(encoding="utf-8"))
    data["questions"][0]["choices"] = ["only one"]
    broken = tmp_path / "broken.json"
    broken.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(render.RenderError):
        render.render(broken, output_dir=tmp_path / "out")
    assert not (tmp_path / "out").exists()


# ----- one real render, shared by the tests below ------------------------------

@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    out = tmp_path_factory.mktemp("video")
    return render.render(RENDER_QUIZ, "horizontal", workers=WORKERS, output_dir=out)


def probe(path):
    ffprobe = render.find_tool("ffprobe")
    res = subprocess.run([ffprobe, "-v", "error", "-count_frames", "-show_streams", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True)
    return {s["codec_type"]: s for s in json.loads(res.stdout)["streams"]}


def test_video_is_h264_1080p_30fps_with_every_frame(rendered, open_page):
    page = open_page("horizontal", RENDER_QUIZ)
    duration = page.evaluate("Quiz.duration")
    streams = probe(rendered.path)
    v, a = streams["video"], streams["audio"]
    assert (v["codec_name"], v["width"], v["height"], v["pix_fmt"]) == ("h264", 1920, 1080, "yuv420p")
    assert v["r_frame_rate"] == "30/1"
    assert (v["color_range"], v["color_space"], v["color_primaries"], v["color_transfer"]) == ("tv",) + ("bt709",) * 3
    assert int(v["nb_read_frames"]) == render.frame_count(duration) == rendered.frames
    assert a["codec_name"] == "aac"
    assert abs(float(a["duration"]) - duration) < 0.05


def test_only_the_video_is_left_behind(rendered):
    assert [p.name for p in rendered.path.parent.iterdir()] == ["TST-0002-horizontal.mp4"]


def decoded_frame(path, n):
    ffmpeg = render.find_tool("ffmpeg")
    # Decode the way a player does: TV-range BT.709, with accurate rounding. The PNG must
    # carry no colour tags, or the browser colour-corrects it before comparing.
    vf = (f"select=eq(n\\,{n}),"
          "scale=in_range=tv:in_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=rgb24,"
          "setparams=color_primaries=unknown:color_trc=unknown:colorspace=unknown")
    res = subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-vf", vf,
                          "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"],
                         capture_output=True, check=True)
    return res.stdout


@pytest.mark.parametrize("chunk_edge", ["last of a chunk", "first of the next"])
def test_frames_at_chunk_joins_match_the_page_at_that_moment(rendered, open_page, chunk_edge):
    page = open_page("horizontal", RENDER_QUIZ)
    start, _ = render.frame_ranges(rendered.frames, WORKERS)[1]
    n = start - 1 if chunk_edge == "last of a chunk" else start
    frame = decoded_frame(rendered.path, n)

    def page_at(t):
        page.evaluate("t => Quiz.renderFrame(t)", t)
        return page.screenshot()

    right = image_difference(page, frame, page_at(n / 30))["meanDelta"]
    wrong = image_difference(page, frame, page_at((n + 15) / 30))["meanDelta"]  # 0.5 s later
    # 1.5/255 on average allows for compression; a colour or timing error is far larger.
    assert right < 1.5, f"frame {n} differs from the page at the same moment (mean {right:.2f})"
    assert wrong > 3 * right, "the comparison cannot tell different moments apart"


def test_sounds_in_the_video_land_on_the_page_events(rendered, open_page):
    events = open_page("horizontal", RENDER_QUIZ).evaluate("Quiz.events")
    ffmpeg = render.find_tool("ffmpeg")
    pcm = subprocess.run([ffmpeg, "-v", "error", "-i", str(rendered.path), "-f", "s16le",
                          "-ac", "1", "-ar", str(audio.SAMPLE_RATE), "-"],
                         capture_output=True, check=True).stdout
    samples = array("h", pcm)
    sr = audio.SAMPLE_RATE

    def peak(a, b):
        return max(abs(x) for x in samples[int(a * sr):int(b * sr)])

    first = events[0]["time"]
    assert peak(0, first - 0.05) < 300, "sound before the first event"
    for e in events:
        if e["type"] == "tick":
            assert peak(e["time"] - 0.01, e["time"] + 0.05) > 3000, f"no tick at {e['time']}"
            assert peak(e["time"] + 0.2, e["time"] + 0.8) < 300, f"tick at {e['time']} rings on"
        else:
            assert peak(e["time"] - 0.01, e["time"] + 0.2) > 3000, f"no reveal sting at {e['time']}"
