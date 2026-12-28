from pathlib import Path

from support.native import both
from support.sanitized_module import sanitized_lines

MODULE = """from collections.abc import Callable, Iterator


class Refused(Exception):
    pass


def as_value(f: Callable[[], None]) -> str:
    try:
        f()
    except ValueError as e:
        return f"value {e}"
    return "none"


def as_key(f: Callable[[], None]) -> str:
    try:
        f()
    except (KeyError, OSError) as e:
        return f"key {e!r}"
    return "none"


def as_refused(f: Callable[[], None]) -> str:
    try:
        f()
    except Refused as e:
        return f"refused {e}"
    return "none"


def as_any(f: Callable[[], None]) -> str:
    try:
        f()
    except BaseException as e:
        return f"{e!r} {isinstance(e, ValueError)} {isinstance(e, KeyError)} {isinstance(e, Refused)}"
    return "none"


def in_group(f: Callable[[], None]) -> int:
    n = 0
    try:
        f()
    except* ValueError as g:
        n = len(g.exceptions)
    return n


def told(f: Callable[[], None]) -> str:
    try:
        f()
    except OSError as e:
        return f"{e.errno} {e.strerror}"
    return "none"


def through(f: Callable[[], None]) -> None:
    f()


def size(xs: list[int]) -> int:
    return len(xs)


def steps(f: Callable[[], None]) -> Iterator[int]:
    f()
    yield 1
"""
CALLER = """
import mod


class Both(KeyError, ValueError):
    pass


class Turned(ValueError, KeyError):
    pass


class Mixed(mod.Refused, ValueError):
    pass


class Late(ValueError, mod.Refused):
    def __init__(self, a, b):
        super().__init__(a, b)


class Lazy(ValueError):
    def __getattr__(self, name):
        mod.size([1, 2])
        raise AttributeError(name)


class Noted(ValueError):
    @property
    def __notes__(self):
        return ["note"] * mod.size([1])


class Place:
    def __fspath__(self):
        return "place" * mod.size([1])


def throws(e):
    def thrown():
        raise e

    return thrown


def tried(call, *given):
    try:
        return call(*given)
    except BaseException as got:
        return f"escaped {got!r}"


calls = (mod.as_value, mod.as_key, mod.as_refused, mod.as_any)
for e in (Both("b"), Turned("t"), Mixed("m"), Late("l", 2), Lazy("z"), Noted("n"), GeneratorExit("g"), SystemExit(3)):
    print([tried(call, throws(e)) for call in calls], tried(mod.through, throws(e)))
for e in (ValueError(2.5), KeyError(None), KeyError((1, "a")), ValueError(["a"], 2), Exception(2**70)):
    print(tried(mod.as_any, throws(e)))
for e in (FileNotFoundError(2, "none here", Place()), OSError(13, "no"), PermissionError(13, "shut", "a", None, "b")):
    print(tried(mod.told, throws(e)), tried(mod.as_key, throws(e)))
print(tried(mod.in_group, throws(ExceptionGroup("g", [Both("b"), ValueError("v")]))))


def inside():
    print(tried(found.send, 5), tried(next, found))


found = mod.steps(inside)
print(next(found))
"""


def test_a_python_exception_is_caught_by_each_class_it_has_and_shown_as_python_shows_it(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, CALLER)
    assert got == want
    assert sanitized_lines(MODULE, CALLER, tmp_path / "sanitized") == want.splitlines()


GROUPS = """import mod


class Odd(ExceptionGroup):
    made = None

    def derive(self, parts):
        return self.made(parts)


class Shown(ExceptionGroup):
    exceptions = ("a", 3)
    message = 5


def throws(e):
    def thrown():
        raise e from LookupError("why")

    return thrown


def fails(parts):
    raise RuntimeError("no derive")


def tried(e):
    try:
        return mod.in_group(throws(e))
    except BaseExceptionGroup as g:
        return f"{type(g).__name__} {g} {g.exceptions!r}"
    except BaseException as got:
        return f"{type(got).__name__} {got}"


for made in (list, len, lambda parts: "text", lambda parts: ValueError("one"), lambda parts: None, fails):
    for noted in (False, True):
        odd = Odd("odd", [ValueError(1), OSError("two")])
        odd.made = made
        if noted:
            odd.add_note("a note")
        print(tried(odd))
odd = Odd("odd", [ValueError(1), OSError("two")])
odd.made = lambda parts: ExceptionGroup("made", parts)
print(tried(odd), tried(Shown("s", [ValueError(1)])))
"""


def test_a_group_of_python_is_split_only_into_groups(tmp_path: Path) -> None:
    lines = sanitized_lines(MODULE, GROUPS, tmp_path)
    got, want = both(tmp_path, MODULE, GROUPS)
    assert "\n".join(lines) == got.strip() == want.strip()


KEPT = """import re
from collections.abc import Callable
from decimal import Decimal
from uuid import UUID


class _Kept(Exception):
    def __init__(self, n: int) -> None:
        super().__init__("kept")
        self.counts: dict[str, int] = {"a": n, "b": n + 1}
        self.tags: set[str] = {f"t{n}"}
        self.price: Decimal = Decimal(n) / 4
        self.id: UUID = UUID(f"{n:032x}")
        self.found: re.Pattern = re.compile("a+")


def fail(n: int) -> None:
    raise _Kept(n)


def words(n: int) -> list[str]:
    if n < 0:
        raise ValueError(f"no words for {n}")
    return [f"word {i}" for i in range(n)]


def caught(f: Callable[[], None]) -> str:
    try:
        f()
    except _Kept as e:
        return f"{e.counts} {e.tags} {e.price} {e.id} {e.found.match('aa') is not None}"
    return "none"
"""
KEPT_CALLS = """import gc
import uuid

import mod

wrong = []


class Id(uuid.UUID):
    @property
    def bytes(self):
        try:
            wrong.append(mod.words(2) != ["word 0", "word 1"])
            mod.words(-1)
            wrong.append("no error")
        except ValueError as e:
            wrong.append(str(e) != "no words for -1")
        return uuid.UUID.bytes.fget(self)


def kept(n):
    try:
        mod.fail(n)
    except Exception as e:
        return e


def again(e):
    def thrown():
        raise e

    try:
        return mod.caught(thrown)
    except BaseException as got:
        return f"escaped {type(got).__name__} {got}"


saved = kept(3)
print(again(saved), again(saved))
saved.id = Id(int=9)
print(again(saved), any(wrong))
kind = type(saved)
kind.__eq__ = lambda one, other: True
kind.__hash__ = lambda one: 1
first, second = kept(1), kept(2)
print(again(first), again(second))
del first
gc.collect()
print(again(second))
"""


def test_a_kept_exception_is_read_whole_each_time_it_comes_back(tmp_path: Path) -> None:
    lines = sanitized_lines(KEPT, KEPT_CALLS, tmp_path)
    got, want = both(tmp_path, KEPT, KEPT_CALLS)
    assert "\n".join(lines) == got.strip() == want.strip()


SAID = """import sys

import mod


class Told(ValueError):
    def __str__(self):
        try:
            raise LookupError("inner")
        except LookupError as e:
            within = repr(e.__context__)
        return f"{sys.exc_info()[1] is self} {within}"


def told():
    raise Told("a")


print(mod.as_value(told), sys.exc_info()[1])
try:
    raise KeyError("outer")
except KeyError:
    print(mod.as_value(told), repr(sys.exc_info()[1]))
"""


def test_the_text_of_an_exception_is_read_while_it_is_handled(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, SAID)
    assert got == want
