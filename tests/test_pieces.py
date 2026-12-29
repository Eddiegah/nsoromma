import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from nsoromma import codes, fake, message, orbit
from nsoromma.position import Heard, direction, from_map, solve, to_map, upper_air
from nsoromma.recording import Recording
from nsoromma.search import search
from nsoromma.track import Track

# Table 3-Ia of the specification: the first ten chips, in octal, and by how many chips the second register is late.
FIRST_CHIPS = [1440, 1620, 1710, 1744, 1133, 1455, 1131, 1454, 1626, 1504, 1642, 1750, 1764, 1772, 1775, 1776, 1156,
               1467, 1633, 1715, 1746, 1763, 1063, 1706, 1743, 1761, 1770, 1774, 1127, 1453, 1625, 1712]  # fmt: skip
DELAYS = [5, 6, 7, 8, 17, 18, 139, 140, 141, 251, 252, 254, 255, 256, 257, 258, 469, 470, 471, 472, 473, 474, 509, 512,
          513, 514, 515, 516, 859, 860, 861, 862]  # fmt: skip
SKY, AIR = fake.sky()


@pytest.mark.parametrize("satellite", codes.SATELLITES)
def test_codes_are_those_of_the_specification(satellite):
    bits = codes.bits(satellite)
    first, rest = bits[0], bits[1:10]
    assert f"{first}{int(''.join(map(str, rest)), 2):03o}" == str(FIRST_CHIPS[satellite - 1])
    # The table describes every code in a second way, which has to give the same 1023 chips.
    g1 = codes.shift_register([3, 10], (10,))
    g2 = codes.shift_register([2, 3, 6, 8, 9, 10], (10,))
    late = DELAYS[satellite - 1]
    assert bits == tuple(g1[k] ^ g2[(k - late) % 1023] for k in range(1023))


def test_codes_hardly_resemble_each_other():
    spectra = np.fft.fft(np.stack([codes.code(s) for s in codes.SATELLITES]))
    for i, a in enumerate(spectra):
        for j, b in enumerate(spectra):
            alike = np.round(np.fft.ifft(a * np.conj(b)).real).astype(int)
            if i == j:
                assert alike[0] == 1023
                alike = alike[1:]
            assert set(alike) <= {-65, -1, 63}


@pytest.mark.parametrize("kind", ["int16", "1bit"])
@settings(max_examples=50, deadline=None)
@given(start=st.integers(0, 700), count=st.integers(0, 700))
def test_any_part_of_a_recording(tmp_path_factory, kind, start, count):
    path = tmp_path_factory.mktemp("r") / "r.bin"
    rng = np.random.default_rng(1)
    if kind == "int16":
        pairs = rng.integers(-900, 900, 1280)
        path.write_bytes(pairs.astype("<i2").tobytes())
    else:
        pairs = rng.choice([1, -1], 1280)
        numbers = [int("".join("01"[int(v < 0)] for v in pairs[k : k + 64]), 2) for k in range(0, 1280, 64)]
        path.write_bytes(np.array(numbers, dtype="<u8").tobytes())
    want = (pairs[::2] + 1j * pairs[1::2])[start : start + count]
    recording = Recording(path, 1e6, kind)
    assert recording.length == 640
    assert np.array_equal(recording.read(start, count), want)


words = st.lists(st.integers(0, 1), min_size=24, max_size=24)
pair = st.tuples(st.integers(0, 1), st.integers(0, 1))


@given(words, pair, st.booleans(), st.sets(st.integers(0, 31), max_size=3))
def test_words_are_checked(data, before, upside_down, wrong):
    sent = [*before, *(b ^ before[1] for b in data), *message.check_bits(data, before)]
    received = [b ^ upside_down for b in sent]
    assert message.read_word(received) == data
    # Up to three wrong bits are always noticed. This is what the Hamming code of the specification promises.
    if wrong:
        assert message.read_word([b ^ (k in wrong) for k, b in enumerate(received)]) is None


def made_up_track(bits, late=0):
    level = np.repeat(1 - 2 * np.array(bits), 20)[late:]
    prompt = np.stack([level, np.zeros_like(level)], axis=1)
    return Track(1, 4e6, np.arange(len(prompt)) * 4000.0, np.zeros(len(prompt)), prompt)


@pytest.mark.parametrize("late", [0, 1, 7, 19])
def test_a_message_survives_the_trip(late):
    for e in SKY[::5]:
        bits = [1, 0, 0] + [b for k in range(5) for b in fake.frame_bits(e, AIR, 368604 - 6 + 6 * k)]
        frames = message.subframes(made_up_track(bits, late))
        assert [(f.number, f.time) for f in frames] == list(zip((4, 5, 1, 2, 3), range(368598, 368628, 6)))
        assert frames[0].period == 60 - late
        again = message.ephemeris(e.satellite, frames)
        # The file rounds its numbers, some of them roughly. They still have to land on the same step.
        for name, (_, _, _, step) in message.LAYOUT.items():
            if name != "accuracy":
                assert abs(getattr(again, name) - getattr(e, name)) < step / 4, name
        air = message.ionosphere(frames)
        assert air.alpha == pytest.approx(AIR.alpha, rel=1e-3) and air.beta == pytest.approx(AIR.beta, rel=1e-3)


