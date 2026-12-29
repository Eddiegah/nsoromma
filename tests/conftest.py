import os

from hypothesis import Phase, settings

os.environ["OPENBLAS_NUM_THREADS"] = "1"  # the satellites already share the processor

# For scripts/break_it.py, which only asks whether a test fails, not what the smallest failing case is. The same cases
# every time, so that a bug is not caught by luck in one run and missed in the next.
settings.register_profile(
    "no-shrink", phases=[Phase.explicit, Phase.generate], deadline=None, database=None, derandomize=True
)
