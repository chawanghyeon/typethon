import re
import subprocess
import sys
from pathlib import Path

import pytest
from support.native import both, build_program, origin_of, run_native, write_files

PLACE = re.compile(r'^([ |]*)  File "(?:.*/)?([^"/]+)", line (\d+), in (.+)$')
ASIDE = ("runners.py", "base_events.py", "taskgroups.py", "tasks.py")

PROGRAM = """import asyncio
import json
import sys
from collections.abc import Iterator


class Bad(Exception):
    pass


class Store:
    def __init__(self) -> None:
        self.rows: dict[str, int] = {"a": 1}

    def get(self, key: str) -> int:
        return self.rows[key]


def numbers(n: int) -> Iterator[int]:
    for i in range(n):
        yield 10 // (2 - i)


def deep(n: int) -> int:
    if n == 0:
        raise ValueError("bottom")
    return deep(n - 1) + 1


async def fetch(i: int) -> int:
    await asyncio.sleep(0)
    if i == 2:
        raise Bad(f"fetch {i}")
    return i


async def awaited() -> None:
    a = asyncio.create_task(fetch(1))
    b = asyncio.create_task(fetch(2))
    print(await a, await b)


async def gathered() -> None:
    a, b = await asyncio.gather(fetch(1), fetch(2))
    print(a, b)


async def grouped() -> None:
    async with asyncio.TaskGroup() as g:
        g.create_task(fetch(1))
        g.create_task(fetch(2))


def missing() -> None:
    print(Store().get("zz"))


def stepped() -> None:
    print(sum(numbers(5)))


def short() -> None:
    print(deep(20))


def tasks() -> None:
    asyncio.run(awaited())


def gathers() -> None:
    asyncio.run(gathered())


def groups() -> None:
    asyncio.run(grouped())


def while_handling() -> None:
    try:
        deep(1)
    except ValueError:
        missing()


def because() -> None:
    try:
        deep(1)
    except ValueError as e:
        raise Bad("outer") from e


def hidden() -> None:
    try:
        deep(1)
    except ValueError:
        raise Bad("alone") from None


def noted() -> None:
    try:
        deep(1)
    except ValueError as e:
        e.add_note("a note")
        raise


def nested() -> None:
    raise ExceptionGroup("many", [ValueError("a"), ExceptionGroup("in", [KeyError("k"), Bad("b")])])


def unread() -> None:
    with open("/nonexistent") as f:
        print(f.read())


def finished() -> None:
    try:
        deep(1)
    finally:
        print("closing")


def empty() -> None:
    raise Bad


def lines() -> None:
    raise Bad("one\\ntwo")


def refused() -> None:
    print(json.loads("[1, 2]")[5])


def main() -> None:
CASES

if __name__ == "__main__":
    main()
"""
CASES = """
missing stepped short tasks gathers groups while_handling because
hidden noted nested unread finished empty lines refused
""".split()
PICKS = "".join(f'    if sys.argv[1] == "{name}":\n        {name}()\n' for name in CASES)


def comparable(trace: str) -> list[str]:
    kept: list[str] = []
    source = ""
    for line in trace.splitlines():
        place = PLACE.match(line)
        if place:
            kept += [] if place[2] in ASIDE else [f"{place[1]}{place[2]}:{place[3]} {place[4]}"]
            source = f"{place[1]}    "
        elif not source or not line.startswith(source):
            kept.append(line)
            source = ""
    return kept


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("traces")
    source = folder / "prog.py"
    source.write_text(PROGRAM.replace("CASES\n", PICKS))
    return build_program(source.read_text(), folder, origin=origin_of(source))


@pytest.mark.parametrize("name", CASES)
def test_a_traceback_names_the_calls_that_cpython_names(built: Path, name: str) -> None:
    source = built.with_name("prog.py")
    want = subprocess.run([sys.executable, source, name], capture_output=True, text=True, check=False)
    got = subprocess.run([built, name], capture_output=True, text=True, check=False)
    assert (got.returncode, got.stdout) == (101, want.stdout)
    assert comparable(got.stderr) == comparable(want.stderr)


