from pathlib import Path

from support.native import both, module_output, reported
from support.sanitized_module import sanitized_lines

from typethon import driver

CALLBACKS = """from collections.abc import Callable
from dataclasses import dataclass
from typing import Self

from typethon import inout, own


class Refused(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"refused {code}")
        self.code: int = code


@dataclass
class Item:
    name: str
    count: int


@dataclass
class Hook:
    label: str
    on: Callable[[str], str]


class Button:
    def __init__(self, on: own[Callable[[str, int], str]]) -> None:
        self.on: Callable[[str, int], str] = on
        self.pressed: int = 0

    def press(self: inout[Self], name: str) -> str:
        self.pressed += 1
        return self.on(name, self.pressed)

    def shown(self) -> str:
        return self.on("shown", self.pressed)


total = 0


def add(n: int) -> int:
    global total
    total += n
    return total


def adding(f: Callable[[int], int], n: int) -> int:
    global total
    total += f(n)
    return total


def reading(f: Callable[[int], int]) -> int:
    return total + f(1)


def mapped(f: Callable[[int], int], xs: list[int]) -> list[int]:
    return [f(x) for x in xs]


def labelled(f: Callable[[list[str], dict[str, int]], str | None]) -> str:
    said = f(["a", "b"], {"k": 1})
    return "nothing" if said is None else said


def counted(f: Callable[[Item], Item], item: Item) -> Item:
    return f(item)


def maybe(f: Callable[[str], str] | None = None) -> str:
    if f is None:
        return "none"
    return f("x")


def each(f: Callable[[int], None], n: int) -> int:
    for i in range(n):
        f(i)
    return n


def through(fs: list[Callable[[int], int]], n: int) -> int:
    for f in fs:
        n = f(n)
    return n


def caught(f: Callable[[int], int]) -> str:
    try:
        return str(f(1))
    except Refused as e:
        return f"refused with {e.code}"
    except KeyError as e:
        return f"key {e}"
    except ValueError as e:
        return f"value {e}"


def again(f: Callable[[int], int]) -> int:
    names = ["a", "b"]
    try:
        return f(len(names))
    except ValueError:
        names.append("c")
        raise
"""

CALLS = """import traceback

import mod


def boom(n):
    raise LookupError("k", n)


class Odd(ValueError):
    pass


class Later(mod.Refused):
    pass


def raising(e):
    def fail(n):
        raise e

    return fail


print(mod.mapped(lambda n: n * 2, [1, 2, 3]), mod.mapped(abs, [-4]))
print(mod.labelled(lambda names, counts: f"{names} {counts}"), mod.labelled(lambda names, counts: None))
print(mod.counted(lambda item: mod.Item(item.name + "!", item.count + 1), mod.Item("a", 1)))
print(mod.maybe(), mod.maybe(None), mod.maybe(str.upper))
seen = []
print(mod.each(seen.append, 3), seen, mod.through([abs, lambda n: n + 1, abs], -5))
button = mod.Button(lambda name, n: f"{name} {n}")
print(button.press("a"), button.press("b"), button.shown(), button.pressed, button.on("c", 9))
button.on = lambda name, n: name * n
print(button.press("d"))
hook = mod.Hook("h", str.title)
print(hook.on is str.title, hook.on("ab"), hook == mod.Hook("h", str.title), hook == mod.Hook("h", str.upper))
print(mod.caught(raising(mod.Refused(4))), mod.caught(raising(Later(5))), mod.caught(raising(KeyError("k"))))
print(mod.caught(raising(Odd("odd"))), mod.caught(raising(ValueError())), mod.caught(lambda n: n))
for call in (mod.again, mod.caught, lambda f: mod.mapped(f, [1]), lambda f: mod.through([f], 1)):
    for e in (Odd("a", 1), TypeError("t"), KeyboardInterrupt(), OSError(2, "no", "here"), StopIteration(3)):
        try:
            print(call(raising(e)))
        except BaseException as got:
            print(got is e, repr(got), traceback.extract_tb(got.__traceback__)[-1].name)
try:
    mod.mapped(boom, [7])
except LookupError as e:
    print(type(e).__name__, e.args, traceback.extract_tb(e.__traceback__)[-1].name)
print(mod.mapped(lambda n: sum(mod.mapped(lambda k: k + n, [1, 2])), [10, 20]))
"""


