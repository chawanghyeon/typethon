from pathlib import Path

from support.native import both

MANAGERS = """from collections.abc import Iterator
from contextlib import contextmanager

from typethon import inout


class Log:
    def __init__(self) -> None:
        self.lines: list[str] = []


@contextmanager
def tagged(log: inout[Log], name: str) -> Iterator[str]:
    log.lines.append("in " + name)
    try:
        yield name.upper()
    finally:
        log.lines.append("out " + name)


@contextmanager
def counted(n: int) -> Iterator[int]:
    print("begin", n)
    yield n + 1
    print("end", n)


@contextmanager
def quiet(names: list[str]) -> Iterator[None]:
    'Hides a `KeyError`.'
    try:
        yield
    except KeyError as e:
        print("hidden", e, names)


def main() -> None:
    log = Log()
    with tagged(log, "a") as name, counted(1) as n:
        print(name, n)
    print(log.lines)


if __name__ == "__main__":
    main()
"""
MANAGERS_CALLER = """import mod

with mod.counted(4) as n:
    print("inside", n)
log = mod.Log()
with mod.tagged(log, "b") as name:
    print(name)
print(log.lines)
try:
    with mod.tagged(log, name="c") as name:
        raise KeyError(name)
except KeyError as e:
    print("caught", e, log.lines)
with mod.quiet(["a"]) as nothing:
    print(nothing)
    raise KeyError("x")
try:
    with mod.quiet([]):
        raise ValueError("y")
except ValueError as e:
    print("caught", e)


@mod.quiet(["d"])
def wrapped():
    raise KeyError("z")


print(wrapped(), wrapped(), mod.quiet.__name__, mod.quiet.__doc__)
mod.main()
"""


def test_a_context_manager_function_works_in_a_with_of_python(tmp_path: Path) -> None:
    got, want = both(tmp_path, MANAGERS, MANAGERS_CALLER)
    assert got == want
    stub = (tmp_path / "compiled" / "mod.pyi").read_text()
    assert "@contextmanager\ndef quiet(names: list[str]) -> Iterator[None]" in stub


GIVES_ITS_ARGUMENT = """from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path


@contextmanager
def folder(root: Path) -> Iterator[Path]:
    root.mkdir()
    try:
        yield root
    finally:
        root.rmdir()


@contextmanager
def dated(day: date, price: Decimal) -> Iterator[tuple[date, Decimal]]:
    both = (day, price)
    yield both
    print("out", both)


def main() -> None:
    with folder(Path("made")) as made:
        print(made.is_dir())


if __name__ == "__main__":
    main()
"""
GIVES_ITS_ARGUMENT_CALLER = """from datetime import date
from decimal import Decimal
from pathlib import Path
import mod

with mod.folder(Path("made")) as made:
    print(made, made.is_dir())
print(Path("made").exists())
with mod.dated(date(2024, 2, 29), Decimal("1.50")) as given:
    print(given)
"""


def test_python_enters_a_manager_that_reads_the_unchanging_value_it_gave(tmp_path: Path) -> None:
    got, want = both(tmp_path, GIVES_ITS_ARGUMENT, GIVES_ITS_ARGUMENT_CALLER)
    assert got == want
