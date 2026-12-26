from pathlib import Path

from support.native import both
from support.sanitized_module import sanitized_lines

MODULE = """from collections.abc import Callable, Generator, Iterator

from typethon import own


def patient(notes: list[str]) -> Iterator[int]:
    n = 0
    while True:
        try:
            yield n
        except ValueError as err:
            print("caught", err, len(notes))
            n += 100
        except KeyError:
            print("key")
            return
        finally:
            print("finally", n)
        n += 1


def ends(limit: int) -> Generator[int, None, str]:
    try:
        for i in range(limit):
            yield i
    except TypeError:
        return f"early {limit}"
    return "late"


def stubborn() -> Iterator[int]:
    try:
        yield 1
    except BaseException as err:
        print(type(err).__name__)
        yield 2
    yield 3


def inner() -> Iterator[int]:
    try:
        yield 1
        yield 2
    except ValueError:
        yield 10
    finally:
        print("inner done")


def outer() -> Iterator[int]:
    try:
        yield from inner()
    except KeyError as err:
        print("outer", err)
        yield 20
    yield 30


def owned(name: str) -> Iterator[str]:
    yield name


class Bag:
    def __init__(self, items: own[list[int]]) -> None:
        self.items: list[int] = items

    def __iter__(self) -> Iterator[int]:
        for item in self.items:
            try:
                yield item
            except ValueError:
                yield -item


def calls(f: Callable[[int], int]) -> Iterator[int]:
    try:
        for i in range(5):
            yield f(i)
    except LookupError:
        yield -1


def named(limit: int) -> Generator[str, None, str]:
    it = inner()
    try:
        yield from (str(x) for x in it)
    finally:
        print("named done", limit)
    return "x"


def through(limit: int) -> Generator[int | None, None, int]:
    it = ends(limit)
    try:
        got = yield from it
        print("got", got)
        yield None
        yield from stubborn()
    finally:
        print("through done", limit)
    return 5


def within() -> Iterator[int]:
    try:
        raise KeyError("first")
    except KeyError:
        yield 1
    try:
        yield 2
    finally:
        yield from inner()


def tree(depth: int) -> Iterator[int]:
    try:
        yield depth
        if depth:
            yield from tree(depth - 1)
    except ValueError:
        yield 100 + depth
    finally:
        print("tree", depth)
"""

TOLD = """import collections.abc, sys, traceback, warnings
warnings.simplefilter("error")
import mod


def told(f, *a):
    try: line = ["->", repr(f(*a))]
    except BaseException as e:
        links = [repr(x) for x in (getattr(e, "value", None), e.__cause__, e.__context__, e.__suppress_context__)]
        line = ["!!", type(e).__name__, str(e), *links]
    print(*line)
"""

ONE = """g=mod.patient(["a"])
told(g.send, 3); told(g.send, None); told(g.send, 5); told(next, g)
told(g.throw, ValueError("x")); told(g.throw, ValueError); 
told(next,g); told(g.throw, KeyError("k")); told(next,g); told(g.throw, KeyError("k")); told(g.send, 3)
told(g.throw, 3); told(g.throw); told(g.throw, 1,2,3,4); told(g.throw, int)
g=mod.ends(3); told(g.throw, TypeError("a")); told(next, g)
g=mod.ends(3); told(next,g); told(g.throw, TypeError("a")); told(next, g)
g=mod.ends(3); told(next,g); told(g.throw, StopIteration(4)); told(next, g)
g=mod.ends(1); told(next,g); told(g.send, 1); told(g.send, 1); told(g.send, None)
for E in (KeyboardInterrupt, GeneratorExit, SystemExit, StopIteration, RuntimeError):
    g=mod.ends(3); told(g.throw, E)
for E in (GeneratorExit, RuntimeError, MemoryError):
    g=mod.stubborn(); told(next, g); told(g.throw, E("s")); told(next, g); told(g.throw, E("s"))
    g=mod.stubborn(); told(next, g); told(g.throw, E("s")); told(g.close)
g=mod.stubborn(); told(next, g); told(g.close)
g=mod.outer(); told(next,g); told(g.throw, KeyError("q")); told(next,g); told(next,g)
g=mod.outer(); told(next,g); told(g.throw, ValueError("q")); told(g.throw, KeyError("z")); told(next,g)
g=mod.owned("n"); told(g.throw, OSError(2,"no","f"))
g=mod.owned("n"); told(next,g); told(g.throw, OSError(2,"no","f"))
class Mine(ValueError): pass
g=mod.patient([]); told(next,g); m=Mine("m"); told(g.throw, m)
g=iter(mod.Bag([1,2,3])); told(next,g); told(g.throw, m); told(g.send, 1); told(g.throw, KeyError())
g=mod.owned("ctx"); next(g)
try: 1//0
except ZeroDivisionError as z:
    told(g.throw, ValueError("in"))
    told(mod.owned("c2").throw, ValueError("in"))
    told(mod.owned("c2").throw, z)
g=mod.calls(lambda i: g.send(None)); told(next,g); 
g=mod.calls(lambda i: g.throw(ValueError)); told(next,g); 
g=mod.calls(lambda i: i); told(next,g); told(g.throw, IndexError()); told(next,g)
print(isinstance(g, collections.abc.Generator))
try: raise ValueError("t")
except ValueError as e: tb=e.__traceback__
g=mod.owned("tb"); next(g)
if sys.version_info < (3,12):
    told(g.throw, ValueError, "text", tb); told(g.throw, ValueError, ("text",2), 3)
    told(g.throw, ValueError("x"), 3); told(g.throw, ValueError, (1,2), None)
    g=mod.owned("tb"); next(g)
    try: g.throw(ValueError, "v", tb)
    except ValueError as e: print(len(traceback.extract_tb(e.__traceback__))>=2)
else: told(g.throw, ValueError, "text")
"""

DELEGATED = """
STANDS = (
    ("named", 1, 1),
    *(("through", 3, 1), ("through", 1, 2), ("through", 1, 3)),
    *(("within", None, 1), ("within", None, 2), ("within", None, 3)),
    *(("tree", 3, 2), ("tree", 3, 4)),
)
for E in (ValueError, KeyError, TypeError, StopIteration, GeneratorExit, KeyboardInterrupt):
    for name, arg, skip in STANDS:
        print("--", E.__name__, name, skip)
        g = getattr(mod, name)(*([] if arg is None else [arg]))
        for _ in range(skip): told(next, g)
        for _ in range(3): told(g.throw, E("t")); 
        told(next, g)
for name, arg, skip in (*STANDS, ("outer", None, 1)):
    print("-- close", name, skip)
    g = getattr(mod, name)(*([] if arg is None else [arg]))
    for _ in range(skip): told(next, g)
    told(g.close)
"""


def ran(text: str) -> list[str]:
    return [line for line in text.splitlines() if line != "inner done"]


def test_a_generator_takes_send_and_throw(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, TOLD + ONE)
    assert ran(got) == ran(want)


def test_throw_and_close_reach_the_generator_that_yield_from_reads(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, TOLD + DELEGATED)
    assert ran(got) == ran(want)


def test_a_thrown_exception_leaves_no_wrong_memory(tmp_path: Path) -> None:
    assert sanitized_lines(MODULE, TOLD + ONE + DELEGATED, tmp_path)