def test_a_function_of_the_module_calls_a_python_callable_as_python_does(tmp_path: Path) -> None:
    got, want = both(tmp_path, CALLBACKS, CALLS)
    assert got == want


WRONG = """import mod


def double(n):
    return str(n)


class Caller:
    def __call__(self, n):
        return None

    def __repr__(self):
        return "Caller()"


"""


def test_a_callback_that_returns_another_type_raises_a_type_error_naming_it(tmp_path: Path) -> None:
    calls = [
        "mod.mapped(double, [1])",
        "mod.mapped(Caller(), [1])",
        "mod.mapped(lambda n: 2**70, [1])",
        "mod.each(double, 1)",
        "mod.labelled(lambda names, counts: 1)",
        "mod.mapped(lambda: 1, [1])",
        "mod.mapped(3, [1])",
        "mod.maybe(3)",
        "mod.through([abs, 3], 1)",
        "mod.Button(None)",
        "mod.caught(double)",
    ]
    edit = "around it, or change the type in the Callable"
    assert module_output(CALLBACKS, WRONG + reported(calls), tmp_path).splitlines() == [
        f"TypeError result of double() must be int, not str; write int(...) {edit}",
        "TypeError result of Caller() must be int, not NoneType; change what it returns, or the type in the Callable",
        "OverflowError int too big to convert",
        "TypeError result of double() must be None, not str; change what it returns, or the type in the Callable",
        f"TypeError result of <lambda>() must be str | None, not int; write str(...) {edit}",
        "TypeError <lambda>() takes 0 positional arguments but 1 was given",
        "TypeError mapped() argument 'f' must be Callable[[int], int], not int",
        "TypeError maybe() argument 'f' must be Callable[[str], str] | None, not int",
        "TypeError through() argument 'fs' item 1 must be Callable[[int], int], not int",
        "TypeError Button.__init__() argument 'on' must be Callable[[str, int], str], not NoneType",
        f"TypeError result of double() must be int, not str; write int(...) {edit}",
    ]


REENTERED = """import mod


def tried(call):
    try:
        return call()
    except RuntimeError as e:
        return str(e)


def inner(call, found):
    def f(*args):
        found.append(tried(call))
        return 1

    return f


for outer, call in (
    (lambda f: mod.adding(f, 1), lambda: mod.add(5)),
    (lambda f: mod.adding(f, 1), lambda: mod.reading(abs)),
    (mod.reading, lambda: mod.add(5)),
    (mod.reading, lambda: mod.reading(abs)),
):
    found = []
    print(outer(inner(call, found)), found)

found = []
button = mod.Button(lambda name, n: "")
for change in (lambda: button.pressed, lambda: setattr(button, "on", print)):
    button.on = lambda name, n, change=change: str(tried(change))
    print(button.press("a"))
button = mod.Button(lambda name, n: f"{button.pressed} {tried(lambda: button.press('x'))}")
print(button.shown())
"""


def test_a_callback_that_calls_the_module_again_cannot_change_what_the_call_uses(tmp_path: Path) -> None:
    assert module_output(CALLBACKS, REENTERED, tmp_path).splitlines() == [
        "1 ['Already borrowed']",
        "2 ['Already mutably borrowed']",
        "3 ['Already borrowed']",
        "3 [3]",
        "Already mutably borrowed",
        "Already borrowed",
        "0 Already borrowed",
    ]


