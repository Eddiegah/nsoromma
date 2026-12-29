"""Reads the official collection of satellite messages, published every day in the RINEX 2 format.

The receiver does not need it. It is a second opinion: what was read out of the static has to be the same.
"""

from pathlib import Path

from .message import Ephemeris, Ionosphere

# The numbers of a message in the order of the file, after the clock. None is not needed.
ORDER = ["issue", "crs", "mean_motion_change", "mean_anomaly", "cuc", "eccentricity", "cus", "root_axis", "time", "cic",
         "node", "cis", "inclination", "crc", "perigee", "node_rate", "inclination_rate", None, "week", None,
         None, "health", "group_delay", "issue_clock"]  # fmt: skip


def number(text: str) -> float:
    return float(text.replace("D", "E")) if text.strip() else 0.0


def read(path: Path) -> tuple[list[Ephemeris], Ionosphere | None]:
    lines = path.read_text(encoding="ascii").splitlines()
    header = next(i for i, line in enumerate(lines) if "END OF HEADER" in line)
    air = {}
    for line in lines[:header]:
        if line[60:].startswith(("ION ALPHA", "ION BETA")):
            values = [number(line[k : k + 12]) for k in range(2, 50, 12)]
            air[line[60:].split()[1]] = (values[0], values[1], values[2], values[3])
    out = []
    for i in range(header + 1, len(lines) - 7, 8):
        first = lines[i]
        clock = [number(first[k : k + 19]) for k in (22, 41, 60)]
        values = [number(line[k : k + 19]) for line in lines[i + 1 : i + 8] for k in (3, 22, 41, 60)]
        named = {name: v for name, v in zip(ORDER, values) if name}
        day = int(named["time"] // 86400)
        hour, minute, second = int(first[12:14]), int(first[15:17]), number(first[17:22])
        clock_time = day * 86400 + hour * 3600 + minute * 60 + second
        # Near midnight the clock and the orbit may refer to different days. They are never half a day apart.
        clock_time += 86400 * round((named["time"] - clock_time) / 86400)
        whole = {k: int(named.pop(k)) for k in ("issue", "week", "health", "issue_clock")}
        whole["week"] %= 1024
        out.append(
            Ephemeris(satellite=int(first[:2]), accuracy=-1, clock_time=clock_time % 604800, clock=clock[0],
                      clock_rate=clock[1], clock_bend=clock[2], **whole, **named)  # type: ignore[arg-type]
        )  # fmt: skip
    ion = Ionosphere(air["ALPHA"], air["BETA"]) if len(air) == 2 else None
    return out, ion
