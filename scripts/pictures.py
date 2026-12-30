"""Writes the numbers behind the pictures to web/public/data/. Everything comes out of the recording from Spain.

Needs both the recording and data/map/castelldefels.json, see README.md.
"""

import json
import math
import tempfile
from itertools import combinations
from pathlib import Path

import numpy as np
from limits import Liar, noisy

from nsoromma import orbit
from nsoromma.codes import CHIP_RATE, SATELLITES, code
from nsoromma.message import bit_edges, message_levels
from nsoromma.position import Fix, direction, from_map, solve
from nsoromma.receiver import Result, receive
from nsoromma.recording import Recording
from nsoromma.search import thinner

ROOT = Path(__file__).parent.parent
SPAIN = ROOT / "data/spain/2013_04_04_GNSS_SIGNAL_at_CTTC_SPAIN/2013_04_04_GNSS_SIGNAL_at_CTTC_SPAIN.dat"
OUT = ROOT / "web/public/data"
PLACE = (41.274835, 1.987695, 75.0)
EAST, NORTH = 83784.7, 111059.2  # metres in a degree there
COLUMNS = 64  # over one code
MOMENTS = [0.03, 0.06, 0.12, 0.25, 0.5, 1, 2, 5, 12, 50]  # milliseconds that are listened to


def landscape(recording: Recording) -> np.ndarray:
    """For every moment, satellite and column: the highest power found there at any frequency. The mean is 1."""
    samples, rate = thinner(recording.read(0, 4000 * int(MOMENTS[-1])), recording.rate)
    n = round(rate / 1000)
    chip = (np.arange(n) * CHIP_RATE / rate).astype(int) % 1023
    wanted = np.conj(np.fft.fft(np.stack([code(s)[chip] for s in SATELLITES])))
    blocks = samples.reshape(-1, n)
    t = np.arange(blocks.size).reshape(blocks.shape) / rate
    column = np.arange(n) * COLUMNS // n
    starts = np.flatnonzero(np.diff(column, prepend=-1))
    out = np.zeros((len(MOMENTS), len(SATELLITES), COLUMNS), np.float32)
    total = np.zeros(len(MOMENTS))
    dopplers = np.arange(-14000.0, 14001, 250)
    parts = [round(ms * n) for ms in MOMENTS if ms < 1]  # so many samples of the first code, and silence after them
    pieces = np.stack([np.where(np.arange(n) < k, blocks[0], 0) for k in parts])
    whole = [int(ms) for ms in MOMENTS if ms >= 1]
    for doppler in dopplers:
        wave = np.exp(-2j * np.pi * doppler * t).astype(np.complex64)
        first = np.fft.fft(pieces * wave[0])
        waves = np.fft.fft(blocks * wave)
        for s, w in enumerate(wanted):
            power = np.cumsum(np.abs(np.fft.ifft(waves * w)) ** 2, axis=0)
            for m, line in enumerate([*(np.abs(np.fft.ifft(first * w)) ** 2), *(power[ms - 1] for ms in whole)]):
                out[m, s] = np.maximum(out[m, s], np.maximum.reduceat(line, starts))
                total[m] += line.mean()
    heights: np.ndarray = out / (total / len(dopplers) / len(SATELLITES))[:, None, None]
    return heights