COUNTED = """import gc
import sys

import mod


class Gone:
    def __init__(self, name):
        self.name = name

    def __call__(self, *args):
        if self.name == "fails":
            raise ValueError(self.name)
        return args[0]

    def __del__(self):
        print("gone", self.name, mod.mapped(abs, [-1]))


def refs(call, f):
    before = sys.getrefcount(f)
    for _ in range(50):
        try:
            call(f)
        except (TypeError, ValueError):
            pass
    gc.collect()
    return sys.getrefcount(f) - before


for f in (Gone("works"), Gone("fails")):
    print(refs(lambda f: mod.mapped(f, [1, 2]), f), refs(lambda f: mod.through([f, f], 1), f))
    print(refs(mod.maybe, f), refs(mod.Button, f), refs(lambda f: mod.through([f, 3], 1), f))
    print(refs(lambda f: mod.Hook("a", f).on, f), refs(mod.caught, f), refs(mod.again, f))
del f
button = mod.Button(Gone("kept"))
print("held")
button.on = max
print("replaced")
error = ValueError("one")


def fail(n):
    raise error


before = sys.getrefcount(error)
for call in (mod.caught, mod.again, mod.caught):
    try:
        call(fail)
    except ValueError as e:
        e.__traceback__ = None
error.__traceback__ = None
print(sys.getrefcount(error) - before)
"""


def test_a_callable_the_module_was_given_is_released_once(tmp_path: Path) -> None:
    assert module_output(CALLBACKS, COUNTED, tmp_path).splitlines() == [
        "0 0",
        "0 0 0",
        "0 0 0",
        "0 0",
        "0 0 0",
        "0 0 0",
        "gone works [1]",
        "gone fails [1]",
        "held",
        "gone kept [1]",
        "replaced",
        "0",
    ]


KEPT = """from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Hook:
    label: str
    on: Callable[[str], None]


@dataclass
class Panel:
    hook: Hook
    steps: list[Callable[[int], int]]
    after: dict[str, Callable[[int], int]]


@dataclass(frozen=True)
class Fixed:
    on: Callable[[str], None] | None
    size: int
"""

SHOWN = """import mod


class Owner:
    def __init__(self):
        self.hook = mod.Hook("own", self)

    def __call__(self, text):
        pass

    def __repr__(self):
        return f"Owner({self.hook})"


seen, other = [], []
print(mod.Hook("a\\n", print), mod.Panel(mod.Hook("b", seen.clear), [abs, abs], {"k": round}) == 1)
print(mod.Panel(mod.Hook("b", print), [abs, abs], {"k": round}), mod.Panel(mod.Hook("c", max), [], {}))
print(Owner().hook)
print(mod.Fixed(None, 1), mod.Fixed(print, 2), hash(mod.Fixed(print, 2)) == hash(mod.Fixed(print, 2)))
first, again = mod.Hook("a", seen.append), mod.Hook("a", seen.append)
print(first == again, first == mod.Hook("a", other.append))
owner = Owner()
print(mod.Hook("a", owner.__call__) == mod.Hook("a", owner.__call__), mod.Hook("a", owner) == mod.Hook("a", Owner()))
print(len({mod.Fixed(owner.__call__, 1), mod.Fixed(owner.__call__, 1), mod.Fixed(owner, 1)}))
"""


def test_a_dataclass_that_holds_a_callable_shows_and_compares_it_as_python_does(tmp_path: Path) -> None:
    got, want = both(tmp_path, KEPT, SHOWN)
    assert got == want


HELD = """from collections.abc import Callable

from typethon import own


class _Stop(Exception):
    def __init__(self, reason: str, then: own[Callable[[int], int]]) -> None:
        super().__init__(reason)
        self.then: Callable[[int], int] = then


def stop(reason: str) -> int:
    raise _Stop(reason, lambda n: n + 1)


class Table:
    def __init__(self) -> None:
        self.rules: dict[str, Callable[[int], int]] = {"double": lambda n: n * 2}

    def names(self) -> list[str]:
        return list(self.rules)
"""


def test_python_reads_a_function_of_the_module_kept_in_a_field(tmp_path: Path) -> None:
    calls = ["print(mod.Table().names())", "print(mod.Table().rules['double'](21))", "mod.stop('enough')"]
    text = module_output(HELD, reported(calls), tmp_path)
    assert text.splitlines() == [
        "['double']",
        "42",
        "_Stop enough",
    ]


