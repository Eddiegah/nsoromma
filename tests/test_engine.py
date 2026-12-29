"""The fast engine has to give exactly what the readable version gives."""

import numpy as np
import pytest
from signals import carrier_and_code, store

from nsoromma import _engine, engine, fake
from nsoromma.recording import Recording
from nsoromma.search import PERIODS, Found, search
from nsoromma.track import LEARN, PULL, SHIFT, WAVE, follow

KERNELS = [False, True]  # the best ones of this processor, and the plain ones


def fast(recording, found, periods, threads, plain):
    wanted = [(f.satellite - 1, f.start, f.doppler) for f in found]
    wave = WAVE.astype(np.int32)
    head = (recording.bytes(), recording.kind, recording.rate, engine.codes(), wanted, PULL, LEARN, SHIFT, wave)
    return _engine.follow(*head, -1 if periods is None else periods, threads, plain)


def assert_identical(recording, found, periods=None, threads=(1, 3, 8)):
    want = [follow(recording, f, periods) for f in found]
    assert any(len(w.start) for w in want)
    for plain in KERNELS:
        for count in threads:
            for w, (start, doppler, prompt) in zip(want, fast(recording, found, periods, count, plain), strict=True):
                assert np.array_equal(w.start, start) and np.array_equal(w.doppler, doppler)
                assert np.array_equal(w.prompt, prompt)


def some_starts(rng, rate, count=6):
    return [
        Found(int(rng.integers(1, 33)), float(rng.uniform(-14e3, 14e3)), float(rng.uniform(0, rate / 1000)), 0, 0)
        for _ in range(count)
    ]


@pytest.mark.parametrize("rate", [2.048e6, 4e6, 5.4321e6, 16.368e6])
@pytest.mark.parametrize("kind", ["int16", "1bit"])
def test_tracks_are_identical(tmp_path, kind, rate):
    rng = np.random.default_rng(int(rate))
    path = tmp_path / "noise.bin"
    size = round(rate * 0.06) * (4 if kind == "int16" else 1) // 8 * 8
    path.write_bytes(rng.integers(0, 256, size, dtype=np.uint8).tobytes())
    assert_identical(Recording(path, rate, kind), some_starts(rng, rate), None if rate < 3e6 else 50)


@pytest.mark.parametrize("value", [-32768, 32767, 0])
def test_the_largest_and_the_smallest_samples(tmp_path, value):
    path = tmp_path / "flat.bin"
    path.write_bytes(np.full(2 * 80000, value, dtype="<i2").tobytes())
    assert_identical(Recording(path, 4e6), [Found(1, 0.0, 0.0, 0, 0), Found(32, -5000.0, 3999.9, 0, 0)], threads=(2,))


def test_a_recording_that_ends_with_a_period(tmp_path):
    rng, path = np.random.default_rng(8), tmp_path / "end.bin"
    samples = rng.integers(-900, 900, (40000, 2)).astype("<i2")
    path.write_bytes(samples.tobytes())
    found = [Found(3, 2000.0, 100.5, 0, 0)]
    whole = follow(Recording(path, 2.048e6), found[0])
    counts = set()
    for end in range(int(whole.start[9]), int(whole.start[9]) + 10):  # one of them is the last sample of the late copy
        path.write_bytes(samples[:end].tobytes())
        assert_identical(Recording(path, 2.048e6), found, threads=(1,))
        counts.add(len(follow(Recording(path, 2.048e6), found[0]).start))
    assert len(counts) == 2


def test_nothing_at_all_in_i(tmp_path):
    """Every sample stands at a right angle to the wave, so I is 0 and its sign has to be decided in the same way."""
    path = tmp_path / "right_angle.bin"
    path.write_bytes(np.tile([-WAVE[0, 1], WAVE[0, 0]], (20000, 1)).astype("<i2").tobytes())
    recording, found = Recording(path, 2.048e6), Found(3, 0.0, 100.0, 0, 0)
    first = follow(recording, found, 1).prompt[0]
    assert first[0] == 0 and first[1] != 0
    assert_identical(recording, [found], threads=(1,))


