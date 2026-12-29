"""Clean signals for the tests."""

import numpy as np

from nsoromma import codes


def carrier_and_code(satellite, doppler, count, rate=2.048e6):
    t = np.arange(count) / rate
    chip = (t * codes.CHIP_RATE * (1 + doppler / codes.CARRIER)).astype(int) % codes.CHIPS
    return codes.code(satellite)[chip] * np.exp(2j * np.pi * doppler * t)


def store(path, samples):
    path.write_bytes(np.rint(np.stack([samples.real, samples.imag], axis=1)).astype("<i2").tobytes())
