"""Sound track for a quiz video: a tick each countdown second and a sting at each reveal.

The sounds are synthesized here with the Python standard library, so there are
no licensing questions. To use real recordings later, replace tick() / sting()
with functions that load a WAV file and return its samples.

Timing comes from the quiz page's own timeline (`Quiz.events`), never
recalculated here, so sound and picture cannot drift apart.

All samples are floats in -1..1 at SAMPLE_RATE, mono.
"""

from __future__ import annotations

import math
import wave
from array import array
from pathlib import Path

SAMPLE_RATE = 48_000


def _tone(freqs: list[tuple[float, float]], seconds: float, decay: float) -> list[float]:
    """Sum of sine partials (frequency Hz, amplitude) with an exponential fade-out."""
    n = int(seconds * SAMPLE_RATE)
    attack = int(0.002 * SAMPLE_RATE)  # 2 ms fade-in avoids a click
    out = []
    for i in range(n):
        t = i / SAMPLE_RATE
        env = math.exp(-t / decay) * min(1.0, i / attack if attack else 1.0)
        out.append(env * sum(a * math.sin(2 * math.pi * f * t) for f, a in freqs))
    return out


def tick() -> list[float]:
    """A short wood-block-like click, about 60 ms."""
    return _tone([(1800, 0.35), (3600, 0.12), (900, 0.10)], seconds=0.06, decay=0.012)


def sting() -> list[float]:
    """A bright rising arpeggio (C6 E6 G6 C7), about 0.9 s."""
    out = [0.0] * int(0.9 * SAMPLE_RATE)
    for k, freq in enumerate([1046.5, 1318.5, 1568.0, 2093.0]):
        note = _tone([(freq, 0.22), (freq * 2, 0.05)], seconds=0.9 - k * 0.07, decay=0.25)
        _mix_into(out, note, int(k * 0.07 * SAMPLE_RATE))
    return out


SOUNDS = {"tick": tick, "reveal": sting}


def _mix_into(track: list[float] | array, sound: list[float], start: int) -> None:
    end = min(len(track), start + len(sound))
    for i in range(max(0, start), end):
        track[i] += sound[i - start]


def build_track(events: list[dict], duration: float) -> array:
    """Mix one sound per event ({'type', 'time'}) into a silent track `duration` seconds long."""
    track = array("d", bytes(8 * round(duration * SAMPLE_RATE)))
    cache: dict[str, list[float]] = {}
    for event in events:
        kind = event["type"]
        if kind not in SOUNDS:
            raise ValueError(f"Unknown sound event type: {kind!r}")
        if kind not in cache:
            cache[kind] = SOUNDS[kind]()
        _mix_into(track, cache[kind], round(event["time"] * SAMPLE_RATE))
    return track


def write_wav(path: Path, track: array) -> None:
    """Write a mono 16-bit WAV, clipping anything outside -1..1."""
    pcm = array("h", (int(max(-1.0, min(1.0, x)) * 32767) for x in track))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(pcm.tobytes())
