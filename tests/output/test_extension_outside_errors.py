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
