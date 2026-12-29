"""Step 2: follow one satellite.

The satellite moves, so its frequency and the arrival of its code change all the time. Two loops keep up with them.
One compares the angle of the signal with the angle that was expected and corrects the frequency. The other compares a
copy of the code that comes too early with one that comes too late, and corrects the timing until both fit equally well.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .codes import CARRIER, CHIP_RATE, CHIPS, code
from .recording import Recording
from .search import Found

PERIOD = 1e-3  # seconds
SPACING = 0.5  # chips that the early copy is early, and the late copy late
CARRIER_BANDWIDTH = 18.0  # Hz. Wider follows faster, narrower lets less noise in
CODE_BANDWIDTH = 1.0  # Hz. The carrier loop already tells how fast the code moves, so this one can be slow
DAMPING = 0.7071


@dataclass(frozen=True)
class Track:
    """One entry per code period, which is one millisecond."""

    satellite: int
    rate: float
    start: NDArray[np.float64]  # the sample, with its fraction, at which the period begins
    doppler: NDArray[np.float64]  # Hz
    prompt: NDArray[np.complex128]  # the signal that is left without code and carrier. The message is in its real part


def follow(recording: Recording, found: Found, periods: int | None = None) -> Track:
    rate = recording.rate
    chips = np.concatenate([code(found.satellite)[-1:], code(found.satellite), code(found.satellite)[:1]])
    # A loop of second order: `pull` corrects the angle at once, `learn` corrects the frequency for good.
    natural = CARRIER_BANDWIDTH * 8 * DAMPING / (4 * DAMPING**2 + 1)
    pull, learn = 2 * DAMPING * natural, natural**2 * PERIOD

    start, doppler, angle = found.start, found.doppler, 0.0
    steady = doppler  # the frequency without the quick corrections
    starts: list[float] = []
    dopplers: list[float] = []
    prompts: list[complex] = []
    ahead, first = recording.read(0, 0), 0  # a piece of the recording, and where it begins
    piece = round(rate / 10)
    total = recording.length
    while periods is None or len(starts) < periods:
        speed = CHIP_RATE * (1 + doppler / CARRIER) / rate  # chips per sample
        end = start + CHIPS / speed
        a, b = int(np.ceil(start)), int(np.ceil(end))
        if b > total:
            break
        if b > first + len(ahead):
            ahead, first = recording.read(a, piece), a
        n = np.arange(a, b) - start
        turn = 2 * np.pi * doppler / rate
        wave = np.empty(b - a, np.complex64)  # e^(-i angle), with 32-bit numbers because that is three times as fast
        angles = (angle + turn * n).astype(np.float32)
        wave.real, wave.imag = np.cos(angles), -np.sin(angles)
        still = (ahead[a - first : b - first] * wave).view(np.float32).reshape(-1, 2).T
        chip = n * speed + 1  # the first entry of `chips` belongs to the period before
        early, prompt, late = (complex(*(still @ chips[(chip + s).astype(int)])) for s in (SPACING, 0.0, -SPACING))
        starts.append(start)
        dopplers.append(doppler)
        prompts.append(prompt)

        # The angle that is wrong. A bit of the message turns the signal by half a turn, and this does not notice it.
        wrong = float(np.arctan(prompt.imag / prompt.real)) if prompt.real else 0.0
        angle = (angle + turn * (end - start)) % (2 * np.pi)
        steady += learn * wrong / (2 * np.pi)
        doppler = steady + pull * wrong / (2 * np.pi)
        # How many chips the signal comes before the expected time.
        too_early, too_late = float(abs(early)), float(abs(late))
        before = (1 - SPACING) * (too_early - too_late) / (too_early + too_late) if too_early + too_late else 0.0
        start = end - 4 * CODE_BANDWIDTH * PERIOD * before / speed
    return Track(found.satellite, rate, np.array(starts), np.array(dopplers), np.array(prompts))
