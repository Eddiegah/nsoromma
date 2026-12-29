"""Recordings of the radio: numbers in pairs, called I and Q, that together make one complex number per sample."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

Samples = NDArray[np.complex64]
KINDS = {"int16": (4, 1), "1bit": (8, 32)}  # the size of a block in bytes, and how many samples it holds


@dataclass(frozen=True)
class Recording:
    """`kind` tells how the samples are stored.

    int16: I and Q as two 16-bit numbers.
    1bit: only the signs, 32 samples in a 64-bit number, the first sample in its highest two bits. Because the lowest
    byte of a number comes first in the file, reading byte by byte mixes the samples up. The satellites are then still
    found, but ten times weaker.
    """

    path: Path
    rate: float  # samples per second
    kind: str = "int16"

    @property
    def length(self) -> int:
        size, samples = KINDS[self.kind]
        return self.path.stat().st_size // size * samples

    def bytes(self) -> NDArray[np.uint8]:
        """The whole file. The system reads each part only when it is used."""
        return np.memmap(self.path, dtype=np.uint8, mode="r")

    def pairs(self, start: int, count: int) -> NDArray[np.int16]:
        """I and Q in two columns. Fewer than `count` rows come back at the end of the file."""
        size, samples = KINDS[self.kind]
        first, last = start // samples, -(-(start + count) // samples)
        raw = np.fromfile(self.path, dtype=np.uint8, count=(last - first) * size, offset=first * size)
        raw = raw[: len(raw) // size * size]
        if self.kind == "int16":
            values = raw.view("<i2").astype(np.int16)
        else:
            values = 1 - 2 * np.unpackbits(raw.reshape(-1, size)[:, ::-1]).astype(np.int16)
        return values.reshape(-1, 2)[start - first * samples :][:count]

    def read(self, start: int, count: int) -> Samples:
        """The same as complex numbers."""
        return self.pairs(start, count).astype(np.float32).view(np.complex64)[:, 0]
