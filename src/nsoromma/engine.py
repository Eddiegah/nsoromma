"""The fast engine, with the same two steps as search.py and track.py and the same results."""

from functools import cache

import numpy as np
from numpy.typing import NDArray

from . import _engine
from . import search as slow
from .codes import CHIPS, SATELLITES, code
from .recording import Recording
from .search import Found
from .track import LEARN, PULL, SHIFT, WAVE, Track


@cache
def codes() -> NDArray[np.int8]:
    return np.stack([code(s) for s in SATELLITES]).astype(np.int8)


def search(recording: Recording, threads: int, widest: float = slow.WIDEST) -> list[Found]:
    steps = round(widest / slow.STEP)
    needed = slow.needed_strength((2 * steps + 1) * 2 * CHIPS * len(SATELLITES), slow.PERIODS)
    found = _engine.search(
        recording.bytes(), recording.kind, recording.rate, codes(), slow.PERIODS, steps, needed, slow.CLEARLY, threads
    )
    return [Found(s + 1, doppler, start, strength, needed) for s, doppler, start, strength in found]


def follow(recording: Recording, found: list[Found], periods: int | None, threads: int) -> list[Track]:
    wanted = [(f.satellite - 1, f.start, f.doppler) for f in found]
    wave = WAVE.astype(np.int32)
    parts = _engine.follow(
        recording.bytes(), recording.kind, recording.rate, codes(), wanted, PULL, LEARN, SHIFT, wave,
        -1 if periods is None else periods, threads,
    )  # fmt: skip
    return [Track(f.satellite, recording.rate, *part) for f, part in zip(found, parts)]
