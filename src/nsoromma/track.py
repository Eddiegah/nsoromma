"""Step 2: follow one satellite.

The satellite moves, so its frequency and the arrival of its code change all the time. Two loops keep up with them.
One compares the angle of the signal with the angle that was expected and corrects the frequency. The other compares a
copy of the code that comes too early with one that comes too late, and corrects the timing until both fit equally well.

Everything that is added up is a whole number, as in the chips of real receivers: the samples, the wave that removes the
frequency, and the code. Whole numbers can be added in any order without any error. The rest is a few steps per
millisecond with +, -, *, / and the square root, which every computer rounds in the same way. So the fast engine, which
does all this in another order, can be held to exactly the same results.
"""

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .codes import CARRIER, CHIP_RATE, CHIPS, code
from .recording import Recording
from .search import Found

PERIOD = 1e-3  # seconds
CARRIER_BANDWIDTH = 18.0  # Hz. Wider follows faster, narrower lets less noise in
CODE_BANDWIDTH = 1.0  # Hz. The carrier loop already tells how fast the code moves, so this one can be slow
DAMPING = 0.7071
# A loop of second order: PULL corrects the angle at once, LEARN corrects the frequency for good. Both in Hz per radian.
NATURAL = CARRIER_BANDWIDTH * 8 * DAMPING / (4 * DAMPING**2 + 1)
PULL, LEARN = 2 * DAMPING * NATURAL / (2 * math.pi), NATURAL**2 * PERIOD / (2 * math.pi)
SHIFT = 4 * CODE_BANDWIDTH * PERIOD / 2  # chips of correction. Half, because the copies are half a chip early and late

# One turn of the wave in 16 steps. The rounding costs 1% of the signal.
STEPS = 16
WAVE = np.array([[round(127 * f((k + 0.5) * 2 * math.pi / STEPS)) for f in (math.cos, math.sin)] for k in range(STEPS)])
TURN = 2**32  # angles are counted in this many parts of a turn


@dataclass(frozen=True)
class Track:
    """One entry per code period, which is one millisecond."""

    satellite: int
    rate: float
    start: NDArray[np.float64]  # the sample, with its fraction, at which the period begins
    doppler: NDArray[np.float64]  # Hz
    prompt: NDArray[np.int64]  # what is left without code and carrier: I, which has the message, and Q


def size(i: int, q: int) -> float:
    return math.sqrt(float(i) * float(i) + float(q) * float(q))


def follow(recording: Recording, found: Found, periods: int | None = None) -> Track:
    rate, total = recording.rate, recording.length
    chips = code(found.satellite).astype(np.int64)
    halves = np.arange(2 * CHIPS + 3) - 1.0  # in half chips: from half a chip before the code to one after it
    start, doppler, angle = found.start, found.doppler, 0
    steady = doppler  # the frequency without the quick corrections
    width = rate / (CHIP_RATE * (1 + doppler / CARRIER))  # samples per chip
    if start < width:
        start += CHIPS * width  # so that the early copy does not begin before the recording
    starts: list[float] = []
    dopplers: list[float] = []
    prompts: list[tuple[int, int]] = []
    while periods is None or len(starts) < periods:
        # The first sample of every half chip.
        edges = np.ceil(start + halves * (width / 2)).astype(np.int64)
        first, last = int(edges[0]), int(edges[-1])
        if last > total:
            break
        step = math.floor(doppler / rate * TURN + 0.5)
        turned = (angle + step * np.arange(last - first)) % TURN
        wave = WAVE[turned * STEPS // TURN]
        pairs = recording.pairs(first, last - first).astype(np.int64)
        still = np.zeros((last - first + 1, 2), np.int64)
        still[1:, 0] = np.cumsum(pairs[:, 0] * wave[:, 0] + pairs[:, 1] * wave[:, 1])
        still[1:, 1] = np.cumsum(pairs[:, 1] * wave[:, 0] - pairs[:, 0] * wave[:, 1])
        half = np.diff(still[edges - first], axis=0)  # the sum over every half chip
        # The early copy begins half a chip before the code, the late one half a chip after it.
        early, prompt, late = (
            (int(chips @ whole[:, 0]), int(chips @ whole[:, 1]))
            for whole in (half[k : k + 2 * CHIPS : 2] + half[k + 1 : k + 2 * CHIPS + 1 : 2] for k in range(3))
        )
        starts.append(start)
        dopplers.append(doppler)
        prompts.append(prompt)

        # The sine of the angle that is wrong. A bit of the message turns the signal by half a turn, and the sign of I
        # takes that out again.
        length = size(*prompt)
        wrong = (prompt[1] if prompt[0] >= 0 else -prompt[1]) / length if length else 0.0
        steady += LEARN * wrong
        following = steady + PULL * wrong
        # How much the signal comes before the expected time.
        a, b = size(*early), size(*late)
        before = (a - b) / (a + b) if a + b else 0.0
        start += (CHIPS - SHIFT * before) * width
        # The next period begins with another sample, and the angle has to be the one that belongs to it.
        doppler, width = following, rate / (CHIP_RATE * (1 + following / CARRIER))
        angle = (angle + step * (math.ceil(start - width / 2) - first)) % TURN
    return Track(
        found.satellite, rate, np.array(starts), np.array(dopplers), np.array(prompts, np.int64).reshape(-1, 2)
    )


WINDOW = 200  # periods that are judged together
FOLLOWED = 0.25  # a signal of 25 dB-Hz. Noise alone gives 0, plus or minus 0.07


def followed(track: Track) -> list[tuple[int, int]]:
    """From which period to which the signal was really there, and not only noise.

    If the angle is right, the whole signal is in I and nothing but noise in Q. Without a signal both are the same.
    """
    power = track.prompt.astype(np.float64) ** 2
    whole = len(power) // WINDOW
    i, q = power[: whole * WINDOW].reshape(whole, WINDOW, 2).sum(axis=1).T
    good = np.concatenate([[False], i - q > FOLLOWED * (i + q), [False]])
    ends = np.flatnonzero(good[1:] != good[:-1]) * WINDOW
    return [(int(a), int(b)) for a, b in zip(ends[::2], ends[1::2])]
