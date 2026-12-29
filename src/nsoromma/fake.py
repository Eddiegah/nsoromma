"""Makes recordings of its own: what an antenna at any place would receive, with noise.

The place is known exactly, so the receiver can be tested, and anybody can try it without a large download. The
satellites say what they really said on the morning of 4 April 2013 (sky.13n, taken from the official file).

One thing to keep in mind: this uses the same formulas for orbits and air as the receiver. A mistake in them would
cancel out here. Only real recordings and the official orbits can show that they are right.
"""

import math
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from . import orbit, rinex
from .codes import CARRIER, CHIP_RATE, CHIPS, code
from .message import LAYOUT, PREAMBLE, SECONDS_PER_SUBFRAME, Ephemeris, Ionosphere, check_bits
from .orbit import LIGHT
from .position import direction, from_map, lower_air, to_map, upper_air
from .recording import Recording

MORNING = 368610.0  # seconds of the week, a moment at which a first subframe begins


@cache
def sky() -> tuple[list[Ephemeris], Ionosphere]:
    messages, air = rinex.read(Path(__file__).with_name("sky.13n"))
    assert air is not None
    return messages, air


def newest(time: float) -> list[Ephemeris]:
    """For every healthy satellite the message whose reference time is closest."""
    best: dict[int, Ephemeris] = {}
    for e in sky()[0]:
        if e.health == 0 and abs(e.time - time) < abs(best.get(e.satellite, e).time - time) + 1:
            best[e.satellite] = e
    return [best[s] for s in sorted(best)]


