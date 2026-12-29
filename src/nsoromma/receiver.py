"""All steps together: from a recording to a place."""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np

from . import message
from .message import Ionosphere, Subframe
from .position import Fix, Heard, solve
from .recording import Recording
from .search import PERIODS, Found, search
from .track import Track, follow

SETTLE = 1.5  # seconds that the loops get to find the exact timing before it is used


@dataclass(frozen=True)
class Result:
    found: list[Found]
    tracks: dict[int, Track]
    frames: dict[int, list[Subframe]]
    heard: list[Heard]
    air: Ionosphere | None
    fixes: list[Fix]


def receive(recording: Recording, seconds: float | None = None, every: float = 0.5, workers: int = 4) -> Result:
    found = search(recording.read(0, round(recording.rate / 1000) * PERIODS), recording.rate)
    periods = None if seconds is None else round(seconds * 1000)
    with ProcessPoolExecutor(workers) as pool:
        followed = list(pool.map(follow, [recording] * len(found), found, [periods] * len(found)))
    tracks = {t.satellite: t for t in followed}
    frames = {s: message.subframes(t) for s, t in tracks.items()}
    heard = []
    for satellite, track in tracks.items():
        e = message.ephemeris(satellite, frames[satellite])
        if e is not None and e.health == 0:
            heard.append(Heard(track, frames[satellite][0], e))
    air = next((a for f in frames.values() if (a := message.ionosphere(f))), None)
    end = min((t.start[-1] for t in followed), default=0.0)
    begin = max((t.start[0] for t in followed), default=0.0)
    fixes = [
        solve(heard, float(s), air) for s in np.arange(begin + SETTLE * recording.rate, end, every * recording.rate)
    ]
    return Result(found, tracks, frames, heard, air, [f for f in fixes if f])
