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


@pytest.mark.parametrize(
    "scene",
    [
        fake.Scene((6.04, -0.80, 160.0), lowest=35),
        fake.Scene((-41.29, 174.78, 20.0), lowest=30, strength=41, slow=4.6e-6),
    ],
    ids=["Akwatia", "Wellington, weak signals and a slow clock"],
)
def test_made_up_recordings(tmp_path, scene):
    result = receive(fake.make(scene, tmp_path / "static.bin"))
    assert {f.satellite for f in result.found} == {h.ephemeris.satellite for h in result.heard}
    assert {f.satellite for f in result.found} == {e.satellite for e in scene.visible()}
    assert result.air is not None
    assert len(result.fixes) > 40
    east, north, up = miss(result, scene.place)
    assert abs(east) < 5 and abs(north) < 5 and abs(up) < 12
    late = [f.time - scene.begin - f.sample / scene.rate * (1 + scene.slow) for f in result.fixes]
    assert abs(np.mean(late)) < 3e-8 and max(map(abs, late)) < 2e-7  # one answer has a noise of about 5e-8 seconds


@pytest.mark.skipif(not SPAIN.exists(), reason="needs the recording from Spain, see README.md")
def test_the_real_recording():
    result = receive(Recording(SPAIN, 4e6), seconds=36)
    assert {h.ephemeris.satellite for h in result.heard} == {1, 11, 13, 17, 20, 23, 32}
    # The building of the people who made it. The exact place of the antenna is not published.
    east, north, up = miss(result, (41.27504, 1.987709, 75.0))
    assert np.hypot(east, north) < 50 and abs(up) < 50
    official = {(e.satellite, e.issue, e.time): e for e in rinex.read(DATA / "orbits/brdc0940.13n")[0]}
    for h in result.heard:
        e, time = h.ephemeris, h.frame.time
        judge = official[e.satellite, e.issue, e.time]
        assert np.linalg.norm(orbit.position(e, time) - orbit.position(judge, time)) < 0.001
        assert abs(orbit.clock_error(e, time) - orbit.clock_error(judge, time)) * orbit.LIGHT < 0.001
