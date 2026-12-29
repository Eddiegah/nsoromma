"""Step 4: where am I?

Every satellite stamps its signal with the time. The later it arrives, the further away the satellite. The receiver's
own clock is wrong, so there are four unknowns: three for the place and one for the clock. Four satellites solve them,
and more satellites make the answer better.
"""

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from . import orbit
from .codes import CARRIER, CHIP_RATE
from .message import Ephemeris, Ionosphere, Subframe
from .orbit import LIGHT
from .track import PERIOD, Track

Vector = NDArray[np.float64]
RADIUS, FLATTENING = 6378137.0, 1 / 298.257223563  # the shape of the Earth, WGS 84


def to_map(p: Vector) -> tuple[float, float, float]:
    """Latitude and longitude in degrees and the height above the ellipsoid in metres."""
    squeeze = FLATTENING * (2 - FLATTENING)
    across = math.hypot(p[0], p[1])
    latitude = math.atan2(p[2], across * (1 - squeeze))
    for _ in range(10):
        bend = RADIUS / math.sqrt(1 - squeeze * math.sin(latitude) ** 2)
        latitude = math.atan2(p[2] + squeeze * bend * math.sin(latitude), across)
    bend = RADIUS / math.sqrt(1 - squeeze * math.sin(latitude) ** 2)
    # This way of writing the height also works at the poles.
    height = across * math.cos(latitude) + p[2] * math.sin(latitude) - RADIUS**2 / bend
    return math.degrees(latitude), math.degrees(math.atan2(p[1], p[0])), height


def from_map(latitude: float, longitude: float, height: float) -> Vector:
    lat, lon = math.radians(latitude), math.radians(longitude)
    squeeze = FLATTENING * (2 - FLATTENING)
    bend = RADIUS / math.sqrt(1 - squeeze * math.sin(lat) ** 2)
    across = (bend + height) * math.cos(lat)
    return np.array([across * math.cos(lon), across * math.sin(lon), (bend * (1 - squeeze) + height) * math.sin(lat)])


def east_north_up(place: Vector) -> NDArray[np.float64]:
    """Three rows that turn a difference in metres into east, north and up, as seen from `place`."""
    latitude, longitude, _ = to_map(place)
    a, b = math.radians(latitude), math.radians(longitude)
    return np.array(
        [
            [-math.sin(b), math.cos(b), 0],
            [-math.sin(a) * math.cos(b), -math.sin(a) * math.sin(b), math.cos(a)],
            [math.cos(a) * math.cos(b), math.cos(a) * math.sin(b), math.sin(a)],
        ]
    )


def direction(place: Vector, satellite: Vector) -> tuple[float, float]:
    """The height above the horizon and the compass direction, in radians."""
    east, north, up = east_north_up(place) @ (satellite - place)
    return math.atan2(up, math.hypot(east, north)), math.atan2(east, north)


def lower_air(elevation: float, height: float) -> float:
    """Metres that the air near the ground adds to the distance.

    Saastamoinen's model for average weather. The specification leaves this part to the receiver.
    """
    height = min(max(height, 0.0), 10000.0)
    pressure = 1013.25 * (1 - 2.2557e-5 * height) ** 5.2568
    temperature = 288.15 - 6.5e-3 * height
    vapour = 6.108 * 0.5 * math.exp((17.15 * temperature - 4684.0) / (temperature - 38.45))
    straight_up: float = 0.0022768 * pressure + 0.002277 * (1255.0 / temperature + 0.05) * vapour
    return straight_up / math.sin(max(elevation, math.radians(3)))


