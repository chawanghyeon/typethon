import functools
import os
import resource
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from support.native import (
    CALLABLE,
    GNU_GCC,
    GUARD,
    OPTIMIZED,
    PROGRAMS,
    TIMEOUT,
    blamed,
    both,
    build_beside,
    build_program,
    case_line,
    expected_output,
    run_as_module,
    run_cases,
    run_cpython,
    run_native,
    runs_as_cpython,
)


def prints_as_cpython(path: Path, others: list[Path], sanitize: bool, folder: Path) -> None:
    build_beside(path, others, sanitize)
    got = run_native(path.read_text(), folder, path.stem, sanitize)
    assert got.returncode == 0, got.stderr
    assert got.stdout == expected_output(path)


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_output(path: Path, tmp_path: Path) -> None:
    prints_as_cpython(path, PROGRAMS, True, tmp_path)


@pytest.mark.parametrize("path", OPTIMIZED, ids=lambda p: p.stem)
def test_output_of_an_optimized_program(path: Path, tmp_path: Path) -> None:
    prints_as_cpython(path, OPTIMIZED, False, tmp_path)


@pytest.mark.skipif(not GNU_GCC, reason="gcc is not GNU gcc here; on macOS it is clang")
@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_gcc_builds_each_program_and_module_without_a_warning(
    path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CC", "gcc")
    built = [run_native(path.read_text(), tmp_path, path.stem, sanitize=False)]
    if path in CALLABLE:
        built.append(run_as_module(path, tmp_path))
    warned = run_cpython(path.read_text()).stderr if any(got.stderr for got in built) else ""
    for got in built:
        assert (got.returncode, got.stderr, got.stdout) == (0, warned, expected_output(path))


@pytest.mark.parametrize("path", [p for p in PROGRAMS if p.with_suffix(".out").exists()], ids=lambda p: p.stem)
def test_an_out_file_records_where_cpython_prints_something_else(path: Path) -> None:
    cpython = run_cpython(path.read_text())
    assert (cpython.returncode, cpython.stdout) != (0, path.with_suffix(".out").read_text())


EMPTY = "arg is an empty sequence" if sys.version_info < (3, 12) else "iterable argument is empty"
FLOOR_BY_ZERO = "integer division or modulo by zero" if sys.version_info < (3, 14) else "division by zero"
EMPTY_MAX = f"max() {EMPTY}"
EMPTY_MIN = f"min() {EMPTY}"
STORE_OUT_OF_RANGE = "list assignment index out of range"
TOO_BIG = "integer result does not fit in 64 bits"
SURROGATE = "a surrogate cannot be a character of a UTF-8 string"
NAN_ORDER = "a sort key is nan, which has no order"


def not_in_list(shown: str) -> str:
    return f"{shown} is not in list" if sys.version_info < (3, 14) else "list.index(x): x not in list"


PANICS = [
    ("grid = [[1], [2]]\n    z = 0\n    print(grid[5][1 // z])", "panic at line 5: list index out of range"),
    ("grid = [[1], [2]]\n    z = 0\n    grid[5][1 // z] = 3", "panic at line 5: list index out of range"),
    ("xs = [1]\n    print(xs[1])", "panic at line 4: list index out of range"),
    ("xs = [1]\n    print(xs[-2])", "panic at line 4: list index out of range"),
    ("n = 0\n    print(1 // n)", f"panic at line 4: {FLOOR_BY_ZERO}"),
    ("xs: list[int] = []\n    xs.pop()", "panic at line 4: pop from empty list"),
    ("xs = [1]\n    xs.pop(3)", "panic at line 4: pop index out of range"),
    ('s = "ab"\n    print(s[2])', "panic at line 4: string index out of range"),
    ('s = "ab"\n    print(s[-3])', "panic at line 4: string index out of range"),
    ('print("a".split(""))', "panic at line 3: empty separator"),
    ('print("abc".index("z"))', "panic at line 3: substring not found"),
    ("print(chr(1114112))", "panic at line 3: chr() arg not in range(0x110000)"),
    ("print(chr(55296))", "panic at line 3: a surrogate cannot be a character of a UTF-8 string"),
    ('n = 57343\n    print(f"{n:c}")', "panic at line 4: a surrogate cannot be a character of a UTF-8 string"),
    ('print(ord("ab"))', "panic at line 3: ord() expected a character, but string of length 2 found"),
    ("print(divmod(1, 0))", f"panic at line 3: {FLOOR_BY_ZERO}"),
    ("n = 0\n    print(1 / n)", "panic at line 4: division by zero"),
    ('print("a".center(3, "ab"))', "panic at line 3: The fill character must be exactly one character long"),
    ('d = {"a": 1}\n    print(d["b"])', "panic at line 4: 'b'"),
    ('d = {"a": [1]}\n    del d["b"]', "panic at line 4: 'b'"),
    ("d = {1: 2}\n    print(d.pop(3))", "panic at line 4: 3"),
    ("d = {True: 2}\n    print(d[False])", "panic at line 4: False"),
    ("xs = [1]\n    xs.remove(5)", "panic at line 4: list.remove(x): x not in list"),
    ('xs = ["a"]\n    print(xs.index("b"))', "panic at line 4: " + not_in_list("'b'")),
    ("xs = [1]\n    del xs[1]", "panic at line 4: list assignment index out of range"),
    ("n = 2\n    assert n > 5", "panic at line 4: assertion failed: n > 5"),
    ('n = 2\n    assert n > 5, f"n is {n}"', "panic at line 4: n is 2"),
    ("for i in range(0, 5, 0):\n        pass", "panic at line 3: range() arg 3 must not be zero"),
    ("n = -1\n    print(1 << n)", "panic at line 4: negative shift count"),
    ("n = -1\n    print(1 >> n)", "panic at line 4: negative shift count"),
    ('print(int("abc"))', "panic at line 3: invalid literal for int() with base 10: 'abc'"),
    ('print(int("1__0"))', "panic at line 3: invalid literal for int() with base 10: '1__0'"),
    ('print(int(" "))', "panic at line 3: invalid literal for int() with base 10: ' '"),
    ('print(int("9223372036854775808"))', "panic at line 3: integer result does not fit in 64 bits"),
    ("xs: list[int] = []\n    print(max(xs))", f"panic at line 4: {EMPTY_MAX}"),
    ("print(min(x for x in range(0)))", f"panic at line 3: {EMPTY_MIN}"),
    ("xs: list[str] = []\n    print(min(xs, key=len))", f"panic at line 4: {EMPTY_MIN}"),
    ("print(max([x for x in range(0)], key=abs))", f"panic at line 3: {EMPTY_MAX}"),
    ("print(sorted([1, 2], key=lambda x: x * 1e308 * 10.0 * 0.0))", f"panic at line 3: {NAN_ORDER}"),
    ("n = 9223372036854775807\n    print(n + 1)", "panic at line 4: integer result does not fit in 64 bits"),
    ("n = -9223372036854775807\n    print(n - 2)", "panic at line 4: integer result does not fit in 64 bits"),
    ("n = 3037000500\n    print(n * n)", "panic at line 4: integer result does not fit in 64 bits"),
    ("n = 9223372036854775807\n    n += 1", "panic at line 4: integer result does not fit in 64 bits"),
    ("n = -9223372036854775807 - 1\n    print(-n)", "panic at line 4: integer result does not fit in 64 bits"),
    ("n = -9223372036854775807 - 1\n    print(abs(n))", "panic at line 4: integer result does not fit in 64 bits"),
    ("n = -9223372036854775807 - 1\n    print(n // -1)", "panic at line 4: integer result does not fit in 64 bits"),
    ("print(1 << 63)", "panic at line 3: integer result does not fit in 64 bits"),
    ("print(3 << 62)", "panic at line 3: integer result does not fit in 64 bits"),
    ("print(sum([9223372036854775807, 1]))", "panic at line 3: integer result does not fit in 64 bits"),
    ('print(len("abc" * 6148914691236517206))', "panic at line 3: repeated string is too long"),
    ("print(len([1, 2, 3] * 6148914691236517206))", "panic at line 3: out of memory"),
    ('s = "x"\n    print(len(s.ljust(4611686018427387906, "😀")))', "panic at line 4: out of memory"),
    ('s = "x"\n    print(len(f"{s:😀>4611686018427387906}"))', "panic at line 4: out of memory"),
    ("print(round(1.7976931348623157e308, -308))", "panic at line 3: rounded value too large to represent"),
    ('xs = ["a"]\n    xs[3] = "b"', f"panic at line 4: {STORE_OUT_OF_RANGE}"),
    ("xs = [1]\n    xs[3] += 1", "panic at line 4: list index out of range"),
    ("a = [1, 2, 3]\n    j = 1\n    a[j], a[a[j]] = a[a[j]], a[j]", f"panic at line 5: {STORE_OUT_OF_RANGE}"),
    ('raise ValueError("negative")', "panic at line 3: negative"),
    ('n = 4\n    raise TypeError(f"bad {n}")', "panic at line 4: bad 4"),
    ("raise RuntimeError", "panic at line 3: RuntimeError"),
    ("raise NotImplementedError()", "panic at line 3: NotImplementedError"),
    ('raise KeyError("k")', "panic at line 3: 'k'"),
    ("raise KeyError(3)", "panic at line 3: 3"),
    ('raise Exception("plain")', "panic at line 3: plain"),
    ('raise IndexError("i")', "panic at line 3: i"),
    ('raise OverflowError("o")', "panic at line 3: o"),
    ('raise AssertionError("a")', "panic at line 3: a"),
    ("raise ZeroDivisionError", "panic at line 3: ZeroDivisionError"),
    ("try:\n        print([1][2])\n    except KeyError:\n        print(0)", "panic at line 4: list index out of range"),
    ('try:\n        print([1][2])\n    except IndexError:\n        raise LookupError("no")', "panic at line 6: no"),
    (
        'try:\n        print({"a": 1}["b"])\n    except KeyError:\n        print([1][3])',
        "panic at line 6: list index out of range",
    ),
    (
        "try:\n        print(2)\n    except ValueError:\n        print(0)\n    else:\n        print([1][2])",
        "panic at line 8: list index out of range",
    ),
]


def panic_cases() -> str:
    return "".join(f"def case_{i}() -> None:\n    {body}\n\n\n" for i, (body, _) in enumerate(PANICS))


def shifted(message: str, by: int) -> str:
    where, _, line = message.partition(": ")[0].rpartition(" ")
    return f"{where} {int(line) + by}: {message.partition(': ')[2]}\n"


def test_each_panic_names_its_line_and_stops_with_code_101(tmp_path: Path) -> None:
    picks = "".join(f"    if pick == {i}:\n        case_{i}()\n" for i in range(len(PANICS)))
    code = f"import sys\n\n\n{panic_cases()}def main() -> None:\n    pick = int(sys.argv[1])\n{picks}{GUARD}"
    starts = [case_line(code, i) for i in range(len(PANICS))]
    done = run_cases(code, tmp_path, [[str(i)] for i in range(len(PANICS))])
    want = [(101, shifted(message, start - 2)) for (_, message), start in zip(PANICS, starts, strict=True)]
    assert [(got.returncode, blamed(got.stderr)) for got in done] == want


RAISED = """import contextlib, io, mod

for i in range(COUNT):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            getattr(mod, f"case_{i}")()
        print()
    except Exception as e:
        print(type(e).__name__)
""".replace("COUNT", str(len(PANICS)))
DEVIATIONS = {TOO_BIG: "OverflowError", SURROGATE: "ValueError", NAN_ORDER: "ValueError"}


def test_a_panic_in_a_module_raises_what_cpython_raises(tmp_path: Path) -> None:
    got, printed = both(tmp_path, panic_cases(), RAISED)
    wanted = [
        name or DEVIATIONS[message.split(": ", 1)[1]]
        for name, (_, message) in zip(printed.splitlines(), PANICS, strict=True)
    ]
    assert got.splitlines() == wanted


def test_a_key_error_holds_a_key_longer_than_the_output_buffer(tmp_path: Path) -> None:
    got = run_native(f'\ndef main() -> None:\n    d = {{"a": 1}}\n    print(d["x" * 70000])\n{GUARD}', tmp_path)
    assert (got.returncode, got.stdout, blamed(got.stderr)) == (101, "", f"panic at line 4: '{'x' * 70000}'\n")


def test_unbounded_recursion_raises_with_the_calls_that_led_there(tmp_path: Path) -> None:
    code = "def down(n: int) -> int:\n    return down(n + 1) + 1\n\n\n"
    code += "def main() -> None:\n    print(1)\n    print(down(0))\n" + GUARD
    got = run_native(code, tmp_path, sanitize=False)
    assert (got.returncode, got.stdout) == (101, "1\n")
    lines = got.stderr.splitlines()
    assert lines[2:4] == ['  File "<string>", line 7, in main', '  File "<string>", line 2, in down']
    assert lines[-1] == "RecursionError: maximum recursion depth exceeded"


NESTED = """
def inner(d: dict[str, list[int]], key: str) -> int:
    words = ["a", "b"]
    return {failing} + len(words)


def middle(n: int) -> int:
    d = {{"x": [1, 2]}}
    label = f"{{n:>5}}"
    return inner(d, label)


def main() -> None:
    names = ["p", "q"]
    print(len(names))
    print(middle(3))
"""


@pytest.mark.parametrize(
    ("failing", "message"),
    [
        ("d[key][0]", "'    3'"),
        ('int(key + "x")', "invalid literal for int() with base 10: '    3x'"),
        ('len(f"{len(key) + 1114107:>4c}")', "%c arg not in range(0x110000)"),
        ('d["x"].index(9)', not_in_list("9")),
        ("len(key) * 4611686018427387904", "integer result does not fit in 64 bits"),
        ("len(words) // (len(key) - 5)", FLOOR_BY_ZERO),
        ("abs(len(key) - 9223372036854775807 - 6)", "integer result does not fit in 64 bits"),
        ("len(words[len(key)])", "list index out of range"),
        ("len(key[9])", "string index out of range"),
        ("len(words.pop(7))", "pop index out of range"),
    ],
)
def test_a_panic_frees_what_every_caller_owns(failing: str, message: str, tmp_path: Path) -> None:
    got = run_native(NESTED.format(failing=failing) + GUARD, tmp_path)
    assert (got.returncode, got.stdout, blamed(got.stderr)) == (101, "2\n", f"panic at line 4: {message}\n")


RAISING = """
def inner(words: list[str], n: int) -> int:
    label = f"{n}"
    if n > 2:
        raise ValueError("too big: " + label)
    return len(words)


def main() -> None:
    names = ["p", "q"]
    print(len(names))
    print(inner(names, 3))
"""


BORROWED_MESSAGE = """
def check(s: str, k: str) -> None:
    if s == "":
        raise KeyError(k)
    raise ValueError(s)


def main() -> None:
    word = "abc"
    check(word if len(word) > {n} else "", "kk")
"""


NAN_SORT = """
def main() -> None:
    big = 1e308 * 10.0
    xs = [1.0, big - big, 0.5]
    print(len(xs))
    xs.sort()
    print(xs)
"""


def test_sorting_a_nan_panics_as_its_order_is_undefined(tmp_path: Path) -> None:
    got = run_native(NAN_SORT + GUARD, tmp_path)
    assert (got.returncode, got.stdout, blamed(got.stderr)) == (101, "3\n", f"panic at line 6: {NAN_ORDER}\n")


@pytest.mark.parametrize(("n", "message"), [(1, "panic at line 5: abc"), (5, "panic at line 4: 'kk'")])
def test_a_raise_reads_its_message_without_taking_it(n: int, message: str, tmp_path: Path) -> None:
    got = run_native(BORROWED_MESSAGE.format(n=n) + GUARD, tmp_path)
    assert (got.returncode, blamed(got.stderr)) == (101, message + "\n")


def test_a_raise_frees_what_every_caller_owns(tmp_path: Path) -> None:
    got = run_native(RAISING + GUARD, tmp_path)
    assert (got.returncode, got.stdout, blamed(got.stderr)) == (101, "2\n", "panic at line 5: too big: 3\n")


def test_an_assert_reads_its_message_without_taking_it(tmp_path: Path) -> None:
    code = '\ndef check(s: str) -> None:\n    assert s == "", s\n\n\ndef main() -> None:\n    check("abc")\n'
    got = run_native(code + GUARD, tmp_path)
    assert (got.returncode, blamed(got.stderr)) == (101, "panic at line 3: abc\n")


def test_a_user_exception_panics_with_its_message(tmp_path: Path) -> None:
    code = '\nclass ParseError(ValueError):\n    pass\n\n\ndef main() -> None:\n    raise ParseError("bad input")\n'
    got = run_native(code + GUARD, tmp_path)
    assert (got.returncode, got.stdout, blamed(got.stderr)) == (101, "", "panic at line 7: bad input\n")


PRINTING = f"\ndef main() -> None:\n    for i in range(200000):\n        print(i)\n{GUARD}"


def built(tmp_path: Path, source: str = PRINTING) -> Path:
    return build_program(source, tmp_path, sanitize=False)


NEAR_MISSES = f"""
def main() -> None:
    s = "a" * 1000000
    sub = "a" * 500000 + "b"
    print(s.find(sub), s.count(sub), sub in s, len(s.replace(sub, "")), len(s.split(sub)), (s + sub).find(sub))
{GUARD}"""


GROWING = f"""
def main() -> None:
    xs: list[int] = []
    for i in range(1000000000000):
        xs.append(i)
    print(len(xs))
{GUARD}"""


@pytest.mark.skipif(sys.platform != "linux", reason="only Linux enforces RLIMIT_AS")
def test_running_out_of_memory_panics_without_a_line(tmp_path: Path) -> None:
    limit = functools.partial(resource.setrlimit, resource.RLIMIT_AS, (1 << 28, 1 << 28))
    exe = built(tmp_path, GROWING)
    got = subprocess.run([exe], capture_output=True, text=True, preexec_fn=limit, timeout=TIMEOUT, check=False)
    assert (got.returncode, got.stderr) == (101, "panic: out of memory\n")


HASHED = f"""
def main() -> None:
    words = "the quick brown fox jumps over a lazy dog while extraordinarily longwinded sentences accumulate".split()
    seen = set(words)
    seen.add("")
    print(seen)
    print({{(w, len(w)) for w in words}})
    print({{w.encode() for w in words}})
{GUARD}"""


@pytest.mark.parametrize("seed", ["0", "1234"])
def test_a_hash_seed_gives_sets_of_text_the_order_of_cpython(
    seed: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYTHONHASHSEED", seed)
    assert runs_as_cpython(HASHED, tmp_path) == 0


def outputs(exe: Path, runs: int, limit: Callable[[], None] | None = None) -> set[str]:
    done = [
        subprocess.run([exe], capture_output=True, text=True, preexec_fn=limit, timeout=TIMEOUT, check=True)
        for _ in range(runs)
    ]
    return {p.stdout for p in done}


def test_text_is_hashed_with_another_key_in_each_process(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONHASHSEED", raising=False)
    assert len(outputs(built(tmp_path, HASHED), 4)) > 1


NO_DESCRIPTOR_LEFT = f"""
import tempfile
from pathlib import Path


def made() -> str:
    try:
        with open("/dev/null") as held:
            return held.read() + made()
    except OSError:
        return tempfile.mkdtemp()


def main() -> None:
    folder = made()
    Path(folder).rmdir()
    print(folder)
{GUARD}"""


def test_a_temporary_name_is_random_when_no_descriptor_is_left(tmp_path: Path) -> None:
    limit = functools.partial(resource.setrlimit, resource.RLIMIT_NOFILE, (32, 32))
    assert len(outputs(built(tmp_path, NO_DESCRIPTOR_LEFT), 2, limit)) == 2


def test_a_substring_search_takes_linear_time(tmp_path: Path) -> None:
    got = subprocess.run([built(tmp_path, NEAR_MISSES)], capture_output=True, text=True, timeout=5, check=False)
    assert got.stdout == "-1 0 False 1000000 1 1000000\n"


def test_a_write_to_a_closed_pipe_panics(tmp_path: Path) -> None:
    read, write = os.pipe()
    os.close(read)
    got = subprocess.run([built(tmp_path)], stdout=write, stderr=subprocess.PIPE, check=False)
    os.close(write)
    assert (got.returncode, got.stderr) == (101, b"panic: failed writing to stdout: Broken pipe\n")


UNREAD_INPUT = f"""
import sys


def main() -> None:
    try:
        print(len(sys.stdin.read()))
    except OSError as e:
        print(e)
    try:
        input()
    except OSError as e:
        print(e)
{GUARD}"""


def test_an_input_that_cannot_be_read_raises(tmp_path: Path) -> None:
    given = tmp_path / "given.txt"
    with given.open("w") as only_written:
        got = subprocess.run([built(tmp_path, UNREAD_INPUT)], stdin=only_written, capture_output=True, check=False)
    assert got.stdout == b"[Errno 9] Bad file descriptor\n" * 2


def test_a_full_non_blocking_pipe_waits_for_the_reader(tmp_path: Path) -> None:
    read, write = os.pipe()
    os.set_blocking(write, False)
    proc = subprocess.Popen([built(tmp_path)], stdout=write)
    os.close(write)
    time.sleep(0.2)
    with os.fdopen(read, "rb") as out:
        got = out.read()
    assert (proc.wait(TIMEOUT), got) == (0, "".join(f"{i}\n" for i in range(200000)).encode())


GATHERED_TWICE = """
import asyncio


async def words(n: int) -> list[str]:
    return ["w"] * n


async def main() -> None:
    tasks = [asyncio.create_task(words(n)) for n in [2, 3]]
    if {alone}:
        t = tasks[1]
        print(await t)
    else:
        print(await asyncio.gather(*tasks))
    print(await asyncio.gather(*tasks))


if __name__ == "__main__":
    asyncio.run(main())
"""


@pytest.mark.parametrize(
    ("alone", "printed"), [(False, "[['w', 'w'], ['w', 'w', 'w']]\n"), (True, "['w', 'w', 'w']\n")]
)
def test_gathering_a_result_twice_panics_and_frees_each_once(alone: bool, printed: str, tmp_path: Path) -> None:
    got = run_native(GATHERED_TWICE.replace("{alone}", str(alone)), tmp_path)
    assert (got.returncode, got.stdout) == (101, printed)
    assert "the result of this task was already taken by another await" in got.stderr


def test_an_exit_in_a_task_gives_its_code(tmp_path: Path) -> None:
    source = Path(__file__).parents[1] / "run" / "functions" / "async_exit_in_task.py"
    got = run_native(source.read_text().replace("sys.exit(0)", "sys.exit(3)"), tmp_path)
    assert (got.returncode, got.stdout) == (3, "stopping\nmain cleans up\n")


EXIT_CLASSES = """
class Plain(SystemExit):
    pass


class Quit(SystemExit):
    def __init__(self, given: {given}) -> None:
        super().__init__(given)
        self.given: {given} = given


class Coded(SystemExit):
    def __init__(self, code: int) -> None:
        super().__init__("kept")
        self.code: int = code


class Shown(SystemExit):
    def __init__(self, n: int) -> None:
        super().__init__(f"told {n}")
        self.n: int = n

    def __str__(self) -> str:
        return "shown"


def main() -> None:
    raise {raised}


"""


@pytest.mark.parametrize(
    ("given", "raised"),
    [
        ("int", "Quit(4)"),
        ("int", "Quit(-1)"),
        ("bool", "Quit(True)"),
        ("bool", "Quit(False)"),
        ("float", "Quit(4.5)"),
        ("str", "Quit('bye')"),
        ("int", "Coded(5)"),
        ("int", "Shown(3)"),
        ("int", "Plain"),
    ],
)
def test_a_subclass_of_system_exit_gives_its_code(given: str, raised: str, tmp_path: Path) -> None:
    source = EXIT_CLASSES.replace("{given}", given).replace("{raised}", raised) + GUARD
    got, wanted = run_native(source, tmp_path), run_cpython(source)
    assert (got.returncode, got.stdout, got.stderr) == (wanted.returncode, wanted.stdout, wanted.stderr)


def test_a_subclass_of_system_exit_ends_the_loop_of_its_task(tmp_path: Path) -> None:
    source = Path(__file__).parents[1] / "run" / "functions" / "async_exit_in_task.py"
    text = source.read_text().replace("sys.exit(0)", "raise Quit('late')")
    text = text.replace("async def watchdog", "class Quit(SystemExit):\n    pass\n\n\nasync def watchdog")
    got = run_native(text, tmp_path)
    assert (got.returncode, got.stdout) == (1, "stopping\nmain cleans up\n")


def test_the_text_of_an_exit_reaches_stderr_whole(tmp_path: Path) -> None:
    source = 'import sys\n\n\ndef main() -> None:\n    sys.exit("a\\0b\\u00e9")\n\n\n'
    source += 'if __name__ == "__main__":\n    main()\n'
    got, wanted = run_native(source, tmp_path), run_cpython(source)
    assert (got.returncode, got.stderr) == (wanted.returncode, wanted.stderr) == (1, "a\0b\u00e9\n")


COPIES_BYTES = """
import sys


def main() -> None:
    print("start")
    sys.stdout.flush()
    head = sys.stdin.buffer.read(3)
    line = sys.stdin.buffer.readline()
    rest = sys.stdin.buffer.read()
    print(len(head), len(line), len(rest))
    sys.stdout.flush()
    print(sys.stdout.buffer.write(head), end="")
    sys.stdout.flush()
    sys.stdout.buffer.write(line)
    sys.stdout.buffer.write(rest)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(bytes([255, 10]))
"""


def test_the_buffers_of_the_standard_streams_carry_bytes(tmp_path: Path) -> None:
    code = COPIES_BYTES + GUARD
    exe = build_program(code, tmp_path)
    given = b"\xff\x00\r\xfe\r\nlast\xc3"
    got, want = (
        subprocess.run(command, input=given, check=False, capture_output=True, timeout=TIMEOUT)
        for command in ([str(exe)], [sys.executable, "-c", code])
    )
    assert (got.returncode, got.stdout, got.stderr) == (0, want.stdout, b"\xff\n")
    assert want.returncode == 0


READS_INPUT = """
import asyncio
import sys


class Source:
    def __init__(self) -> None:
        self.stream: asyncio.StreamReader = asyncio.StreamReader()

    async def open(self) -> bool:
        loop = asyncio.get_running_loop()
        protocol = asyncio.StreamReaderProtocol(self.stream)
        try:
            await loop.connect_read_pipe(lambda: protocol, sys.stdin)
        except ValueError as err:
            print("refused:", err)
            return False
        except AttributeError as err:
            print("closed:", err)
            return False
        return True


async def tick(label: str) -> None:
    await asyncio.sleep(0)
    print(label)


async def main() -> None:
    source = Source()
    opened = await source.open()
    task = asyncio.create_task(tick("another task"))
    await task
    if not opened:
        return
    print(await source.stream.readexactly(3), source.stream.at_eof())
    count, size, last = 0, 0, b""
    while True:
        line = await source.stream.readline()
        if not line:
            break
        count += 1
        size += len(line)
        last = line
    print(count, size, last)
    print(source.stream.at_eof(), await source.stream.read())


if __name__ == "__main__":
    asyncio.run(main())
"""


def test_a_stream_reads_standard_input(tmp_path: Path) -> None:
    exe, given = build_program(READS_INPUT, tmp_path), tmp_path / "given.txt"
    given.write_bytes(b"one\n" + b"a line of text\n" * 20000 + b"the end")
    commands = ([str(exe)], [sys.executable, "-c", READS_INPUT])
    for script in ('cat "$0" | "$@"', '"$@" < "$0"', '"$@" <&-'):
        got, want = (
            subprocess.run(
                ["/bin/sh", "-c", script, str(given), *command], check=False, capture_output=True, timeout=TIMEOUT
            )
            for command in commands
        )
        assert (got.returncode, got.stdout, got.stderr) == (0, want.stdout, b"")
        assert want.returncode == 0


INTERRUPTED = """
import asyncio
import sys


async def main() -> None:
    try:
        print("ready")
        sys.stdout.flush()
        await asyncio.sleep(10)
    except asyncio.CancelledError:
        print("cancelled")
        raise
    finally:
        await asyncio.sleep({cleanup})
        print("closed")
        sys.stdout.flush()


if __name__ == "__main__":
    asyncio.run(main())
"""


def interrupted(command: list[str], signals: int) -> tuple[int, str]:
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    assert proc.stdout is not None
    ready = proc.stdout.readline()
    for _ in range(signals):
        proc.send_signal(signal.SIGINT)
        time.sleep(0.3)
    rest = proc.communicate(timeout=TIMEOUT)[0]
    return proc.returncode, ready + rest


def test_an_interrupt_cancels_main_and_awaits_its_cleanup(tmp_path: Path) -> None:
    code = INTERRUPTED.replace("{cleanup}", "0")
    got = interrupted([str(build_program(code, tmp_path))], 1)
    assert got == (-signal.SIGINT, "ready\ncancelled\nclosed\n")
    assert got[1] == interrupted([sys.executable, "-c", code], 1)[1]


def test_a_second_interrupt_ends_a_cleanup_that_waits(tmp_path: Path) -> None:
    exe = build_program(INTERRUPTED.replace("{cleanup}", "10"), tmp_path)
    assert interrupted([str(exe)], 2) == (-signal.SIGINT, "ready\ncancelled\n")


ENDED_AT_ONCE = """
import os
import sys
from typing import NoReturn


def leave(status: int) -> NoReturn:
    try:
        os._exit(status)
    finally:
        print("cleanup")


def main() -> None:
    print("before")
    sys.stdout.flush()
    leave({status})
"""


@pytest.mark.parametrize(("status", "code"), [("7", 7), ("256 + 9", 9)])
def test_os_exit_ends_the_process_without_cleanup(status: str, code: int, tmp_path: Path) -> None:
    source = ENDED_AT_ONCE.replace("{status}", status) + GUARD
    for got in (run_native(source, tmp_path), run_cpython(source)):
        assert (got.returncode, got.stdout, got.stderr) == (code, "before\n", "")


def test_a_system_exit_raised_with_a_number_gives_its_code(tmp_path: Path) -> None:
    source = "def main() -> None:\n    raise SystemExit(2)\n" + GUARD
    for got in (run_native(source, tmp_path), run_cpython(source)):
        assert (got.returncode, got.stdout, got.stderr) == (2, "", "")