def frame_bits(e: Ephemeris, air: Ionosphere, time: int) -> list[int]:
    """The 300 bits that the satellite sends from `time` on."""
    number = time // SECONDS_PER_SUBFRAME % 5 + 1
    data = [[0] * 24 for _ in range(10)]
    data[0][:8] = PREAMBLE
    data[1][:17] = to_bits(time // SECONDS_PER_SUBFRAME + 1, 17)
    data[1][19:22] = to_bits(number, 3)

    def put(value: float, step: float, pieces: list[tuple[int, int, int]]) -> None:
        places = [(w - 1, b) for w, first, last in pieces for b in range(first - 1, last)]
        for (word, bit), v in zip(places, to_bits(round(value / step), len(places))):
            data[word][bit] = v

    for name, (frame, pieces, _, step) in LAYOUT.items():
        if frame == number:
            value = max(getattr(e, name), 0) if name == "accuracy" else getattr(e, name)
            put(value, step, pieces)
    if number == 3:
        put(e.issue, 1, [(10, 1, 8)])
    if number == 4:  # page 18, which has the state of the upper air
        put(0b01 << 6 | 56, 1, [(3, 1, 8)])
        steps = [2**-30, 2**-27, 2**-24, 2**-24, 2.0**11, 2.0**14, 2.0**16, 2.0**16]
        for k, (value, step) in enumerate(zip(air.alpha + air.beta, steps)):
            place = 8 + 8 * k
            put(value, step, [(3 + place // 24, place % 24 + 1, place % 24 + 8)])

    sent: list[int] = []
    before = (0, 0)  # the subframe before ended with two zeros
    for k, word in enumerate(data):
        if k in (1, 9):  # two free bits are chosen so that this word ends with two zeros
            word = next(w for a in (0, 1) for b in (0, 1) if check_bits(w := [*word[:22], a, b], before)[4:] == [0, 0])
        checks = check_bits(word, before)
        sent += [b ^ before[1] for b in word] + checks
        before = (checks[4], checks[5])
    return sent


def to_bits(value: int, count: int) -> list[int]:
    return [(value >> k) & 1 for k in range(count - 1, -1, -1)]


@dataclass(frozen=True)
class Scene:
    place: tuple[float, float, float]  # latitude, longitude, height
    seconds: float = 25.5
    begin: float = MORNING - 0.6
    rate: float = 2.048e6
    strength: float = 45.0  # signal to noise in dB-Hz. 45 is normal under open sky, 35 is weak
    slow: float = 0.0  # how much the clock of the radio is slow. 1e-6 is one second in a million
    lowest: float = 10.0  # degrees above the horizon

    def visible(self) -> list[Ephemeris]:
        here = from_map(*self.place)
        up = {e.satellite: direction(here, orbit.position(e, self.begin))[0] for e in newest(self.begin)}
        return [e for e in newest(self.begin) if up[e.satellite] > math.radians(self.lowest)]


def sent_when(e: Ephemeris, here: NDArray[np.float64], air: Ionosphere, received: float) -> float:
    """What the clock of the satellite showed when it sent what arrives at the time `received`."""
    latitude, longitude, height = to_map(here)
    travel = 0.07
    for _ in range(4):
        s = orbit.position(e, received - travel)
        turn = orbit.EARTH_TURNS * travel
        c, d = math.cos(turn), math.sin(turn)
        s = np.array([c * s[0] + d * s[1], -d * s[0] + c * s[1], s[2]])
        elevation, azimuth = direction(here, s)
        slower = lower_air(elevation, height) + upper_air(air, latitude, longitude, elevation, azimuth, received)
        travel = (float(np.linalg.norm(s - here)) + slower) / LIGHT
    return received - travel + orbit.clock_error(e, received - travel)


def piece(scene: Scene, first: int, count: int) -> bytes:
    """Some samples of the recording, stored as `1bit` (see recording.py)."""
    here, air = from_map(*scene.place), sky()[1]
    noise = np.random.default_rng([2013, first])
    shown = np.arange(first, first + count) / scene.rate  # seconds since the beginning, on the clock of the radio
    t = shown * (1 + scene.slow)  # and in truth
    total = noise.normal(size=2 * count).astype(np.float32).view(np.complex64)  # power 1 in I and 1 in Q
    size = math.sqrt(2 * 10 ** (scene.strength / 10) / scene.rate)
    knots = np.arange(t[0], t[-1] + 0.04, 0.02)
    base = math.floor(scene.begin) - 1
    for e in scene.visible():
        delay = np.array([scene.begin + k - sent_when(e, here, air, scene.begin + k) for k in knots])
        late = np.interp(t, knots, delay)
        clock = scene.begin - base + t - late  # the clock of the satellite, since `base`
        chips = code(e.satellite)[(clock * CHIP_RATE).astype(np.int64) % CHIPS]
        bit = np.floor(clock * 50).astype(np.int64) + base * 50
        signs = np.empty(count, np.float32)
        for b in np.unique(bit):
            frame, at = divmod(int(b), 300)
            signs[bit == b] = 1 - 2 * cached_frame(e, frame * SECONDS_PER_SUBFRAME)[at]
        # One clock drives both the tuning and the sampling of a radio, so if it is slow, both are wrong.
        turns = (CARRIER * (scene.slow * shown - late)) % 1.0
        total += size * signs * chips * np.exp(2j * np.pi * turns).astype(np.complex64)
    bits = np.signbit(total.view(np.float32))
    return np.packbits(bits).reshape(-1, 8)[:, ::-1].tobytes()


@cache
def cached_frame(e: Ephemeris, time: int) -> list[int]:
    return frame_bits(e, sky()[1], time)


def pieces(scene: Scene) -> Iterator[tuple[int, int]]:
    size = 2**18  # samples, so that the memory stays small
    for first in range(0, int(scene.seconds * scene.rate) // size * size, size):
        yield first, size


def make(scene: Scene, path: Path, workers: int = 4) -> Recording:
    jobs = list(pieces(scene))
    with ProcessPoolExecutor(workers) as pool, path.open("wb") as file:
        for part in pool.map(piece, [scene] * len(jobs), *zip(*jobs)):
            file.write(part)
    return Recording(path, scene.rate, "1bit")
