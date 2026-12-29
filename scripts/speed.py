"""Times the engine on the two recordings in data/ and writes results/speed.json. Takes about two minutes."""

import json
import statistics
from pathlib import Path

import numpy as np

from nsoromma import _engine
from nsoromma.receiver import Result, receive
from nsoromma.recording import Recording

ROOT = Path(__file__).parent.parent
SPAIN = "spain/2013_04_04_GNSS_SIGNAL_at_CTTC_SPAIN/2013_04_04_GNSS_SIGNAL_at_CTTC_SPAIN.dat"
RECORDINGS = {
    "spain": (Recording(ROOT / "data" / SPAIN, 4e6), 100.0),
    "labsat": (Recording(ROOT / "data/labsat/LabSat-1bitquant.LS3W", 15e6, "1bit"), 60.0),
}


def same(a: Result, b: Result) -> bool:
    return a.tracks.keys() == b.tracks.keys() and all(
        np.array_equal(getattr(a.tracks[s], name), getattr(b.tracks[s], name))
        for s in a.tracks
        for name in ("start", "doppler", "prompt")
    )


if __name__ == "__main__":
    out: dict[str, object] = {"kernels": _engine.kernels()}
    for name, (recording, seconds) in RECORDINGS.items():
        for threads in (1, 4):
            runs = [receive(recording, seconds, workers=threads).seconds for _ in range(4)][
                1:
            ]  # the first reads the disk
            took = {step: round(statistics.median(r[step] for r in runs), 2) for step in runs[0]}
            out[f"{name}, {threads} threads"] = {"recorded": seconds, **took}
            print(name, threads, "threads", took, f"{seconds / sum(took.values()):.1f} times real time", flush=True)
    recording = RECORDINGS["spain"][0]
    slow, fast = receive(recording, 36, readable=True), receive(recording, 36)
    out["readable version, spain, 36 seconds, 4 processes"] = {k: round(v, 2) for k, v in slow.seconds.items()}
    out["same results"] = same(slow, fast)
    print("readable", slow.seconds, "fast", fast.seconds, "same:", same(slow, fast))
    (ROOT / "results/speed.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf8", newline="\n")