def upper_air(model: Ionosphere, latitude: float, longitude: float, elevation: float, azimuth: float, time: float
              ) -> float:  # fmt: skip
    """Metres that the ionosphere adds (Figure 20-4). As in the figure, angles are counted in half turns."""
    e = elevation / math.pi
    away = 0.0137 / (e + 0.11) - 0.022
    lat = min(max(latitude / 180 + away * math.cos(azimuth), -0.416), 0.416)
    lon = longitude / 180 + away * math.sin(azimuth) / math.cos(lat * math.pi)
    magnetic = lat + 0.064 * math.cos((lon - 1.617) * math.pi)
    local = (4.32e4 * lon + time) % 86400
    strength = max(sum(a * magnetic**n for n, a in enumerate(model.alpha)), 0.0)
    length = max(sum(b * magnetic**n for n, b in enumerate(model.beta)), 72000.0)
    x = 2 * math.pi * (local - 50400) / length
    slant = 1 + 16 * (0.53 - e) ** 3
    return LIGHT * slant * (5e-9 + (strength * (1 - x**2 / 2 + x**4 / 24) if abs(x) < 1.57 else 0.0))


@dataclass(frozen=True)
class Heard:
    """A satellite whose message was read."""

    track: Track
    frame: Subframe  # one whose time is known. All others are counted from it
    ephemeris: Ephemeris

    def sent(self, sample: float) -> float | None:
        """What the clock of the satellite showed when it sent what the antenna received at `sample`."""
        starts = self.track.start
        k = int(np.searchsorted(starts, sample, side="right")) - 1
        if not 0 <= k < len(starts) - 1:
            return None
        chips = (sample - float(starts[k])) * (1 + float(self.track.doppler[k]) / CARRIER) * CHIP_RATE / self.track.rate
        return self.frame.time + (k - self.frame.period) * PERIOD + chips / CHIP_RATE


@dataclass(frozen=True)
class Fix:
    sample: float
    time: float  # seconds of the GPS week
    place: Vector
    misfit: dict[int, float]  # metres that are left over, for each satellite
    weakness: float  # metres of error in the place for each metre of error in a distance. Bad geometry makes it large

    @property
    def map(self) -> tuple[float, float, float]:
        return to_map(self.place)


def solve(satellites: list[Heard], sample: float, air: Ionosphere | None = None) -> Fix | None:
    measured = [(h.ephemeris, t) for h in satellites if (t := h.sent(sample)) is not None]
    if len(measured) < 4:
        return None
    sent = np.array([t - orbit.clock_error(e, t) for e, t in measured])
    where = np.array([orbit.position(e, t) for (e, _), t in zip(measured, sent)])
    place = np.zeros(3)  # start at the centre of the Earth
    # The clock is counted in metres from the signal that was sent last. As seconds of the week it would be too coarse.
    newest = float(sent.max())
    late = (newest - sent) * LIGHT
    clock = 0.07 * LIGHT
    for _ in range(12):
        near_ground = 6.2e6 < np.linalg.norm(place) < 6.6e6
        rows, misses, weights = [], [], []
        for s, behind in zip(where, late):
            # While the signal travels, the Earth turns, and its axes with it.
            turn = orbit.EARTH_TURNS * float(np.linalg.norm(s - place)) / LIGHT
            s = np.array([s[0] + turn * s[1], s[1] - turn * s[0], s[2]])
            distance = float(np.linalg.norm(s - place))
            slower, weight = 0.0, 1.0
            if near_ground:
                latitude, longitude, height = to_map(place)
                elevation, azimuth = direction(place, s)
                slower = lower_air(elevation, height)
                if air:
                    slower += upper_air(air, latitude, longitude, elevation, azimuth, newest + clock / LIGHT)
                weight = math.sin(max(elevation, math.radians(3)))  # low signals cross more air and are less sure
            rows.append([*(place - s) / distance, -1.0])
            misses.append(clock + behind - distance - slower)
            weights.append(weight)
        a, b, w = np.array(rows), np.array(misses), np.array(weights)[:, None]
        step = np.linalg.lstsq(a * w, b * w[:, 0], rcond=None)[0]
        place = place + step[:3]
        clock += float(step[3])
        if np.linalg.norm(step) < 1e-4 and near_ground:
            break
    else:
        return None
    spread = np.linalg.inv(a.T @ a)
    left = b - a @ step
    return Fix(sample, newest + clock / LIGHT, place, {e.satellite: float(m) for (e, _), m in zip(measured, left)},
               math.sqrt(float(np.trace(spread[:3, :3]))))  # fmt: skip
