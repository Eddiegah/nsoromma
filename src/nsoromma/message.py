"""Step 3: read the message.

Every bit lasts 20 milliseconds, so a satellite sends 50 per second. 30 bits make a word, the last six of which protect
the rest against errors. Ten words make a subframe, which takes six seconds. The first three subframes tell where the
satellite is and what its clock is worth (section 20.3).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, fields

import numpy as np
from numpy.typing import NDArray

from .track import Track

PERIODS_PER_BIT = 20
WORD, SUBFRAME = 30, 300
SECONDS_PER_SUBFRAME = 6
PREAMBLE = [1, 0, 0, 0, 1, 0, 1, 1]

# Which data bits each of the six check bits adds up, and which of the last two bits of the word before (Table 20-XIV).
CHECKS = [(29, (1, 2, 3, 5, 6, 10, 11, 12, 13, 14, 17, 18, 20, 23)),
          (30, (2, 3, 4, 6, 7, 11, 12, 13, 14, 15, 18, 19, 21, 24)),
          (29, (1, 3, 4, 5, 7, 8, 12, 13, 14, 15, 16, 19, 20, 22)),
          (30, (2, 4, 5, 6, 8, 9, 13, 14, 15, 16, 17, 20, 21, 23)),
          (30, (1, 3, 5, 6, 7, 9, 10, 14, 15, 16, 17, 18, 21, 22, 24)),
          (29, (3, 5, 6, 8, 9, 10, 11, 13, 15, 19, 22, 23, 24))]  # fmt: skip


def check_bits(data: Sequence[int], before: tuple[int, int]) -> list[int]:
    """The six check bits of 24 data bits. `before` holds the last two bits of the word before."""
    return [(before[last - 29] + sum(data[k - 1] for k in which)) % 2 for last, which in CHECKS]


def read_word(bits: Sequence[int]) -> list[int] | None:
    """32 bits: the last two of the word before, and a word. The result is its data, or None if a check fails.

    Nobody knows whether the receiver sees the signal upside down, but that does not matter: the data bits are sent
    upside down when the bit before them is a 1, so turning everything over changes nothing here.
    """
    before = (int(bits[0]), int(bits[1]))
    data = [int(b) ^ before[1] for b in bits[2:26]]
    return data if check_bits(data, before) == [int(b) for b in bits[26:32]] else None


@dataclass(frozen=True)
class Subframe:
    number: int  # 1 to 5
    time: int  # seconds of the GPS week at which its first bit was sent
    period: int  # the code period of the track in which it begins
    words: tuple[tuple[int, ...], ...]  # ten times 24 bits of data


def unsigned(bits: Sequence[int]) -> int:
    return int("".join(map(str, bits)), 2)


def signed(bits: Sequence[int]) -> int:
    return unsigned(bits) - (bits[0] << len(bits))


def bit_edges(track: Track) -> list[int]:
    """In which of the 20 periods a bit begins: where the signal turns over most often.

    Asked anew every three seconds, because it moves if a piece of the recording is missing.
    """
    p = track.prompt.astype(np.float64)
    turned = (p[1:] * p[:-1]).sum(axis=1)  # negative if the signal turned over. It needs no perfect tracking
    rows = turned[: len(turned) // PERIODS_PER_BIT * PERIODS_PER_BIT].reshape(-1, PERIODS_PER_BIT)
    groups = [rows[k : k + 150] for k in range(0, len(rows), 150)]
    return sorted({(int(np.argmin(g.sum(axis=0))) + 1) % PERIODS_PER_BIT for g in groups})


def message_levels(track: Track, edge: int) -> NDArray[np.int64]:
    """The sum of the signal over each bit. Its sign is the bit."""
    whole = (len(track.prompt) - edge) // PERIODS_PER_BIT
    levels: NDArray[np.int64] = (
        track.prompt[edge : edge + whole * PERIODS_PER_BIT, 0].reshape(-1, PERIODS_PER_BIT).sum(axis=1)
    )
    return levels


def subframes(track: Track) -> list[Subframe]:
    """Every subframe of which all ten words pass their checks, in the order of time."""
    found: list[tuple[int, Subframe]] = []
    for edge in bit_edges(track):
        level = message_levels(track, edge)
        bits = [int(v < 0) for v in level]
        at = 2
        while at + SUBFRAME <= len(bits):
            frame = read_subframe(bits[at - 2 : at + SUBFRAME], edge + at * PERIODS_PER_BIT)
            if frame:
                found.append((int(np.abs(level[at : at + SUBFRAME]).sum()), frame))
            at += SUBFRAME if frame else 1
    # A wrong edge can work too, only less well. Of two that overlap, the stronger one is right.
    out: list[Subframe] = []
    for _, frame in sorted(found, key=lambda f: -f[0]):
        if all(abs(frame.period - other.period) >= SUBFRAME * PERIODS_PER_BIT for other in out):
            out.append(frame)
    return sorted(out, key=lambda f: f.period)


def read_subframe(bits: Sequence[int], period: int) -> Subframe | None:
    """302 bits: the last two before the subframe, and the subframe."""
    words = []
    for k in range(10):
        word = read_word(bits[k * WORD : (k + 1) * WORD + 2])
        if word is None or (k == 0 and word[:8] != PREAMBLE):
            return None
        words.append(tuple(word))
    number = unsigned(words[1][19:22])
    # The second word holds the time at which the next subframe begins, counted in subframes.
    time = (unsigned(words[1][:17]) - 1) * SECONDS_PER_SUBFRAME % 604800
    return Subframe(number, time, period, tuple(words)) if 1 <= number <= 5 else None


@dataclass(frozen=True)
class Ephemeris:
    """What a satellite says about its orbit and its clock. Angles in radians, distances in metres, time in seconds."""

    satellite: int
    week: int  # modulo 1024
    accuracy: int
    health: int
    issue_clock: int
    issue: int
    group_delay: float
    clock_time: float
    clock: float
    clock_rate: float
    clock_bend: float
    time: float
    root_axis: float
    eccentricity: float
    mean_anomaly: float
    mean_motion_change: float
    perigee: float
    node: float
    node_rate: float
    inclination: float
    inclination_rate: float
    cuc: float
    cus: float
    crc: float
    crs: float
    cic: float
    cis: float


PI = 3.1415926535898  # exactly this many digits: the satellites' numbers were made with it (section 20.3.3.4.3.2)
Pieces = list[tuple[int, int, int]]  # word, first bit, last bit, as in Figure 20-1

# name: subframe, where the bits are, whether it has a sign, and what one step is worth (Tables 20-I and 20-III)
LAYOUT: dict[str, tuple[int, Pieces, bool, float]] = {
    "week": (1, [(3, 1, 10)], False, 1),
    "accuracy": (1, [(3, 13, 16)], False, 1),
    "health": (1, [(3, 17, 22)], False, 1),
    "issue_clock": (1, [(3, 23, 24), (8, 1, 8)], False, 1),
    "group_delay": (1, [(7, 17, 24)], True, 2**-31),
    "clock_time": (1, [(8, 9, 24)], False, 2**4),
    "clock_bend": (1, [(9, 1, 8)], True, 2**-55),
    "clock_rate": (1, [(9, 9, 24)], True, 2**-43),
    "clock": (1, [(10, 1, 22)], True, 2**-31),
    "issue": (2, [(3, 1, 8)], False, 1),
    "crs": (2, [(3, 9, 24)], True, 2**-5),
    "mean_motion_change": (2, [(4, 1, 16)], True, 2**-43 * PI),
    "mean_anomaly": (2, [(4, 17, 24), (5, 1, 24)], True, 2**-31 * PI),
    "cuc": (2, [(6, 1, 16)], True, 2**-29),
    "eccentricity": (2, [(6, 17, 24), (7, 1, 24)], False, 2**-33),
    "cus": (2, [(8, 1, 16)], True, 2**-29),
    "root_axis": (2, [(8, 17, 24), (9, 1, 24)], False, 2**-19),
    "time": (2, [(10, 1, 16)], False, 2**4),
    "cic": (3, [(3, 1, 16)], True, 2**-29),
    "node": (3, [(3, 17, 24), (4, 1, 24)], True, 2**-31 * PI),
    "cis": (3, [(5, 1, 16)], True, 2**-29),
    "inclination": (3, [(5, 17, 24), (6, 1, 24)], True, 2**-31 * PI),
    "crc": (3, [(7, 1, 16)], True, 2**-5),
    "perigee": (3, [(7, 17, 24), (8, 1, 24)], True, 2**-31 * PI),
    "node_rate": (3, [(9, 1, 24)], True, 2**-43 * PI),
    "inclination_rate": (3, [(10, 9, 22)], True, 2**-43 * PI),
}
ISSUE_AGAIN: Pieces = [(10, 1, 8)]  # subframe 3 repeats the issue number


def pick(words: Sequence[Sequence[int]], pieces: Pieces) -> list[int]:
    return [bit for word, first, last in pieces for bit in words[word - 1][first - 1 : last]]


def ephemeris(satellite: int, frames: list[Subframe]) -> Ephemeris | None:
    """Put the first three subframes together, if all three are there and belong to the same issue."""
    words = {f.number: f.words for f in frames}
    if not {1, 2, 3} <= words.keys():
        return None
    values: dict[str, float] = {}
    for name, (frame, pieces, has_sign, step) in LAYOUT.items():
        read: Callable[[Sequence[int]], int] = signed if has_sign else unsigned
        values[name] = read(pick(words[frame], pieces)) * step
    again = unsigned(pick(words[3], ISSUE_AGAIN))
    if not values["issue"] == again == int(values["issue_clock"]) % 256:
        return None  # new data came in between
    whole = {f.name for f in fields(Ephemeris) if f.type is int}
    return Ephemeris(satellite, **{k: int(v) if k in whole else v for k, v in values.items()})  # type: ignore[arg-type]


@dataclass(frozen=True)
class Ionosphere:
    """Eight numbers that describe how much the upper air slows the signal down today."""

    alpha: tuple[float, float, float, float]
    beta: tuple[float, float, float, float]


def ionosphere(frames: list[Subframe]) -> Ionosphere | None:
    """It is on page 18 of subframe 4, which comes only once in 12.5 minutes."""
    for f in frames:
        if f.number == 4 and unsigned(f.words[2][2:8]) == 56:
            data = [b for w in f.words[2:] for b in w]
            v = [signed(data[k : k + 8]) for k in range(8, 72, 8)]
            a = (v[0] * 2**-30, v[1] * 2**-27, v[2] * 2**-24, v[3] * 2**-24)
            return Ionosphere(a, (v[4] * 2.0**11, v[5] * 2.0**14, v[6] * 2.0**16, v[7] * 2.0**16))
    return None