@pytest.fixture(scope="module")
def static(tmp_path_factory):
    """60 milliseconds with seven satellites, one of them far stronger than the rest."""
    path = tmp_path_factory.mktemp("static") / "static.bin"
    path.write_bytes(fake.piece(fake.Scene((6.04, -0.8, 160.0), lowest=35, slow=3e-6), 0, 2**17))
    return Recording(path, 2.048e6, "1bit")


@pytest.mark.parametrize("plain", KERNELS)
def test_the_search_finds_the_same(static, plain, monkeypatch):
    want = search(static.read(0, 2048 * PERIODS), static.rate)
    assert len(want) >= 4
    whole = _engine.search
    monkeypatch.setattr(_engine, "search", lambda *a: whole(*a, plain))
    for threads in (1, 4):
        found = engine.search(static, threads)
        assert [(f.satellite, f.doppler, f.start) for f in found] == [(f.satellite, f.doppler, f.start) for f in want]
        assert [f.strength for f in found] == pytest.approx([f.strength for f in want], rel=1e-5)


@pytest.mark.parametrize(
    "rate, widest, satellites",
    [
        (2.048e6, 3000, [(19, 1000.0, 62)]),  # so strong that it looks like others, and the rules have to decide
        (2.048e6, 3000, [(30, 1000.0, 58)]),
        (2.048e6, 3000, [(12, 1000.0, 54)]),
        (2.048e6, 1500, [(4, 1000.0, 58)]),  # here the second peak at the same frequency decides
        (2.048e6, 1500, [(13, 1000.0, 56)]),
        (10e6, 1500, [(5, -700.0, 48), (24, 1100.0, 46)]),  # here two neighbours are averaged
    ],
)
def test_strong_satellites_and_fast_recordings(tmp_path, monkeypatch, rate, widest, satellites):
    count, rng = round(rate / 1000) * PERIODS, np.random.default_rng(4)
    samples = rng.normal(size=count) + 1j * rng.normal(size=count)
    for satellite, doppler, strength in satellites:
        samples += np.sqrt(2 * 10 ** (strength / 10) / rate) * carrier_and_code(satellite, doppler, count, rate)
    store(tmp_path / "strong.bin", 500 * samples)
    recording = Recording(tmp_path / "strong.bin", rate)
    want = search(recording.read(0, count), rate, widest)
    assert {s for s, _, _ in satellites} <= {f.satellite for f in want}
    whole = _engine.search
    for plain in KERNELS:
        monkeypatch.setattr(_engine, "search", lambda *a, plain=plain: whole(*a, plain))
        found = engine.search(recording, 4, widest)
        assert [(f.satellite, f.doppler, f.start) for f in found] == [(f.satellite, f.doppler, f.start) for f in want]


@pytest.mark.parametrize("n", [1, 2, 3, 4, 5, 7, 8, 12, 60, 77, 125, 2048, 2046, 4000, 4096, 5000])
@pytest.mark.parametrize("plain", KERNELS)
def test_fourier(n, plain):
    rng = np.random.default_rng(n)
    re, im = rng.normal(size=(2, n, 8)).astype(np.float32)
    a, b = _engine.fourier(re, im, plain)
    want = np.fft.fft(re + 1j * im, axis=0)
    assert np.abs(a + 1j * b - want).max() < 2e-6 * np.abs(want).max() * max(np.log2(n), 1)


def test_wrong_input_is_refused(static):
    codes = engine.codes()
    head = (static.bytes(), "1bit", 2.048e6, codes)
    rest = (PULL, LEARN, SHIFT, WAVE.astype(np.int32), 5, 1)
    for wrong in [(32, 0.0, 0.0), (-1, 0.0, 0.0), (0, -1.0, 0.0), (0, float("nan"), 0.0), (0, 0.0, 1e9)]:
        with pytest.raises(ValueError):
            _engine.follow(*head, [wrong], *rest)
    with pytest.raises(ValueError):
        _engine.follow(static.bytes(), "2bit", 2.048e6, codes, [], *rest)
    with pytest.raises(ValueError):
        _engine.follow(static.bytes(), "1bit", 0.0, codes, [], *rest)
    with pytest.raises(ValueError):
        _engine.follow(static.bytes(), "1bit", 2.048e6, codes[:, :-1].copy(), [], *rest)
    with pytest.raises(ValueError, match="too short"):
        _engine.search(static.bytes()[:800], "1bit", 2.048e6, codes, 50, 1, 2.0, 1.3, 1)
