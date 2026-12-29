"""Where is the satellite, and how wrong is its clock? (Table 20-IV and section 20.3.3.3.3)"""

import math

import numpy as np
from numpy.typing import NDArray

from .message import Ephemeris

LIGHT = 2.99792458e8  # metres per second
GRAVITY = 3.986005e14  # of the Earth, m³/s²
EARTH_TURNS = 7.2921151467e-5  # radians per second
HALF_WEEK = 302400


def since(time: float, reference: float) -> float:
    """Seconds between two times of the week, also when a new week began between them."""
    return (time - reference + HALF_WEEK) % (2 * HALF_WEEK) - HALF_WEEK


def eccentric_anomaly(e: Ephemeris, time: float) -> float:
    motion = math.sqrt(GRAVITY) / e.root_axis**3 + e.mean_motion_change
    mean = e.mean_anomaly + motion * since(time, e.time)
    angle = mean
    for _ in range(10):
        angle += (mean - angle + e.eccentricity * math.sin(angle)) / (1 - e.eccentricity * math.cos(angle))
    return angle


def clock_error(e: Ephemeris, time: float) -> float:
    """How many seconds the clock of the satellite is ahead."""
    t = since(time, e.clock_time)
    # The clock also runs differently because the satellite's speed and height change along its orbit: relativity.
    relativity = -2 * math.sqrt(GRAVITY) / LIGHT**2 * e.eccentricity * e.root_axis
    relativity *= math.sin(eccentric_anomaly(e, time))
    return e.clock + e.clock_rate * t + e.clock_bend * t * t + relativity - e.group_delay


def position(e: Ephemeris, time: float) -> NDArray[np.float64]:
    """Metres from the centre of the Earth, on axes that turn with it."""
    t = since(time, e.time)
    anomaly = eccentric_anomaly(e, time)
    true = 2 * math.atan2(
        math.sqrt(1 + e.eccentricity) * math.sin(anomaly / 2), math.sqrt(1 - e.eccentricity) * math.cos(anomaly / 2)
    )
    latitude = true + e.perigee  # the angle along the orbit, not the latitude on a map
    s, c = math.sin(2 * latitude), math.cos(2 * latitude)
    u = latitude + e.cus * s + e.cuc * c
    radius = e.root_axis**2 * (1 - e.eccentricity * math.cos(anomaly)) + e.crs * s + e.crc * c
    tilt = e.inclination + e.inclination_rate * t + e.cis * s + e.cic * c
    node = e.node + (e.node_rate - EARTH_TURNS) * t - EARTH_TURNS * e.time
    x, y = radius * math.cos(u), radius * math.sin(u)
    return np.array(
        [
            x * math.cos(node) - y * math.cos(tilt) * math.sin(node),
            x * math.sin(node) + y * math.cos(tilt) * math.cos(node),
            y * math.sin(tilt),
        ]
    )
