"""Where does the receiver stop working? Writes results/limits_<part>.json.

The part is one of damage, noise, satellites and strength.
"""

import json
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import replace
from itertools import combinations
from pathlib import Path

import numpy as np

from nsoromma import fake
from nsoromma.position import Heard, east_north_up, from_map, solve
from nsoromma.receiver import Result, receive
from nsoromma.recording import Recording

ROOT = Path(__file__).parent.parent
SPAIN = ROOT / "data/spain/2013_04_04_GNSS_SIGNAL_at_CTTC_SPAIN/2013_04_04_GNSS_SIGNAL_at_CTTC_SPAIN.dat"
USUAL = from_map(41.274835, 1.987695, 75.0)  # the mean of all answers from the undamaged recording
SECONDS = 36


def flat(place: np.ndarray, truth: np.ndarray) -> float:
    east, north, _ = east_north_up(truth) @ (place - truth)
    return float(np.hypot(east, north))


def summary(result: Result, truth: np.ndarray) -> dict[str, object]:
    away = [flat(f.place, truth) for f in result.fixes]
    out: dict[str, object] = {"found": len(result.found), "read": len(result.heard), "answers": len(away)}
    if away:
        out |= {"median": round(float(np.median(away)), 1), "worst": round(max(away), 1)}
    return out


def damage(folder: Path) -> Iterator[dict[str, object]]:
    """60 seconds of the real recording, in which something happens after 30."""
    second, path = 16_000_000, folder / "damage.bin"  # bytes per second
    loud = np.fromfile(SPAIN, "<i2", second // 2).std()
    cases = {  # bytes that are left out, and seconds that are replaced
        "nothing": (0, 0),
        "one sample missing": (4, 0),
        "5 ms missing": (80_000, 0),
        "5.3 ms missing": (84_800, 0),
        "1 s of noise": (second, 1),
        "10 s of noise": (10 * second, 10),
    }
    for name, (missing, noisy) in cases.items():
        rng = np.random.default_rng(1)
        with SPAIN.open("rb") as source, path.open("wb") as file:
            for k in range(60):
                if k == 30:
                    source.seek(missing, 1)
                    for _ in range(noisy):
                        file.write(np.rint(rng.normal(size=second // 2) * loud).astype("<i2").tobytes())
                if not 30 <= k < 30 + noisy:
                    file.write(source.read(second))
        result = receive(Recording(path, 4e6))
        when = np.array([f.sample / 4e6 for f in result.fixes])
        after = when[when > 30 + noisy]
        back = round(float(after[0]) - 30 - noisy, 1) if len(after) else None
        yield {"what": name, **summary(result, USUAL), "seconds until the next answer": back}


def noisy(folder: Path) -> Iterator[tuple[int, Result]]:
    """The real recording with more and more noise added. Its own noise counts as 1."""
    for decibel in (0, 3, 6, 9, 12, 14, 16, 18):
        extra = np.sqrt(10 ** (decibel / 10) - 1)
        rng, path = np.random.default_rng(decibel), folder / "noise.bin"
        with SPAIN.open("rb") as source, path.open("wb") as file:
            for _ in range(SECONDS):
                x = np.frombuffer(source.read(16_000_000), "<i2").astype(np.float32)
                x = (x + x.std() * extra * rng.standard_normal(len(x), np.float32)) / max(1.0, extra)
                file.write(np.clip(np.rint(x), -32768, 32767).astype("<i2").tobytes())
        yield decibel, receive(Recording(path, 4e6))


def noise(folder: Path) -> Iterator[dict[str, object]]:
    for decibel, result in noisy(folder):
        yield {"added": decibel, **summary(result, USUAL)}


def satellites(_: Path) -> Iterator[dict[str, object]]:
    """Every choice of 4, 5, 6 and 7 satellites, first as they are, then with one of them 300 metres wrong."""
    result = receive(Recording(SPAIN, 4e6), SECONDS)
    samples = [f.sample for f in result.fixes][::4]
    for count in (4, 5, 6, 7):
        away, bad, silent, hidden, blamed, unfair = [], [], 0, 0, 0, 0
        for chosen in combinations(result.heard, count):
            for sample in samples:
                fix = solve(list(chosen), sample)
                if fix:
                    away.append(flat(fix.place, USUAL))
                liar = chosen[int(sample) % count]
                fix = solve([Liar(h.track, h.spans, h.ephemeris) if h is liar else h for h in chosen], sample)
                if fix is None:
                    silent += 1
                elif fix.refused == liar.ephemeris.satellite:
                    blamed += 1
                else:
                    hidden += fix.refused is None
                    unfair += fix.refused is not None
                    bad.append(flat(fix.place, USUAL))
        one_lies = {
            "silent": silent,
            "right one left out": blamed,
            "wrong one left out": unfair,
            "not noticed": hidden,
            "worst": round(max(bad, default=0.0), 1),
        }
        yield {
            "satellites": count,
            "answers": len(away),
            "median": round(float(np.median(away)), 1),
            "95 of 100": round(float(np.percentile(away, 95)), 1),
            "worst": round(max(away), 1),
            "one lies": one_lies,
        }


class Liar(Heard):
    def sent(self, sample: float) -> float | None:
        time = super().sent(sample)
        return None if time is None else time - 1e-6  # one millionth of a second is 300 metres


def strength(folder: Path) -> Iterator[dict[str, object]]:
    """Made-up recordings, in which the strength is known."""
    scene = fake.Scene((-41.29, 174.78, 20.0), lowest=30)
    for decibel in (45, 40, 37, 35, 33):
        result = receive(fake.make(replace(scene, strength=decibel), folder / "strength.bin"))
        yield {"dB-Hz": decibel, "in the sky": len(scene.visible()), **summary(result, from_map(*scene.place))}


if __name__ == "__main__":
    part = sys.argv[1]
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        for row in {"damage": damage, "noise": noise, "satellites": satellites, "strength": strength}[part](
            Path(folder)
        ):
            rows.append(row)
            print(row, flush=True)
    (ROOT / f"results/limits_{part}.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf8", newline="\n")
