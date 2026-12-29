"""The code that every satellite repeats a thousand times per second (section 3.2.1.3).

It looks like noise, but it is the output of two shift registers. Each satellite combines them in its own way, so a
receiver that knows the recipe can tell the satellites apart, although all of them use the same frequency.
"""

from functools import cache

import numpy as np
from numpy.typing import NDArray

CHIPS = 1023  # the length of the code
CHIP_RATE = 1.023e6  # chips per second, so one code takes exactly one millisecond
CARRIER = 1575.42e6  # Hz, the frequency called L1

# Which two cells of the second register satellite 1, 2, 3... adds up (Table 3-Ia).
TAPS = [(2, 6), (3, 7), (4, 8), (5, 9), (1, 9), (2, 10), (1, 8), (2, 9), (3, 10), (2, 3), (3, 4), (5, 6), (6, 7),
        (7, 8), (8, 9), (9, 10), (1, 4), (2, 5), (3, 6), (4, 7), (5, 8), (6, 9), (1, 3), (4, 6), (5, 7), (6, 8), (7, 9),
        (8, 10), (1, 6), (2, 7), (3, 8), (4, 9)]  # fmt: skip
SATELLITES = range(1, len(TAPS) + 1)


def shift_register(feedback: list[int], outputs: tuple[int, ...]) -> list[int]:
    """Ten cells that start as ones. In every step the sum of some cells enters on the left. Cells count from 1."""
    cells = [1] * 10
    out = []
    for _ in range(CHIPS):
        out.append(sum(cells[k - 1] for k in outputs) % 2)
        cells = [sum(cells[k - 1] for k in feedback) % 2, *cells[:-1]]
    return out


@cache
def bits(satellite: int) -> tuple[int, ...]:
    g1 = shift_register([3, 10], (10,))
    g2 = shift_register([2, 3, 6, 8, 9, 10], TAPS[satellite - 1])
    return tuple(a ^ b for a, b in zip(g1, g2))


@cache
def code(satellite: int) -> NDArray[np.float32]:
    """The code as it is sent: +1 for a 0 and -1 for a 1."""
    chips = 1 - 2 * np.array(bits(satellite), dtype=np.float32)
    chips.flags.writeable = False
    return chips
