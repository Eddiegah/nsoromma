"""Compiles the engine and puts it next to the Python files. Not needed for `pip install .`."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent


def build(root: Path = ROOT) -> None:
    folder, place = root / "build", root / "src" / "nsoromma"
    cmake = [sys.executable, "-m", "cmake"]
    steps = [
        [*cmake, "-S", str(root), "-B", str(folder), f"-DPython_EXECUTABLE={sys.executable}"],
        [*cmake, "--build", str(folder), "--config", "Release", "--parallel"],
        [*cmake, "--install", str(folder), "--config", "Release", "--prefix", str(place.parent)],
    ]
    for step in steps:
        done = subprocess.run(step, capture_output=True, text=True)
        lines = [line for line in done.stdout.splitlines() if "MSB8029" not in line]  # "this is a temporary folder"
        warnings = [line for line in lines if "warning " in line or "error " in line]
        if warnings:
            print("\n".join(warnings))
        if done.returncode:
            sys.exit(done.stdout[-3000:] + done.stderr[-3000:])


if __name__ == "__main__":
    build()
