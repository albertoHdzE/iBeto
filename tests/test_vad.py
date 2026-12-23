import numpy as np

from ibeto.audio.vad import ENDS, FRAME, STARTS, VoiceTurns, likeness


class Model:
    """Speech = a loud frame."""

    def run(self, _, given):
        assert given["input"].shape == (1, 576)
        return np.array([[float(abs(given["input"][0, 64:]).max() > 0.5)]]), given["h"], given["c"]


def sound(*frames):
    return np.concatenate([np.full(FRAME, 30000 * loud, dtype="<i2") for loud, n in frames for _ in range(n)]).tobytes()


def test_a_turn_has_one_start_and_one_end_in_pieces_of_any_size():
    pcm = sound((0, 5), (1, 30), (0, ENDS - 1), (1, 10), (0, ENDS + 5))  # a pause that is too short to end it
    for size in (2, 1000, 2048, len(pcm)):
        turns, events = VoiceTurns(Model()), []
        for i in range(0, len(pcm), size):
            events += [(e, (i + size) // (2 * FRAME)) for e in turns.feed(pcm[i:i + size])]
        assert [e for e, _ in events] == ["start", "end"]
        if size == 2:
            assert [n for _, n in events] == [5 + STARTS, 5 + 30 + ENDS - 1 + 10 + ENDS]


def test_a_knock_is_no_speech():
    assert VoiceTurns(Model()).feed(sound((0, 5), (1, STARTS - 1), (0, 30))) == []


def test_the_real_model_hears_no_speech_in_noise_and_silence():
    noise = (np.random.default_rng(0).normal(0, 0.03, 16000 * 5) * 32767).astype("<i2").tobytes()
    assert VoiceTurns().feed(noise) == [] and VoiceTurns().feed(bytes(32000)) == []


def test_the_echo_of_what_is_played_is_no_start_and_another_sound_is():
    rng = np.random.default_rng(0)
    played, other = ((rng.normal(0, 0.2, 16000 * 3).clip(-1, 1) * 32767).astype("<i2") for _ in range(2))
    echo = np.concatenate([np.zeros(3000, dtype="<i2"), played])[:len(played)]

    class Hears(Model):
        def run(self, _, given):
            return np.array([[1.0]]), given["h"], given["c"]
    assert VoiceTurns(Hears()).feed(echo.tobytes(), played.tobytes()) == []
    assert VoiceTurns(Hears()).feed(other.tobytes(), played.tobytes()) == ["start"]
    assert VoiceTurns(Hears()).feed(echo.tobytes()) == ["start"]  # nothing played: a person
    assert likeness(np.zeros(6400), np.zeros(19200)) == 0 and likeness(echo[9600:16000] / 9e5, played[:19200] / 32768) > 0.99