def quiet(samples: np.ndarray, count: int) -> np.ndarray:
    """A stretch without the short bursts of something else on the air, which would make everything else look flat."""
    pieces = samples[: len(samples) // count * count].reshape(-1, count)
    calmest: np.ndarray = pieces[np.argmin(np.abs(pieces).max(axis=1) / pieces.std(axis=1))]
    return calmest


def sky(result: Result) -> list[dict[str, object]]:
    """Where the satellites were, as they said themselves, in the middle of the recording."""
    fix = result.fixes[len(result.fixes) // 2]
    here = from_map(*PLACE)
    out = []
    strength = {f.satellite: f.strength for f in result.found}
    for h in result.heard:
        e, sent = h.ephemeris, h.sent(fix.sample)
        assert sent is not None
        elevation, azimuth = direction(here, orbit.position(e, sent))
        path = [orbit.position(e, sent + k * 600) for k in range(-18, 19)]  # three hours before and after
        out.append(
            {
                "satellite": e.satellite,
                "strength": round(strength[e.satellite], 1),
                "place": [round(float(v)) for v in orbit.position(e, sent)],
                "path": [[round(float(v) / 1000) for v in p] for p in path],
                "elevation": round(math.degrees(elevation), 1),
                "azimuth": round(math.degrees(azimuth) % 360, 1),
                "distance": round(float(np.linalg.norm(orbit.position(e, sent) - here)) / 1000),
                "frequency": round(float(np.median(result.tracks[e.satellite].doppler))),
            }
        )
    return out


def bits(result: Result, satellite: int) -> dict[str, object]:
    """One subframe of the message: the signal in every millisecond of its first two words, and what it says."""
    track = result.tracks[satellite]
    frame = next(f for f in result.frames[satellite] if f.number == 1)
    edge = bit_edges(track)[0]
    levels = message_levels(track, edge)
    first = (frame.period - edge) // 20
    loud = float(np.abs(track.prompt[:, 0]).mean())
    piece = track.prompt[frame.period : frame.period + 1200]
    e = next(h.ephemeris for h in result.heard if h.ephemeris.satellite == satellite)
    return {
        "satellite": satellite,
        "i": [round(float(v) / loud, 2) for v in piece[:, 0]],
        "q": [round(float(v) / loud, 2) for v in piece[:, 1]],
        "bits": "".join("1" if v < 0 else "0" for v in levels[first : first + 300]),
        "words": ["".join(map(str, w)) for w in frame.words],
        "time": frame.time,
        "week": e.week,
        "orbit": {"root_axis": e.root_axis, "eccentricity": e.eccentricity, "inclination": e.inclination},
    }


def town() -> dict[str, list[list[int]]]:
    """The street map, in decimetres to the east and north of the place that was found."""
    elements = json.loads((ROOT / "data/map/castelldefels.json").read_text(encoding="utf8"))["elements"]

    def flat(shape: list[dict[str, float]]) -> list[int]:
        line: list[int] = []
        for p in shape:
            xy = [round((p["lon"] - PLACE[1]) * EAST * 10), round((p["lat"] - PLACE[0]) * NORTH * 10)]
            if line[-2:] != xy:
                line += xy
        return line

    wide = {
        **{"motorway": 14, "trunk": 11, "secondary": 9, "tertiary": 8, "residential": 6, "unclassified": 6},
        **{"living_street": 5, "pedestrian": 5, "service": 4},
        **{"motorway_link": 7, "trunk_link": 7, "tertiary_link": 6},
    }
    roads, houses, green, water, rails, coast = [], [], [], [], [], []
    for e in elements:
        tags, shape = e.get("tags", {}), e.get("geometry")
        if not shape:
            continue
        line = flat(shape)
        closed = line[:2] == line[-2:]
        if "building" in tags and closed:
            levels = tags.get("building:levels", "")
            height = float(levels) * 3 if levels.replace(".", "", 1).isdigit() else 0  # 0: not in the map
            houses.append([round(height * 10), 1 if tags.get("short_name") == "CTTC" else 0, *line[:-2]])
        elif tags.get("highway") in wide:
            roads.append([wide[tags["highway"]], *line])
        elif tags.get("railway") == "rail":
            rails.append(line)
        elif tags.get("natural") == "coastline":
            coast.append(line)
        elif tags.get("natural") == "water" and closed:
            water.append(line[:-2])
        elif closed and (tags.get("landuse") or tags.get("leisure")):
            green.append(line[:-2])
    return {"roads": roads, "houses": houses, "green": green, "water": water, "rails": rails, "coast": coast}


def on_roof(places: list[list[float]], houses: list[list[int]]) -> int:
    """How many answers lie inside the outline of the building of CTTC. A line to the east crosses it an odd number of
    times from there."""
    outline = next(np.array(h[2:]).reshape(-1, 2) / 10 for h in houses if h[1])
    inside = 0
    for x, y, _ in places:
        crossings = 0
        for (ax, ay), (bx, by) in zip(outline, np.roll(outline, -1, axis=0)):
            crossings += (ay > y) != (by > y) and x < ax + (y - ay) / (by - ay) * (bx - ax)
        inside += int(crossings) % 2
    return inside


def answers(result: Result) -> list[list[float]]:
    out = []
    for f in result.fixes:
        latitude, longitude, height = f.map
        east, north = (longitude - PLACE[1]) * EAST, (latitude - PLACE[0]) * NORTH
        out.append([round(east, 2), round(north, 2), round(height - PLACE[2], 2)])
    return out


def on_map(fix: Fix) -> list[int]:
    """Decimetres to the east and north of the usual answer."""
    latitude, longitude, _ = fix.map
    return [round((longitude - PLACE[1]) * EAST * 10), round((latitude - PLACE[0]) * NORTH * 10)]


def play(result: Result) -> dict[str, object]:
    """What the receiver says with fewer satellites, with one that is 300 metres wrong, and with more noise.

    The key names the satellites, and after a dash the wrong one: "1,11,13,20-13".
    """
    out: dict[str, object] = {}
    samples = [f.sample for f in result.fixes][::5]
    order = sorted(result.heard, key=lambda h: h.ephemeris.satellite)
    for count in range(4, len(order) + 1):
        for chosen in combinations(order, count):
            name = ",".join(str(h.ephemeris.satellite) for h in chosen)
            for liar in (None, *chosen):
                group = [Liar(h.track, h.spans, h.ephemeris) if h is liar else h for h in chosen]
                fixes = [f for s in (samples if liar is None else samples[::3]) if (f := solve(group, s))]
                key = name if liar is None else f"{name}-{liar.ephemeris.satellite}"
                out[key] = {
                    "at": [on_map(f) for f in fixes],
                    "refused": sorted({f.refused for f in fixes if f.refused}),
                }
    with tempfile.TemporaryDirectory() as folder:
        noise = [{"added": d, "read": len(r.heard), "at": [on_map(f) for f in r.fixes]} for d, r in noisy(Path(folder))]
    return {"satellites": out, "noise": noise}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    recording = Recording(SPAIN, 4e6)
    result = receive(recording)
    grid = landscape(recording)
    grid.astype("<f4").tofile(OUT / "landscape.bin")
    found = [f.satellite for f in result.found]
    story = {
        "columns": COLUMNS,
        "moments": MOMENTS,
        "found": found,
        "static": [int(v) for v in quiet(np.fromfile(SPAIN, "<i2", 400_000)[::2], 500)],
        "sky": sky(result),
        "bits": bits(result, 1),
        "answers": answers(result),
    }
    (OUT / "play.json").write_text(json.dumps(play(result), separators=(",", ":")), encoding="utf8", newline="\n")
    (OUT / "story.json").write_text(json.dumps(story, separators=(",", ":")), encoding="utf8", newline="\n")
    streets, places = town(), answers(result)
    roof = {"answers": len(places), "on the building of CTTC": on_roof(places, streets["houses"])}
    (ROOT / "results/roof.json").write_text(json.dumps(roof, indent=1) + "\n", encoding="utf8", newline="\n")
    print(roof)
    (OUT / "town.json").write_text(json.dumps(streets, separators=(",", ":")), encoding="utf8", newline="\n")
    for m, ms in enumerate(MOMENTS):
        best = grid[m].max(axis=1)
        others = max(float(b) for s, b in enumerate(best, 1) if s not in found)
        print(ms, "ms:", {s: round(float(best[s - 1]), 1) for s in found}, "others up to", round(others, 1))
