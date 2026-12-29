from typing import Any

import numpy as np
from numpy.typing import NDArray

Bytes = NDArray[np.uint8]
Codes = NDArray[np.int8]

def follow(
    bytes: Bytes,
    kind: str,
    rate: float,
    codes: Codes,
    found: list[tuple[int, float, float]],
    pull: float,
    learn: float,
    shift: float,
    wave: NDArray[np.int32],
    periods: int,
    threads: int,
    plain: bool = False,
) -> list[tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.int64]]]: ...
def search(
    bytes: Bytes,
    kind: str,
    rate: float,
    codes: Codes,
    periods: int,
    steps: int,
    needed: float,
    clearly: float,
    threads: int,
    plain: bool = False,
) -> list[tuple[int, float, float, float]]: ...
def fourier(
    re: NDArray[np.float32], im: NDArray[np.float32], plain: bool = False
) -> tuple[NDArray[Any], NDArray[Any]]: ...
def kernels() -> str: ...
