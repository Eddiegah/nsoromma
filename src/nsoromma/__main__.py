"""The command line: python -m nsoromma FILE --rate 4e6, or python -m nsoromma demo"""

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np

from . import fake
from .position import to_map
from .receiver import Result, receive
from .recording import KINDS, Recording

AKWATIA = (6.0400, -0.8000, 160.0)


def report(result: Result) -> dict[str, object]:
    print("\nsatellite  frequency  strength  message")
    took = ", ".join(f"{name} {seconds:.2f} s" for name, seconds in result.seconds.items())
    used = {h.ephemeris.satellite for h in result.heard}
    for f in result.found:
        said = f"{len(result.frames[f.satellite])} parts read" if f.satellite in used else "not enough of it"
        print(f"{f.satellite:9d}  {f.doppler:+6.0f} Hz  {f.strength:8.1f}  {said}")
    if not result.fixes:
        print("\nNo position. It takes four satellites, and about 40 seconds to hear where they are.")
        return {"satellites": sorted(used), "fixes": []}
    places = np.array([f.place for f in result.fixes])
    latitude, longitude, height = to_map(places.mean(axis=0))
    print(f"\nPosition   {latitude:.6f}, {longitude:.6f}, {height:.0f} m above the ellipsoid")
    print(f"           the mean of {len(places)} answers, from {len(used)} satellites")
    print(f"On a map   https://www.openstreetmap.org/?mlat={latitude:.6f}&mlon={longitude:.6f}#map=18")
    print(f"Time       {took}")
    fixes = [{"time": round(f.time, 6), "place": [round(v, d) for v, d in zip(f.map, (8, 8, 3))]} for f in result.fixes]
    return {"satellites": sorted(used), "mean": [latitude, longitude, height], "fixes": fixes}


def main() -> None:
    parser = argparse.ArgumentParser(prog="nsoromma", description="Finds the place where a GPS recording was made.")
    parser.add_argument("file", help="a recording, or the word demo to make one")
    parser.add_argument("--rate", type=float, help="samples per second")
    parser.add_argument("--kind", choices=KINDS, default="int16", help="how the samples are stored")
    parser.add_argument("--seconds", type=float, help="use only the beginning")
    parser.add_argument("--readable", action="store_true", help="use the Python version, which gives the same result")
    parser.add_argument("--save", type=Path, help="write all positions to this JSON file")
    args = parser.parse_args()
    if args.file == "demo":
        with tempfile.TemporaryDirectory() as folder:
            print("Making 25 seconds of static, as an antenna in Akwatia, Ghana, would have received it...")
            recording = fake.make(fake.Scene(AKWATIA), Path(folder) / "demo.bin")
            print("Looking for satellites in it...")
            result = report(receive(recording, readable=args.readable))
        print(f"The truth  {AKWATIA[0]:.6f}, {AKWATIA[1]:.6f}, {AKWATIA[2]:.0f} m")
    else:
        if not args.rate:
            parser.error("--rate is needed for a recording")
        result = report(receive(Recording(Path(args.file), args.rate, args.kind), args.seconds, readable=args.readable))
    if args.save:
        args.save.write_text(json.dumps(result, indent=1) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
