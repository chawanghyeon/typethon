import tracemalloc

from native import long_function

from typethon import driver

STEPS = 250
BYTES_PER_STEP = 64_000


def compile_peak(steps: int) -> int:
    source = long_function(steps)
    tracemalloc.start()
    try:
        driver.to_c(source)
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_compiling_a_function_twice_as_long_takes_at_most_about_twice_the_memory() -> None:
    short, long = compile_peak(STEPS), compile_peak(2 * STEPS)
    assert long < 2.5 * short, (short, long)
    assert long < 2 * STEPS * BYTES_PER_STEP, long
