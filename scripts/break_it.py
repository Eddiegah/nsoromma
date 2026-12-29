"""Plants one bug at a time in a copy of the project. The tests must catch every one of them.

`break_it.py` plants all of them, `break_it.py cpp` or `break_it.py py` one kind. The recordings in data/ are not used.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build import build

ROOT = Path(__file__).parent.parent
BUGS = [  # file, right, wrong
    ("codes.py", "(2, 6), (3, 7), (4, 8)", "(2, 6), (3, 8), (4, 8)"),
    ("codes.py", "g1 = shift_register([3, 10]", "g1 = shift_register([2, 10]"),
    ("search.py", "peak > CLEARLY * max(apart)", "True"),
    ("search.py", "peak / average > needed and", ""),
    ("search.py", "arrows**2, size", "arrows, size"),
    ("search.py", "(rate / thin_rate - 1) / 2", "(rate / thin_rate + 1) / 2"),
    ("track.py", "SHIFT * before", "-SHIFT * before"),
    ("track.py", "if prompt[0] >= 0 else -prompt[1]", "if prompt[0] >= 0 else prompt[1]"),
    ("track.py", "i - q > FOLLOWED * (i + q)", "i + q > 0"),
    ("track.py", "NATURAL**2 * PERIOD", "NATURAL * PERIOD"),
    ("message.py", "int(b) ^ before[1]", "int(b) ^ before[0]"),
    ("message.py", "check_bits(data, before) == [int(b) for b in bits[26:32]]", "True"),
    ("message.py", "for k in range(0, len(rows), 150)", "for k in range(0, 1, 150)"),
    ("message.py", "(unsigned(words[1][:17]) - 1)", "unsigned(words[1][:17])"),
    ("message.py", "== int(values[\"issue_clock\"]) % 256", ""),
    ("message.py", '"cis": (3, [(5, 1, 16)], True', '"cis": (3, [(5, 1, 16)], False'),
    ("orbit.py", "+ relativity - e.group_delay", "- e.group_delay"),
    ("orbit.py", "+ relativity - e.group_delay", "+ relativity"),
    ("orbit.py", "+ e.crs * s + e.crc * c", "+ e.crs * c + e.crc * s"),
    ("orbit.py", "+ e.inclination_rate * t", ""),
    ("orbit.py", "(time - reference + HALF_WEEK) % (2 * HALF_WEEK) - HALF_WEEK", "time - reference"),
    ("position.py", "s[0] + turn * s[1], s[1] - turn * s[0]", "s[0], s[1]"),
    ("position.py", "slower = lower_air(elevation, height)", "slower = 0.0"),
    ("position.py", "slower += upper_air(", "slower -= upper_air("),
    ("position.py", "(1 + float(self.track.doppler[k]) / CARRIER)", "1"),
    ("position.py", "zero(groups[-1][-1]) == zero(f)", "True"),
    ("position.py", "first = begin + SETTLE if k == 0", "first = begin if k == 0"),
    ("position.py", "if len(measured) < 6:", "if len(measured) < 5:"),
    ("position.py", "< DOUBT:\n        return fix", "< 1e9:\n        return fix"),
    ("receiver.py", "and e.health == 0", "and e.health != 0"),
    ("track.cpp", "if (start < width) start", "if (start < 0) start"),
    ("track.cpp", "+ edges_.back() > recording_.length", "+ edges_.back() >= recording_.length"),
    ("track.cpp", "4294967296.0 + 0.5", "4294967296.0"),
    ("track.cpp", "prompt.i >= 0 ?", "prompt.i > 0 ?"),
    ("track.cpp", "steady += loops_.learn * wrong;", "steady += loops_.learn * wrong * (1 + 1e-15);"),
    ("track.cpp", "7 - group % 8", "group % 8"),
    ("track.cpp", "return room + 2 * (first % 4)", "return room"),
    ("search.cpp", "best < kSize / 2 ?", "true ?"),
    ("search.cpp", "best.power > clearly * other", "true"),
    ("search.cpp", "&& apart(k, first.shift)", "&& k != first.shift"),
    ("search.cpp", "(thin.group - 1) / 2.0", "0.0"),
    ("kernels.cpp", "_mm256_set1_epi32(static_cast<int>(step * 8))", "_mm256_set1_epi32(static_cast<int>(step * 7))"),
    ("kernels.cpp", "angle += step * static_cast<std::uint32_t>(n);", ""),
    ("kernels.cpp", "_mm256_ceil_pd(at)", "_mm256_round_pd(at, 8)"),
    ("kernels.cpp", "for (; n + 8 <= count; n += 8)", "for (; n + 8 < count - 8; n += 9)"),
    ("kernels.cpp", "out(3, k, g - v), out(4, k, e - u)", "out(3, k, g + v), out(4, k, e - u)"),
    ("kernels.cpp", "Eight::all(-one[2 * k + 1])", "Eight::all(one[2 * k + 1])"),
]  # fmt: skip


def caught(bug: tuple[str, str, str]) -> bool:
    name, right, wrong = bug
    cpp = name.endswith(".cpp")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        for part in ("src", "tests"):
            leave = shutil.ignore_patterns("__pycache__", *(["*.pyd", "*.so"] if cpp else []))
            shutil.copytree(ROOT / part, Path(folder, part), ignore=leave)
        for part in ("CMakeLists.txt", "pyproject.toml"):
            shutil.copy(ROOT / part, folder)
        file = Path(folder, "src", "cpp" if cpp else "nsoromma", name)
        text = file.read_text(encoding="utf8")
        assert text.count(right) == 1, f"{right!r} is in {name} {text.count(right)} times"
        file.write_text(text.replace(right, wrong), encoding="utf8")
        if cpp:
            build(Path(folder))
        # The quick tests first.
        tests = ["tests/test_engine.py"] if cpp else [f"tests/test_{t}.py" for t in ("pieces", "engine", "receiver")]
        command = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider"]
        command += ["--hypothesis-profile", "no-shrink", *tests]
        run = subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=900)
        # 0: all passed. 1: a test failed. 2 to 5: pytest itself could not start. Anything else is a crash.
        assert run.returncode not in (2, 3, 4, 5), run.stdout + run.stderr
        return run.returncode != 0


if __name__ == "__main__":
    kind = "." + sys.argv[1] if len(sys.argv) > 1 else ""
    bugs = [bug for bug in BUGS if bug[0].endswith(kind)]
    for name, right, _ in bugs:  # all of them exist, before the long part begins
        text = (ROOT / "src" / ("cpp" if name.endswith(".cpp") else "nsoromma") / name).read_text(encoding="utf8")
        assert text.count(right) == 1, f"{right!r} is in {name} {text.count(right)} times"
    results = []
    with ThreadPoolExecutor(3) as pool:
        for (name, right, wrong), found in zip(bugs, pool.map(caught, bugs)):
            results.append({"file": name, "right": right, "wrong": wrong, "caught": found})
            print("caught" if found else "MISSED", f"{name}: {right!r}  ->  {wrong!r}", flush=True)
    good = sum(r["caught"] for r in results)
    print(f"{good} of {len(bugs)} planted bugs caught")
    if not kind:
        text = json.dumps(results, indent=1) + "\n"
        (ROOT / "results/planted_bugs.json").write_text(text, encoding="utf8", newline="\n")
    sys.exit(good != len(bugs))