GIVEN = """from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from typethon import own

Size = Annotated[int, "size"]
LIMIT: int = 10


def adder(n: int) -> Callable[[int], int]:
    def add(x: int) -> int:
        '''Adds the number.'''
        return x + n

    return add


def scaled(size: Size, by: int = LIMIT) -> int:
    \"\"\"Scales.\"\"\"
    return size * by


def table() -> dict[str, Callable[[int, int], int]]:
    return {"scaled": scaled}


def counter() -> Callable[[], int]:
    seen: list[int] = []

    def step() -> int:
        seen.append(len(seen))
        return len(seen)

    return step


def registered(hook: Callable[[Callable[[int], int]], int]) -> int:
    return hook(lambda n: n + 1)


def again(f: own[Callable[[int], int]]) -> Callable[[int], int]:
    return f


class Holder:
    def __init__(self, f: own[Callable[[int], int]]) -> None:
        self.f: Callable[[int], int] = f


def held() -> Holder:
    return Holder(adder(5))
"""


def test_python_calls_the_functions_a_module_gives(tmp_path: Path) -> None:
    calls = """import gc
import inspect
import typing
import weakref

import mod

add = mod.adder(3)
print(add(4), add(x=5), add.__name__, add.__qualname__, add.__doc__, inspect.signature(add), add.__module__)
given = mod.table()["scaled"]
print(given is mod.scaled, given(3), given(3, by=2), inspect.signature(given), given.__doc__)
print(typing.get_type_hints(given, include_extras=True))
step = mod.counter()
print(step(), step(), mod.counter()())
print(mod.registered(lambda f: f(1) + f(2)))
print(mod.again(add) is add, mod.again(add)(1))
holder = mod.held()
print(holder.f(1), holder.f is holder.f)
kept = holder.f
del holder
gc.collect()
print(kept(2))
for bad in (lambda: add(), lambda: add("a"), lambda: add(1, 2)):
    try:
        bad()
    except TypeError as e:
        print(type(e).__name__)
gone = weakref.ref(step)
del step
gc.collect()
print(gone())
"""
    got, want = both(tmp_path, GIVEN, calls)
    assert got == want


def test_the_stub_of_a_module_that_takes_callables_names_their_types() -> None:
    stub = driver.extension_code(CALLBACKS, "mod")[1]
    assert stub.startswith("from collections.abc import Callable\n")
    assert "def mapped(f: Callable[[int], int], xs: list[int]) -> list[int]: ..." in stub
    assert "def maybe(f: Callable[[str], str] | None = ...) -> str: ..." in stub
    assert "    on: Callable[[str], str]" in stub


GATHERED = """from collections.abc import Callable, Iterator


def chain(n: int, *fs: Callable[[int], int]) -> int:
    for f in fs:
        n = f(n)
    return n


def named(n: int, **fs: Callable[[int], int]) -> dict[str, int]:
    return {name: f(n) for name, f in fs.items()}


def steps(n: int, *fs: Callable[[int], int]) -> Iterator[int]:
    for f in fs:
        yield f(n)


def named_steps(n: int, **fs: Callable[[int], int]) -> Iterator[int]:
    for name in fs:
        yield fs[name](n)
"""
GATHERED_CALLER = """
import mod


class Add:
    def __init__(self, n):
        self.n = n

    def __call__(self, x):
        return x + self.n


def refused(f, *args):
    try:
        return f(*args)
    except TypeError:
        return "TypeError"


print(mod.chain(1), mod.chain(1, Add(2)), mod.chain(0, *[Add(k) for k in range(50)]))
print(mod.named(1), mod.named(0, **{f"k{k}": Add(k) for k in range(20)}))
found = [mod.steps(5, Add(1), Add(2), Add(3)), mod.named_steps(5, a=Add(1), b=Add(2)), mod.steps(5, Add(1))]
junk = [Add(k) for k in range(100, 200)]
print(next(found[2]), list(found[0]), list(found[1]))
found.clear()
print(refused(mod.chain, 1, Add(1), 3), refused(mod.chain, 1, 3))
"""


def test_the_callables_of_star_arguments_are_kept_for_the_call(tmp_path: Path) -> None:
    got, want = both(tmp_path, GATHERED, GATHERED_CALLER)
    assert got == want
    assert sanitized_lines(GATHERED, GATHERED_CALLER, tmp_path / "sanitized") == want.splitlines()
