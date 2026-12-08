"""Sound track: sounds land exactly at their event times, silence everywhere else."""

import wave
from array import array

import pytest

from renderer import audio

SR = audio.SAMPLE_RATE


def loudest(track, start_s, end_s):
    return max(abs(x) for x in track[int(start_s * SR):int(end_s * SR)])


def test_track_is_exactly_as_long_as_the_video():
    assert len(audio.build_track([], 2.5)) == round(2.5 * SR)


def test_sounds_land_at_their_event_times_and_nowhere_else():
    track = audio.build_track([{"type": "tick", "time": 1.0}, {"type": "reveal", "time": 2.0}], 3.5)
    assert loudest(track, 0.0, 0.999) == 0           # silent before the tick
    assert loudest(track, 1.0, 1.03) > 0.1           # tick starts on time
    assert loudest(track, 1.15, 1.999) < 0.001       # and is short
    assert loudest(track, 2.0, 2.3) > 0.1            # sting starts on time
    assert loudest(track, 2.5, 2.8) > 0.01           # and rings on


def test_sound_near_the_end_is_cut_off_not_an_error():
    track = audio.build_track([{"type": "reveal", "time": 0.95}], 1.0)
    assert len(track) == SR


def test_unknown_event_type_is_rejected():
    with pytest.raises(ValueError, match="explosion"):
        audio.build_track([{"type": "explosion", "time": 0.0}], 1.0)


def test_wav_is_mono_16_bit_and_clipped(tmp_path):
    path = tmp_path / "a.wav"
    audio.write_wav(path, array("d", [0.0, 0.5, 2.0, -2.0]))
    with wave.open(str(path)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (1, 2, SR, 4)
        samples = array("h", w.readframes(4))
    assert list(samples) == [0, 16383, 32767, -32767]
