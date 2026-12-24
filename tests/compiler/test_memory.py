import subprocess
import sys
import tracemalloc
from pathlib import Path

from support import cache
from support.native import GUARD, TIMEOUT, long_function, program_c
from support.reached import reached

from typethon import driver

STEPS = 250
BYTES_PER_STEP = 64_000
C_STEPS = 1000


def compile_peak(steps: int) -> int:
    source = long_function(steps)
    tracemalloc.start()
    try:
        driver.to_c(source)
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def c_compiler_peak(steps: int, workdir: Path) -> int:
    script = (
        "import resource, sys\n"
        "from pathlib import Path\n"
        "from typethon import driver\n"
        "from typethon.codegen.headers import CProgram\n"
        "code, out = CProgram(sys.stdin.read()), Path(sys.argv[1])\n"
        "driver.compile_c(code, out.with_suffix('.c'), driver.executable_flags(False, False), out)\n"
        "print(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)\n"
    )
    out, code = workdir / f"long{steps}", program_c(long_function(steps)).text

    def peak() -> int:
        command = [sys.executable, "-c", script, str(out)]
        return int(
            subprocess.run(command, input=code, capture_output=True, text=True, check=True, timeout=4 * TIMEOUT).stdout
        )

    return cache.observed("c_memory", (cache.toolchain(), script, reached(code)), peak)


def test_compiling_a_function_twice_as_long_takes_at_most_about_twice_the_memory() -> None:
    short, long = compile_peak(STEPS), compile_peak(2 * STEPS)
    assert long < 2.5 * short, (short, long)
    assert long < 2 * STEPS * BYTES_PER_STEP, long


def test_the_c_compiler_takes_at_most_about_twice_the_memory_for_a_function_twice_as_long(tmp_path: Path) -> None:
    short, long = c_compiler_peak(C_STEPS, tmp_path), c_compiler_peak(2 * C_STEPS, tmp_path)
    assert long < 2.1 * short, (short, long)


def test_the_unicode_tables_a_program_needs_are_built_in_little_memory() -> None:
    source = (
        "def main() -> None:\n"
        '    s = "Ab c"\n'
        '    print(s.upper(), s.lower(), s.isalpha(), s.isdigit(), [s], int("7"))\n' + GUARD
    )
    tracemalloc.start()
    try:
        driver.to_c(source)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 8 * 2**20, peak