UNREAD_TASK = """import asyncio


async def bad(n: int) -> int:
    await asyncio.sleep(0)
    return 1 // n


async def main() -> None:
    task = asyncio.create_task(bad(0))
    await asyncio.sleep(0.01)
    print("done", task.done())


if __name__ == "__main__":
    asyncio.run(main())
"""


def test_a_task_whose_exception_nothing_reads_is_reported(tmp_path: Path) -> None:
    got = run_native(UNREAD_TASK, tmp_path, origin=origin_of(tmp_path / "main.py"))
    assert (got.returncode, got.stdout) == (0, "done True\n")
    head, *trace = got.stderr.splitlines()
    assert head == "Task exception was never retrieved"
    assert comparable("\n".join(trace))[:2] == ["Traceback (most recent call last):", "main.py:6 bad"]


DEEP = """def even(n: int) -> bool:
    if n == 0:
        raise ValueError("end")
    return odd(n - 1)


def odd(n: int) -> bool:
    return even(n - 1)


def main() -> None:
    print(even(100))


if __name__ == "__main__":
    main()
"""


def test_a_long_traceback_keeps_both_ends_and_counts_the_rest(tmp_path: Path) -> None:
    lines = comparable(run_native(DEEP, tmp_path, origin=origin_of(tmp_path / "main.py")).stderr)
    assert lines[1:4] == ["main.py:16 <module>", "main.py:12 main", "main.py:4 even"]
    assert lines[17] == "  [71 more calls]"
    assert lines[-3:] == ["main.py:8 odd", "main.py:3 even", "ValueError: end"]


FILES = {
    "main.py": "from shop.till import total\n\n\ndef main() -> None:\n    print(total([1, 0]))\n\n\nmain()\n",
    "shop/__init__.py": "",
    "shop/till.py": """class Closed(Exception):
    pass


def total(prices: list[int]) -> int:
    if 0 in prices:
        raise Closed("no price")
    return sum(prices)
""",
}


def test_a_traceback_names_the_file_of_each_call_and_the_module_of_the_class(tmp_path: Path) -> None:
    files = {**FILES, "main.py": FILES["main.py"].replace("\nmain()", '\nif __name__ == "__main__":\n    main()')}
    write_files(tmp_path, files)
    got = run_native(files["main.py"], tmp_path, origin=origin_of(tmp_path / "main.py"))
    assert comparable(got.stderr) == [
        "Traceback (most recent call last):",
        "main.py:9 <module>",
        "main.py:5 main",
        "till.py:7 total",
        "shop.till.Closed: no price",
    ]


MODULE = """from collections.abc import Callable


class Missing(Exception):
    pass


def price(table: dict[str, int], name: str) -> int:
    return table[name]


def total(table: dict[str, int], names: list[str]) -> int:
    count = 0
    for name in names:
        count += price(table, name)
    return count


def buy(table: dict[str, int], names: list[str]) -> int:
    try:
        return total(table, names)
    except KeyError as e:
        raise Missing("gone") from e


def each(f: Callable[[int], int], n: int) -> int:
    return f(n)
"""
CALLER = """import mod, traceback

def fails(n):
    return 1 // n

def shown(e):
    if e is None:
        return
    shown(e.__cause__)
    print(type(e).__name__, e)
    for frame in traceback.extract_tb(e.__traceback__):
        print(frame.lineno, frame.name)

for call in (lambda: mod.buy({"a": 1}, ["a", "b"]), lambda: mod.each(fails, 0), lambda: mod.price({}, "z")):
    try:
        call()
    except Exception as e:
        shown(e)
"""


def test_python_sees_the_calls_inside_a_module(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, CALLER)
    assert got == want
