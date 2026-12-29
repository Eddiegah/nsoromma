"""From static to a place, with everything in between."""

from pathlib import Path

import numpy as np
import pytest

from nsoromma import fake, orbit, rinex
from nsoromma.position import east_north_up, from_map
from nsoromma.receiver import receive
from nsoromma.recording import Recording

DATA = Path(__file__).parent.parent / "data"
SPAIN = DATA / "spain/2013_04_04_GNSS_SIGNAL_at_CTTC_SPAIN/2013_04_04_GNSS_SIGNAL_at_CTTC_SPAIN.dat"


def miss(result, place):
    """Metres to the east, to the north and up."""
    here = from_map(*place)
    return east_north_up(here) @ (np.mean([f.place for f in result.fixes], axis=0) - here)


AKWATIA = fake.Scene((6.04, -0.80, 160.0), lowest=35, seconds=42)
WELLINGTON = fake.Scene((-41.29, 174.78, 20.0), lowest=30, strength=41, slow=4.6e-6)


@pytest.fixture(scope="module")
def akwatia(tmp_path_factory):
    return fake.make(AKWATIA, tmp_path_factory.mktemp("akwatia") / "static.bin")


def test_akwatia(akwatia):
    check(receive(akwatia), AKWATIA)


def test_wellington_with_weak_signals_and_a_slow_clock(tmp_path):
    check(receive(fake.make(WELLINGTON, tmp_path / "static.bin")), WELLINGTON)


def check(result, scene):
    assert {f.satellite for f in result.found} == {h.ephemeris.satellite for h in result.heard}
    assert {f.satellite for f in result.found} == {e.satellite for e in scene.visible()}
    assert result.air is not None
    assert len(result.fixes) > 40
    east, north, up = miss(result, scene.place)
    assert abs(east) < 5 and abs(north) < 5 and abs(up) < 12
    late = [f.time - scene.begin - f.sample / scene.rate * (1 + scene.slow) for f in result.fixes]
    assert abs(np.mean(late)) < 3e-8 and max(map(abs, late)) < 2e-7  # one answer has a noise of about 5e-8 seconds


def damaged(recording, path, change):
    """A copy of the recording with `change` applied to its groups of 32 samples (1/64 millisecond each)."""
    path.write_bytes(change(np.fromfile(recording.path, "<u8")).tobytes())
    return Recording(path, recording.rate, recording.kind)


def group(seconds):
    return round(seconds * AKWATIA.rate / 32)


def without(begin, milliseconds):
    return lambda x: np.delete(x, slice(group(begin), group(begin + milliseconds / 1000)))


def silence(begin, end):
    def change(x):
        x = x.copy()
        x[group(begin) : group(end)] = np.random.default_rng(3).integers(0, 2**64, group(end) - group(begin), "<u8")
        return x

    return change


@pytest.mark.parametrize(
    "change, missing, back",
    [
        # Whole milliseconds: the code goes on as if nothing had happened, but the time is wrong.
        (without(20, 5), 0.005, True),
        (without(20, 5.3125), 0.0053125, False),
        (silence(20, 20.5), 0, True),
        (silence(20, 25), 0, False),
    ],
    ids=["5 ms missing", "5.3 ms missing", "half a second of noise", "5 s of noise"],
)
def test_no_wrong_answer_after_damage(akwatia, tmp_path, change, missing, back):
    result = receive(damaged(akwatia, tmp_path / "damaged.bin", change))
    here = from_map(*AKWATIA.place)
    assert len(result.fixes) > 5
    assert max(np.linalg.norm(f.place - here) for f in result.fixes) < 60
    for f in result.fixes:
        seconds = f.sample / AKWATIA.rate
        assert abs(f.time - AKWATIA.begin - seconds - (missing if seconds > 20 else 0)) < 3e-7
    if back:
        assert result.fixes[-1].sample > 40 * AKWATIA.rate


@pytest.mark.skipif(not SPAIN.exists(), reason="needs the recording from Spain, see README.md")
def test_the_real_recording():
    result = receive(Recording(SPAIN, 4e6), seconds=36)
    assert {h.ephemeris.satellite for h in result.heard} == {1, 11, 13, 17, 20, 23, 32}
    # The building of the people who made it. The exact place of the antenna is not published.
    east, north, up = miss(result, (41.27504, 1.987709, 75.0))
    assert np.hypot(east, north) < 50 and abs(up) < 50
    official = {(e.satellite, e.issue, e.time): e for e in rinex.read(DATA / "orbits/brdc0940.13n")[0]}
    for h in result.heard:
        e, time = h.ephemeris, h.spans[0].zero / 1000
        judge = official[e.satellite, e.issue, e.time]
        assert np.linalg.norm(orbit.position(e, time) - orbit.position(judge, time)) < 0.001
        assert abs(orbit.clock_error(e, time) - orbit.clock_error(judge, time)) * orbit.LIGHT < 0.001
