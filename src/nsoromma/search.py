"""Step 1: which satellites are in the static?

The signal is far weaker than the noise. But multiply it by the right code, shifted by the right amount, and shifted by
the right frequency, and a whole millisecond of it adds up in one direction, while the noise does not. The search tries
every shift of the code at once with a Fourier transform, for every frequency the movement of the satellite can cause.
"""

import math
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .codes import CARRIER, CHIP_RATE, CHIPS, SATELLITES, code
from .recording import Samples

PERIODS = 50  # milliseconds that are looked at
STEP = 250.0  # Hz between two tries. The signal fades by at most 6% when it lies halfway between two
CHANCE = 1e-3  # of finding a satellite in pure noise, for the whole search
CLEARLY = 1.3  # times higher than any other peak of the same satellite


@dataclass(frozen=True)
class Found:
    satellite: int
    doppler: float  # Hz, how much higher the frequency arrives
    start: float  # the sample at which a code begins
    strength: float  # the peak, compared with the average of the noise
    needed: float  # the strength that noise alone reaches once in a thousand searches


def thinner(samples: Samples, rate: float) -> tuple[Samples, float]:
    """The search does not need more than four samples per chip. Averages of neighbours keep the rest of the signal."""
    group = max(int(rate // (4 * CHIP_RATE)), 1)
    while round(rate / 1000) % group:
        group -= 1
    return samples[: len(samples) // group * group].reshape(-1, group).mean(axis=1), rate / group


def powers(samples: Samples, rate: float, dopplers: NDArray[np.float64]) -> Iterator[NDArray[np.float32]]:
    """For every frequency: how strong each satellite is (rows), for every shift of its code (columns)."""
    n = round(rate / 1000)
    chip = (np.arange(n) * CHIP_RATE / rate).astype(int) % CHIPS
    wanted = np.conj(np.fft.fft(np.stack([code(s)[chip] for s in SATELLITES])))
    blocks = samples[: len(samples) // n * n].reshape(-1, n)
    t = np.arange(blocks.size).reshape(blocks.shape) / rate
    for doppler in dopplers:
        waves = np.fft.fft(blocks * np.exp(-2j * np.pi * doppler * t).astype(np.complex64))
        # Within a millisecond the waves are added, between milliseconds only their power: a bit of the message may turn
        # the signal upside down at any of them.
        yield np.stack([(np.abs(np.fft.ifft(waves * w)) ** 2).sum(axis=0) for w in wanted])


def reached_by_noise(level: float, periods: int) -> float:
    """The chance that noise reaches `level` times its average, when the power of `periods` milliseconds is added."""
    x = level * periods
    return sum(math.exp(k * math.log(x) - x - math.lgamma(k + 1)) for k in range(periods))


def needed_strength(tries: int, periods: int) -> float:
    low, high = 1.0, 100.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (low, middle) if reached_by_noise(middle, periods) * tries < CHANCE else (middle, high)
    return high


def finer_frequency(samples: Samples, rate: float, satellite: int, doppler: float, start: float) -> float:
    """The search leaves an error of up to 125 Hz. One number per millisecond is left after removing the code, and it
    turns with the frequency that is still wrong. Squaring it removes the message, which only turns it by half a turn.
    """
    chip_rate = CHIP_RATE * (1 + doppler / CARRIER)
    n = np.arange(len(samples))
    chip = (n - start) * chip_rate / rate
    period = np.floor(chip / CHIPS).astype(int)
    clean = samples * code(satellite)[np.floor(chip).astype(int) % CHIPS] * np.exp(-2j * np.pi * doppler * n / rate)
    inside = (period >= 0) & (period < period[-1])
    arrows = np.bincount(period[inside], clean.real[inside]) + 1j * np.bincount(period[inside], clean.imag[inside])
    size = 4096
    turning = np.abs(np.fft.fft(arrows**2, size))
    return doppler + float(np.fft.fftfreq(size, 1e-3)[np.argmax(turning)]) / 2


def two_best(line: NDArray[np.float32], chip: int) -> list[tuple[float, int]]:
    """The highest peak and the highest one that has nothing to do with it, because it is two chips or more away."""
    first = int(np.argmax(line))
    rest = line.copy()
    rest[np.arange(first - 2 * chip, first + 2 * chip + 1) % len(line)] = 0
    second = int(np.argmax(rest))
    return [(float(line[first]), first), (float(line[second]), second)]


def search(samples: Samples, rate: float, widest: float = 14000.0) -> list[Found]:
    """All satellites that neither noise nor another satellite can explain, the strongest first.

    `PERIODS` milliseconds of samples are enough. The satellites themselves cause 5 kHz at most, the rest of the range
    is for the radio, which may be tuned a little wrong.
    """
    samples = samples[: round(rate / 1000) * PERIODS]
    thin, thin_rate = thinner(samples, rate)
    dopplers = np.arange(-widest, widest + 1, STEP)
    tries = len(dopplers) * 2 * CHIPS * len(SATELLITES)  # two shifts per chip are different enough to count as two
    needed = needed_strength(tries, PERIODS)
    n, chip = round(thin_rate / 1000), math.ceil(thin_rate / CHIP_RATE)
    peaks: dict[int, list[tuple[float, int, float]]] = {s: [] for s in SATELLITES}
    noise = []
    for doppler, grid in zip(dopplers, powers(thin, thin_rate, dopplers)):
        noise.append(float(grid.mean()))
        for satellite, line in zip(SATELLITES, grid):
            peaks[satellite] += [(power, shift, float(doppler)) for power, shift in two_best(line, chip)]
    average = sum(noise) / len(noise)
    found = []
    for satellite, tried in peaks.items():
        peak, shift, doppler = max(tried)
        # A strong satellite also fits the code of another one a little, but then at many places equally well.
        apart = [p for p, s, _ in tried if 2 * chip < (s - shift) % n < n - 2 * chip]
        if peak / average > needed and peak > CLEARLY * max(apart):
            # The middle of the averaged samples lies a little later than the first of them.
            start = shift * rate / thin_rate + (rate / thin_rate - 1) / 2
            doppler = finer_frequency(samples, rate, satellite, doppler, start)
            found.append(Found(satellite, doppler, start, peak / average, needed))
    return sorted(found, key=lambda f: -f.strength)