def test_old_and_new_orbits_are_not_mixed():
    e = SKY[0]
    frames = {n: message.Subframe(n, 0, 0, w) for n, w in by_number(e).items()}
    other = by_number(message.Ephemeris(**{**vars(e), "issue": (e.issue + 1) % 256}))
    assert message.ephemeris(1, list(frames.values())) is not None
    for n in (2, 3):
        mixed = {**frames, n: message.Subframe(n, 0, 0, other[n])}
        assert message.ephemeris(1, list(mixed.values())) is None


def by_number(e):
    out = {}
    for time in range(0, 30, 6):
        for f in message.subframes(made_up_track([0, 0] + fake.frame_bits(e, AIR, time))):
            out[f.number] = f.words
    return out


def test_two_messages_agree_where_the_satellite_is():
    """Every two hours a satellite gets new numbers. In the middle both have to describe the same place and clock."""
    compared = 0
    for a in SKY:
        for b in SKY:
            if a.satellite == b.satellite and b.time - a.time == 7200 and a.health == b.health == 0:
                middle = (a.time + b.time) / 2
                assert np.linalg.norm(orbit.position(a, middle) - orbit.position(b, middle)) < 2
                assert abs(orbit.clock_error(a, middle) - orbit.clock_error(b, middle)) * orbit.LIGHT < 1
                compared += 1
    assert compared == 48


def test_new_week():
    assert orbit.since(10, 604790) == 20 and orbit.since(604790, 10) == -20


@given(st.floats(-90, 90), st.floats(-179.9, 179.9), st.floats(-1000, 30000))
def test_map_and_back(latitude, longitude, height):
    again = to_map(from_map(latitude, longitude, height))
    assert again[0] == pytest.approx(latitude, abs=1e-9) and again[2] == pytest.approx(height, abs=1e-4)
    if abs(latitude) < 89.999:
        assert again[1] == pytest.approx(longitude, abs=1e-9)


def test_known_places_and_directions():
    assert from_map(0, 0, 0) == pytest.approx([6378137, 0, 0])
    assert from_map(90, 0, 0) == pytest.approx([0, 0, 6356752.314245], abs=1e-3)  # published for WGS 84
    here = from_map(6.04, -0.8, 160)
    north, east = direction(here, from_map(6.05, -0.8, 160)), direction(here, from_map(6.04, -0.79, 160))
    assert math.degrees(north[1]) == pytest.approx(0, abs=0.01) and math.degrees(east[1]) == pytest.approx(90, abs=0.01)
    assert direction(here, from_map(6.04, -0.8, 1e6))[0] == pytest.approx(math.pi / 2)


def test_upper_air_at_night_and_at_two_in_the_afternoon():
    def straight_up(time):
        return upper_air(AIR, 6.0, 0.0, math.pi / 2, 0.0, time)

    night, day = straight_up(2 * 3600), max(straight_up(h * 3600) for h in range(24))
    assert night == pytest.approx(5e-9 * orbit.LIGHT * (1 + 16 * 0.03**3))
    assert day == straight_up(14 * 3600) and day > 2 * night


@settings(max_examples=30, deadline=None)
@given(st.floats(-89, 89), st.floats(-180, 180), st.floats(0, 9000))
def test_places_all_over_the_world(latitude, longitude, height):
    """Without noise, from the exact times at which the signals were sent."""
    scene = fake.Scene((latitude, longitude, height))
    here, received = from_map(*scene.place), scene.begin + 0.25
    heard = []
    for e in scene.visible():
        sent = fake.sent_when(e, here, AIR, received)
        frame = message.Subframe(1, math.floor(sent) - 1, 0, ())
        k = np.arange(2100)  # periods that begin a whole number of milliseconds after the frame
        start = (frame.time + k / 1000 - sent) * 4e6
        heard.append(Heard(Track(e.satellite, 4e6, start, np.zeros(2100), np.zeros((2100, 2), int)), frame, e))
    fix = solve(heard, 0.0, AIR)
    assert np.linalg.norm(fix.place - here) < 0.5
    assert fix.time == pytest.approx(received, abs=1e-8)
    assert solve(heard[:3], 0.0, AIR) is None


def test_nothing_is_found_in_noise():
    rng = np.random.default_rng(3)
    noise = rng.normal(size=2 * 50 * 2048).astype(np.float32).view(np.complex64)
    assert search(noise, 2.048e6) == []
