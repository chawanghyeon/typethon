# The language

typethon is Python whose types and ownership are checked before it runs. The first line of a function is its contract.
Inside a function the compiler works things out. Between functions it trusts only what is written.

Every Python block below is a whole program, and `tests/compiler/test_docs.py` checks each one. A block marked
`reject=CODE` is refused with that error code. `typethon explain CODE` prints the page of a code. The commands are in
[the command line](cli.md), and compiled modules for Python in [Python modules](modules.md). What the compiler promises about memory is in
[What "safe" means](safety.md).

## 1. Signatures and fields are typed

Every parameter, result and field has a written type. A local variable needs none.

```python reject=missing-annotation
def total(prices, count: int) -> int:
    return sum(prices) * count


def main() -> None:
    print(total([1, 2, 3], 2))


if __name__ == "__main__":
    main()
```

```
error[missing-annotation]: parameter `prices` needs a type annotation
   = help: write the type its calls pass: `: list[int]` (safe fix)
```

- The fix takes the type of a parameter from its calls and its default. When nothing calls it, the type comes from the
  functions and methods it is passed on to and the typed field it is stored in. Where that tells nothing,
  `--fix --unsafe-fixes` writes the type that calls from functions still without types pass, or the one its operations
  show, as `str` for `text.upper()`. A result comes from the `return`s, a field from the value stored, also by code
  outside its class. When the calls pass different types, you choose.
- An annotation says what a container holds. For a bare `list`, `dict` or `Callable` of a parameter or a result, also inside
  one as `list[dict]`, the fix writes it as for a type left out: `-> dict` becomes `-> dict[str, int]`. For a variable or
  a field it is read from what the program stores there: `seen: set = set()` becomes `seen: set[str] = set()`. In a
  program that uses `Any` or `json`, a bare `dict` is `dict[str, Any]` and a bare `list` is `list[Any]`.
- A field has its type in the class body, or at its first assignment in `__init__`: `self.items: list[str] = []`.
- A value in the body of a plain class, as `token = re.compile("a+")` or `known = {"a": 1}`, is one value that every object
  shares, as in CPython. It is built when the module loads and read through the class or an object. In an extension module
  Python does not see one that is computed, only one of numbers, texts and tuples.
- `main` and `__init__` write `-> None`. A lambda needs no types where a `Callable[...]` is expected.
- A generator that yields `T` is annotated `-> Iterator[T]`, and an async one `-> AsyncIterator[T]`.
- An empty `[]`, `list()`, `{}`, `dict()`, `set()` or `defaultdict(list)` of a function takes its type from what the function stores in it
  later, also below a key: `groups.setdefault(name, []).append(3)` makes `groups` a `dict[str, list[int]]`, or, for a dict
  that is only spread, from the other parts of the display: `{**extra, "a": 1}` makes `extra` a `dict[str, int]`. Where nothing
  is stored, and at the top level of a file, write the type: `xs: list[int] = []`.
- A FastAPI route function may leave types out. A parameter without one has the type of its default, or is a `str`.

## 2. A parameter is read-only

A function that does more than read a parameter says so in its signature. The words come from `typethon`.

| the function | writes |
|---|---|
| changes a parameter in place | `xs: inout[list[int]]` |
| changes its own object | `self: inout[Self]`, with `from typing import Self`, or with the name of the class, `self: inout[Ring[T]]` |
| keeps a parameter in a field, a list, a new object or a kept function | `item: own[Item]` |
| returns a part of what it was given, or of a module value | `-> borrow[Item]` |
| changes a module value, in place or by a new value, or lends a part of it that the caller changes | `global COUNT`, `global LOG` |

```python reject=readonly-parameter
def add_total(xs: list[int]) -> None:
    xs.append(sum(xs))


def main() -> None:
    xs = [3, 1, 2]
    add_total(xs)
    print(xs)


if __name__ == "__main__":
    main()
```

```
error[readonly-parameter]: cannot change read-only parameter `xs`
   = help: declare it `inout[...]`, so the caller sees the change (safe fix)
```

The other contracts in one program:

```python
from dataclasses import dataclass
from typing import Self

from typethon import borrow, inout, own

ADDED = 0


@dataclass
class Item:
    name: str
    count: int


class Shelf:
    def __init__(self, items: own[list[Item]]) -> None:
        self.items: list[Item] = items

    def add(self: inout[Self], item: own[Item]) -> None:
        global ADDED
        ADDED += 1
        self.items.append(item)

    def find(self, name: str) -> borrow[Item | None]:
        for item in self.items:
            if item.name == name:
                return item
        return None


def rename(item: inout[Item], name: str) -> None:
    item.name = name


def main() -> None:
    shelf = Shelf([Item("cup", 1)])
    shelf.add(Item("pen", 2))
    rename(shelf.items[0], "mug")
    found = shelf.find("pen")
    if found is not None:
        found.count = 9
    print(shelf.items, ADDED)


if __name__ == "__main__":
    main()
```

- A contract goes around the whole type: `inout[list[int]]`, `own[list[int] | None]`, `borrow[Item | None]`.
- An `inout` argument is a variable, a field, a list element or a new value. An `inout` parameter has no default,
  except `sys.stdin`, `sys.stdout` and `sys.stderr`, as in `out: inout[TextIO] = sys.stdout`.
- A default may be a function: one of the program, a builtin or one of a library, as in `clock: Callable[[], float] =
  time.monotonic`.
- A default may be any value that names only what is defined above it, as `root: Path = Path("data")` or
  `warn: Callable[[str], None] = lambda text: None`. It is made once, when the module loads. So is the default of a field
  of a `@dataclass`, unless its value can change: that one is written `field(default_factory=lambda: ...)`, whose
  value may be any expression without parameters, as `lambda: [set(NAMES) for _ in range(3)]`.
- `xs: list[int] = []`, `{}`, `set()` and one with items, as `names: list[str] = ["a", "b"]`, are defaults of a read-only
  parameter, which no call can change. A parameter of type `Sequence[T]` or `Iterable[T]` may have a tuple, as
  `keys: Iterable[str] = ()`. CPython shares one such value between calls, so a function that keeps it with `own` or lends
  it with `borrow` cannot have it.
- A list passed to an `own` parameter belongs to the function afterwards. The caller cannot use it again.
- While a lent result is in use, the caller cannot change what it passed in, except through that result. It may change
  the result where it may change the arguments.
- `-> borrow[...]` returns stored values only. Returning a new value there is `invalid-return-type`. Returning a part of
  a local variable or of an `own` parameter is `borrow-conflict`.
- A number or a text parameter may be given a new value inside the function without a contract, because the caller never
  sees it. A list parameter that needs a new value gives it another name.
- A parameter or a local may have the name of an import, as `def f(html: str)` beside `import html`.
- An override writes the same types and the same contract as the method of its base, even when its own body changes
  nothing. A difference is `subclass-as-base` at the call that would reach it. A generator method that a subclass overrides is
  called on the base too, as `for part in shape.parts()`; a coroutine, and an overridden `__iter__` in a loop over the object, are not.
- `Callable[[A], R]` lends its arguments read-only. A function that changes or keeps an argument is a value of
  `Callable[[inout[A]], R]` or `Callable[[own[A]], R]`, and one that only reads it fits there too, so a table of commands
  holds both. A function with a `borrow` result cannot be passed as a value (`lent-function`), and Python gives a module
  no function that changes or keeps an argument.

## 3. Each value has one owner

A list, dict, set or object has one owner and is changed through one name at a time. Numbers, texts, `bytes`, enum
members and tuples of them never change, so they are shared freely.

Putting a value into another value, or passing it to an `own` parameter, hands it over.

```python reject=moved-value
def main() -> None:
    xs = [1]
    rows = [xs]
    rows.append([2])
    print(xs, rows)


if __name__ == "__main__":
    main()
```

```
error[moved-value]: `xs` is used after it was moved
   = help: keep a copy: `xs.copy()` (unsafe fix)
```

- After `d[k] = item`, `self.last = item` or `rows.append(item)`, the fix goes on with the same object. It writes
  `item = d[k]`, `item = self.last` or `item = rows[-1]` on the next line, and it is safe.
- `ys = xs` alone hands nothing over. Both names show one list, and a change through one shows through the other.
- `first = rows[0]` names the item in the list. Changing `first` in place changes the list. `del first` ends the name and leaves
  the item in the list.
- `old = box.items` keeps `box.items` from changing until the last use of `old` (`borrow-conflict`). To take the old
  value out as a new one goes in, write `old, box.items = box.items, []`; the new value may also be what a call makes, as
  `made(name)`. The old value may go straight into another field, as in `self.head, old.after = old.after, None`. After a call
  that needs `box`, read the name
  again: `old = box.items`. The fix writes either one.
- A field or a list element cannot be handed over, because its owner still holds it (`move-out-of-borrow`). Copy it, or
  take it out with `pop`. A field of a variable that owns its object goes with the last use of that variable, as in
  `return old.item`, also where `old` was tested not to be None. An object whose class has `__del__` keeps its fields, because
  `__del__` may read them, so its field is copied.
- One value cannot be an `inout` argument and a second argument of the same call (`borrow-conflict`).

### Copies that Python shares

An expression that would put one inner list or object in two places is refused as `shared-reference`: `[[0]] * 3`,
`rows.copy()` and `list(rows)` of a list of lists, `xs + ys` and `[*xs]` that are stored, returned or handed over, slices of
such lists, and `a = b = []`. A list
written out with items that never change repeats, as `slots: list[Event | None] = [None] * 8`. For the others write
`[[0] for _ in range(3)]`, or `copy.deepcopy(rows)` with `import copy`, which the fix writes around each stored value. `copy.deepcopy(rows[1:3])` copies the slice
alone. A slice of a list that a call has just made, as `load()[:3]`, moves its items, because no other list holds them,
and so does `return dict(found)` or `return list(found)` of a local variable, which ends there. `rows = rows[:10]` and
`self.log = self.log[-50:]` keep a part of a list in place: the other items end there. So does a list filtered into its own
name, `rows = [r for r in rows if r.active]` or `self.rows = [r for r in self.rows if r.id != id]`: it copies nothing.
`rows.extend(found)`, `rows += found`, `rows[1:2] = found` and `table.update(found)` hand over a local `found`, which ends there; to go on
using it, write `copy.deepcopy(found)`, as `check --fix --unsafe-fixes` does.

A new list of items that belong to someone else, such as `[u for u in users if u.active]`, `sorted(users)`,
`for user in admins + users`, `users[:i] + users[i + 1:]`, `[first, *users]` or
`sorted(groups.items())`, borrows them, so `for name, group in sorted(groups.items())` copies no group:

- It stays in the function that made it. Returning it, storing it or handing it over is `move-out-of-borrow`, and the fix
  copies the items (unsafe), unless the program changes such an item later.
- One name holds lists of one kind: a list that owns its items and one that borrows them get two names, or the second
  is copied (`borrowed-mutation`).
- `users` cannot change until the last use of the new list.
- The new list takes no new items. `sort` and `reverse` work.

### Loops

```python reject=borrow-conflict
def main() -> None:
    ages = {"ann": 31}
    for name in ages:
        ages["bob"] = 25
    print(ages)


if __name__ == "__main__":
    main()
```

- The container of a loop cannot change in the loop. Loop over a copy: `for name in list(ages)`.
- A loop variable that is a list or an object is the item itself. `row.append(0)` and `p.x += 1` reach the list.
- While a loop changes the items, the list itself cannot be read. Work out `len(rows)` before the loop.
- A loop variable that is a list or an object takes no new value (`borrowed-mutation`). Write `rows[i] = [0]`.

### Closures and function values

- A nested function that is only called may read and change the variables around it, with `nonlocal` as in Python.
- While a call is lent a function that reads a variable, a number too, nothing else in that call changes the variable: not another
  function, and not a later argument (`borrow-conflict`).
- A `Callable[...]` parameter is lent, so it can be called. A function that stores, returns or captures it writes
  `own[Callable[...]]`. Python passes any callable to such a parameter of an extension module.
- A function that is returned or stored owns the variables it uses. It may change one with `nonlocal` when it is made
  once, outside a loop, and the code around it does not use that variable afterwards.
- `out.append(lambda: i)` in a loop over `i` is `shared-reference`. Make the function in a helper that takes `i` as a
  parameter.
- A function that `__init__` makes and keeps is also `shared-reference` when it reads a field that is set again later, as
  `self.show = lambda: f"{self.count}"` where a method changes `self.count`. Write a method that reads the field.

### Tasks and `async`

A coroutine is awaited where it is called, or passed to `asyncio.create_task`, `asyncio.gather` or `asyncio.wait_for`.
It is not kept in a variable, and a call that nothing awaits is `invalid-async`.

```python reject=invalid-async
import asyncio


async def total(xs: list[int]) -> int:
    await asyncio.sleep(0)
    return sum(xs)


async def main() -> None:
    nums = [1, 2, 3]
    task = asyncio.create_task(total(nums))
    print(await task)


if __name__ == "__main__":
    asyncio.run(main())
```

`total(nums)` borrows `nums`, and the caller could change `nums` while the task waits. Declare the parameter
`xs: own[list[int]]`, which hands the list over, or make the list a module value, which tasks share:

```python
import asyncio

from typethon import inout

DONE: list[int] = []


async def add(done: inout[list[int]], n: int) -> None:
    await asyncio.sleep(0)
    done.append(n)


async def main() -> None:
    global DONE
    await asyncio.gather(add(DONE, 1), add(DONE, 2))
    DONE.append(3)
    print(DONE)


if __name__ == "__main__":
    asyncio.run(main())
```

- Tasks share module values only. A task takes any other list, dict, set or object as `own`, so one task uses it. A parameter
  whose `None` default is left as it is needs no `own`, so `gather(*[client.get(u) for u in urls])` works. The rule also
  holds for the `self` of a method started as a task and for a variable that a nested `async def` reads: start
  `pool.work()` where `pool` is a module value.
- Locks, events, queues, streams and `WebSocket`s are handles. Every holder uses the same one.
- An item of a shared value or of a module value is not kept across an `await`, because another task can change it there
  (`borrow-conflict`). Copy what is needed into a local first.
- A loop over a shared set or dict does not wait at an `await`, because CPython stops it when another task adds a key. Loop
  over `list(SEEN)` instead. A loop over a shared list goes on, as it does in CPython.
- The result of a task that is a list, a dict, a set or an object is taken by one `await`. A second one raises
  `RuntimeError`.

An `async def` is a value of `Callable[[A], Awaitable[T]]`, also written `Callable[[A], Coroutine[Any, Any, T]]`:

```python
import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


async def retry(f: Callable[[], Awaitable[T]], times: int) -> T:
    for attempt in range(times):
        try:
            return await f()
        except ConnectionError:
            print("again", attempt)
    raise TimeoutError("gave up")


async def fetch(name: str) -> str:
    await asyncio.sleep(0)
    return name.upper()


async def main() -> None:
    print(await retry(lambda: fetch("ab"), 3))


if __name__ == "__main__":
    asyncio.run(main())
```

- `Awaitable[T]` stands nowhere else. Pass the function, not the coroutine it makes.
- A function that starts `f()` as a task, with `create_task` or `gather`, takes `f` as `own[Callable[...]]`, because the task
  may outlive a function that was only lent. A list or an object it gives to `f` is `own` inside the `Callable`:
  `Callable[[own[list[str]]], Awaitable[None]]`.
- An `async def` that is returned or stored may read the variables around it, but not change them.
- A lambda is one call of an `async def`, whose arguments are plain values or functions: `lambda: fetch(url)`. For
  `lambda: fetch(next_url())` write an `async def`, because CPython runs `next_url()` before the coroutine is awaited.

### Exceptions

- An exception frees what each function on its way out owns. `finally` and `with` run as in Python.
- A caught exception is a value with a class, a message, notes and a cause. It can be stored as an `Exception`, returned
  and raised again. A handler of the program's own class lends its object, so what keeps it is annotated with `Exception`:
  `last: Exception | None = None` before the loop and `last = e` in `except ParseError as e`.
- `raise Failed("...") from last` takes a `last` that may be None, which then shows no cause.
- `except ParseError as e` reads the fields of the program's own exception class. Of a variable of type `Exception`,
  `isinstance(e, ParseError)` tests the class, and the fields can be read where the test is true.
- An exception class may extend several exceptions, `class Missing(ShopError, KeyError)`, and `except` of either catches it.
  Only the first of them may have fields or methods of its own.
- `e.start`, `e.end`, `e.reason` and `e.encoding` of a `UnicodeDecodeError` or `UnicodeEncodeError` say what could not be read.
  There is no `e.object`.
- `e.add_note(text)` stands before the line that stores or returns `e`. An exception that the program makes takes notes between
  `e = ParseError(...)` and `raise e` of the same block, also in an `if` or a loop there. `getattr(e, "__notes__", [])` gives
  the notes of a named exception that may have none, and `hasattr(e, "__notes__")` tells whether it has any.
- `e.__cause__` and `e.__context__` are `Exception | None`: read them after `if e.__cause__ is not None:`.
- Two exceptions are never compared. `isinstance(e, KeyError)` and `isinstance(e, (KeyError, IndexError))` test the
  class.
- A builtin exception takes at most one argument, a text, or a key for `KeyError`.
- `ExceptionGroup("message", [first, second])` holds several exceptions. `except*` runs each clause with the part of the
  group that matches, and raises the rest again. A group has `message` and `exceptions`, and `split`, `subgroup` and
  `derive`, where `split` and `subgroup` take exception classes and not a function. A class cannot extend
  `ExceptionGroup`.
- `except KeyboardInterrupt` and `except BaseException` catch Ctrl-C: in a loop, and while `time.sleep`, `input`, a read
  of standard input, `subprocess.run`, an HTTP request or `asyncio.run` waits. A program that writes neither ends at
  Ctrl-C without running its `finally`, unless `asyncio.run` waits. An extension module leaves Ctrl-C to Python.
- Refused: a bare `except:` (`--fix` writes `except BaseException:`, which means the same), `return`, `break` or
  `continue` that leaves a `finally` or an `except*` clause, and `traceback`.

### Module values

A list, dict, set or object at the top level of a file is a module value. It is built once, in the order of the file,
before `main()` runs.

```python
LIMIT = 3
STOCK: dict[str, int] = {"pen": 2}
VISITS = 0


def visit(name: str) -> int:
    global VISITS, STOCK
    VISITS += 1
    STOCK[name] = STOCK.get(name, 0) + 1
    return STOCK[name]


def low() -> list[str]:
    return [name for name, n in STOCK.items() if n < LIMIT]


def main() -> None:
    visit("pen")
    visit("cup")
    print(STOCK, VISITS, low())


if __name__ == "__main__":
    main()
```

- Every function reads it by name. A function that changes it, by `VISITS += 1`, `STOCK[name] = 1` or `LOG.append(line)`,
  names it in `global` (`readonly-global`, and the fix writes the line). A function that only calls one that does writes
  nothing.
- A call that changes a module value is refused while the caller still uses a part of it: `for k in STOCK: visit(k)` is
  `borrow-conflict`.
- A function that returns a part of one writes `-> borrow[Item]`. While the result is in use, no module value that can
  hold an `Item` changes in another way (`borrow-conflict`). The caller may change the result where the function that
  lends it names the module value in `global`:

```python
from typethon import borrow

STOCK = {"pen": [2], "cup": [1]}


def counts(name: str) -> borrow[list[int]]:
    global STOCK
    return STOCK[name]


def main() -> None:
    counts("pen").append(5)
    print(STOCK, counts("cup"))


if __name__ == "__main__":
    main()
```

- It is never handed over. Storing it in another value is `readonly-global`, and the fix copies it.
- One that starts as `None` says what else it holds: `CURRENT: str | None = None`. Without the type it is
  `missing-annotation`, and the fix writes the type the functions assign.
- In an extension module the same holds, and a call from Python that would meet a change of it halfway raises
  `RuntimeError`.
- When the program ends, the module values end from the last to the first, but one whose `__del__` reads another ends before it.
  Where no order allows that, as for a list whose items read it in their `__del__`, the list, dict, set, `tuple[T, ...]` or
  optional is emptied before its items end, so `__del__` finds it empty there, where CPython still finds the items. An object has
  no empty form: one that a `__del__` of a part of it may read, or two that may read each other so, are `borrow-conflict`, also
  where only a call through a function value or a base class leads there. Write `T | None` for its type, or keep what `__del__`
  needs in a field. An extension module keeps its module values until the process ends.
- `__doc__` is the docstring of its file, `f.__doc__` that of a function or class of the same file, and in a program `__file__` is the path of the source file it was compiled from
  and `__name__` the name CPython gives that file. A named tuple without a docstring gives `Point(x, y)`, as in CPython; that of a dataclass
  without one is `unresolved-attribute`, as CPython makes a text of its signature.
- `getattr(x, "name")` and `setattr(x, "name", value)` with the name written out are `x.name` and `x.name = value`.
- A function holds no attributes: `f.shown = True` is `unresolved-attribute`. Keep such a value in a module value, which `f` names in `global`.
- A name built from literals, `float("inf")`, operators, tuples and earlier constants is a constant. Each name is bound once at the top
  level; `A, B = 1, 2`, `A, B, C = range(3)` and `A = B = 0` bind each name they hold.
- `version: str` alone at the top level gives the next `version = "1.2"` its type, as in the `_version.py` that `setuptools-scm` and
  `hatch-vcs` write.
- `NAME: T = value` in the body of a plain class, which no method sets on `self`, is a constant as `ClassVar[T]` is.
  It may hold None, as `sampler: str | None = None`. A subclass that writes `sampler = None` or `sampler = "a"` keeps the type of its base. In a
  `@dataclass` it is written `ClassVar[str | None]`, as one without `ClassVar` is a field there, and it may be computed too, as
  `TAX: ClassVar[Decimal] = Decimal("0.07")`.
- A method that `__init__` calls before every field is set is a `@staticmethod` that takes what it reads. `check --fix` writes that where the
  method reads no field, or only fields that are set before the call.
- `@dataclass class E(Exception)` is an exception made from its fields, as `E(code=1, text="a")`.
- A class defined in a function is read as one of the file. It is refused where it reads a local of that function, where
  it is a dataclass, whose printed name would change, and where its body makes a list, dict or object.
- `__repr__ = __str__` in a class body gives a method a second name, and a default may name a constant of the class body above it,
  also where the module has a value of the same name. A default that the class body works out, as a call, is written as the value itself.
- A default is worked out once, where the `def` stands: `def step(n: int = level)` keeps the `level` of that moment.
- `error = ParseError` gives a class or an exception a second name, which `raise error(...)` and `except error:` use.
  `NUMBERS = (int, float)` names several, for `isinstance(x, NUMBERS)` and `except`; a tuple inside a tuple is for `isinstance` only.
- A class in a class body is read as `Outer.Inner`, and in the methods of `Outer` and its subclasses as `self.Inner`.
- A generator that an extension module exports gives Python an iterator with `close()`. From its first step until it ends, the objects
  it was given and the module values it reads stay borrowed, so a call that would change one raises `RuntimeError`.
- `__all__` of a program that runs lists any name of the file, imported names and modules too. In an extension module
  it lists what Python sees: functions, classes, exceptions, and constants of numbers, texts, `bytes`, and tuples and
  frozensets of them.

### Classes and subclasses

- The fields of a class come from `@dataclass` or from its `__init__`. No other method adds a field.
- A name in a class body that starts with `__` and does not end with it belongs to that class alone, as in CPython: `self.__total`
  of `Account` is the field `_Account__total`, so a subclass that sets `self.__total` has a field of its own beside it.
- `super().__init__(...)` makes the part of the base first, as an object of the base. So a method, a property, a constant or
  `type(self).__name__` that the `__init__` of the base reads, also through a method it calls, is refused where the subclass has
  another one. A subclass without an `__init__` of its own has no such limit.
- Two objects held as `Shape` are compared only where every subclass compares as `Shape` does: one with an `__eq__` of its own is refused
  there, because CPython picks the method by the classes of both.
- `==` and `print` of an object need `@dataclass` on its class or on a base, or `__eq__` and `__repr__` or `__str__`. A plain subclass
  whose `__init__` calls `super().__init__(...)` before it sets a field shows and compares the fields of its dataclass base,
  as in CPython. An object is not a dict key or a set item.
- A `list[Shape]` holds objects of any subclass, and a call reaches the subclass's method. The subclass has every field
  of the base at the same type.
- `isinstance` narrows a variable to the subclass. With several bases, an object stands in only for the one that has an `__init__` or is a
  `@dataclass`, wherever it is listed, or for the first where none does; an object of a `@dataclass` with several bases always stands in
  for the first. Two bases that both build fields are refused, unless the class and both bases are each a `@dataclass`.
- A mixin whose methods call `self.request(...)` that only its subclasses define declares it: the mixin extends `ABC` and holds
  `request` as an `@abstractmethod`. `check --fix` writes that where every class that extends the mixin has the method with one signature.
  List the class that defines it before the mixin, because the first base with the name is the one that runs.
- `path = "users"` in a subclass gives the value of a `@property` that its base marks with `@abstractmethod`.
- `__format__(self, spec: str) -> str` is what an f-string field, `format(x, spec)` and a `str.format` field call.
- `round`, `divmod`, `math.floor`, `math.ceil` and `math.trunc` of an object call its `__round__`, `__divmod__`,
  `__floor__`, `__ceil__` and `__trunc__`.
- `bytes(x)` of an object calls its `__bytes__`.
- A `bytearray` has one owner, as a `list[int]` has. A function that changes one takes `inout[bytearray]`. A builtin or
  a library reads one where it takes `bytes`; a function of the program that takes `bytes` is given `bytes(buf)`.
- `x += v` calls `__iadd__` of the class of `x`, written `def __iadd__(self: inout[Self], v: int) -> Self:` with
  `return self` at every end. A class without it uses `__add__` and gives `x` the new object. So do the other operators.
- `__eq__(self, other: object)` tests the class of `other` once or more, in any form: `if isinstance(other, C):` with or without an
  `else`, or `return isinstance(other, C) and ...`. Without `__ne__`, `!=` is `not` of `==`.
- Refused: `__hash__` and `functools.cached_property`. The error
  says what to write instead.

### Generators and `with`

- An iterator stays in the variable or the loop that its call made. It is not stored, returned or passed
  (`pinned-iterator`).
  A value made in the call, as in `diff = difflib.unified_diff(a.splitlines(), b.splitlines())`, lives as long as the
  function. In a loop it ends with its statement, so there it gets a name on the line before.
- `keys()`, `values()`, `items()`, `zip`, `enumerate`, `map` and `filter` are written where they are read: in a loop, a
  comprehension, `yield from`, or `list`, `sorted`, `sum` and their kin. `for i, (k, v) in enumerate(d.items())` is one loop, and
  `for p in d.items()` reads `p[0]` and `p[1]` in place. `zip(*rows)` turns rows of values that never change into columns, and
  `a, b = zip(*pairs)` gives each column its type; a row may be a `str`.
  `enumerate` and `zip` of a generator expression are read by a `for` loop, and
  by a comprehension, `list` or `dict` where it has one loop without a test, as `dict(zip(names, (len(n) for n in names)))`.
- A generator annotated `Generator[T, None, R]` ends with `return value`. `x = yield from g()`, `return (yield from g())` and
  `stop.value` of `except StopIteration as stop` read it. `x = yield from it` of a variable and `stop.value` give
  `R | None`, as an iterator that has already ended gives None. `send`, `throw` and `x = yield v` are refused, and `del it`
  closes a generator.
- `next(x for x in xs if x > 2)` gives the first item, `next((...), None)` or another default where there is none, also a
  variable that may be None, and
  `next(iter(xs))` the first of a value.
- A generator that is closed before its end raises `GeneratorExit` at the `yield` where it stopped, so its `finally`, `except BaseException` and
  `except GeneratorExit` run, as in CPython. Because that code may read what the generator borrows, an iterator of a generator with a
  `finally` or a `with` borrows it until the iterator is dropped, where another one lets go after its last use.
- `found = (f(x) for x in xs)` keeps a generator expression in a variable, which one loop or `next` reads. A function that
  takes an `Iterable[T]` is given `[f(x) for x in xs]`, which `check --fix --unsafe-fixes` writes. A generator given to `xs.extend` or `counts.update` does not read `xs` or `counts` itself, and a generator function given to `xs.extend` or `xs +=` is not given `xs`.
- A loop variable is read after a loop that surely runs, over a display written out or a constant of the module that holds
  one, a text or a `range` of numbers: `for unit in ("B", "KiB"): ... break` and then `unit`.
- `next(filter(None, xs), d)` and `for x in filter(None, xs)` keep the items that are true, as `map` and `filter` with a function do.
- `it = iter(xs)` keeps an iterator in a variable, for `next(it)`, `next(it, d)` and `for x in it`. It borrows `xs`, so `xs`
  does not change while `it` is still used. Items that are objects are not handed out. `for x in iter(f, last)` calls `f()`
  until it gives `last` or raises `StopIteration`. A function or an object that a loop over `iter(f, last)`, `iter(x.take, last)`, `map(f, xs)` or
  `filter(x.fits, xs)` calls for each item is not given another value inside that loop (`invalid-assignment`).
- A class with `__next__(self: inout[Self]) -> T` and an `__iter__` that ends in `return self` is an iterator: a loop,
  `list` and `next` call `__next__` until it raises `StopIteration`. The object is changed by the loop, so a function that
  loops over one it is given takes `inout[C]`, and the loop's body does not use the object.
- A function annotated `-> Iterator[T]` yields, or its body is one `return` of `iter(x)`, a generator expression, `map`,
  `filter`, `zip`, `enumerate` or `reversed` over a name or a field, as `return iter(self.items)`. `check --fix` writes any
  other `return g()` as `yield from g()` where the steps before it show nothing, as they then wait for the first item. Where they
  print, raise or change a value, write `-> list[T]`.
- A class that extends `Mapping[K, V]`, `MutableMapping[K, V]`, `Sequence[T]`, `MutableSequence[T]`, `Set[T]`,
  `MutableSet[T]`, `Iterable[T]` or `Iterator[T]` of `collections.abc` defines the methods CPython requires, and gets the
  rest, such as `get`, `items`, `update`, `index` and `__contains__`, with its own types. One that hands out a stored value
  that can change writes `def __getitem__(self, key: K) -> borrow[V]`. `dict(obj)` and `reversed(obj)` read its `keys` and
  `__reversed__`.
- `min` and `max` without `key=` take items that have an order and never change: numbers, texts, dates and tuples of
  them. For lists or objects give `key=`, or `key=` with positions, as `min(range(len(xs)), key=lambda i: xs[i])`.
  `max(a, b, key=f)` keeps its values in a list, so an object given to it is handed over.
- A `key=` of `sorted`, `min`, `max` or `sort` gives a number, a text, a date, an object of a class with `__lt__`, or a
  list or tuple of them, as `(Fraction(1, n), name)`. Two such tuples are also compared with `<`, `>`, `<=` and `>=`, when the
  class has the method. `xs.sort` and `sorted(made())` move their items, so there the key gives no object that is a part of one.
- `x in d.values()` compares each value in place, and `x in d.keys()` looks the key up as `x in d` does.
- `reversed` takes a list, a `str`, `range(...)`, a dict, or the `keys()`, `values()` or `items()` of one, also as a part of
  `enumerate(reversed(xs))` or `zip(reversed(xs), ys)`.
- `min` and `max` take `default=None`, which makes the result a `T | None`. Beside `key=` the default is a constant or a name.
- A file is also used where it is opened, as `open(path).read()`; it is closed at the end of the statement.
- `list`, `tuple`, `set`, `sum`, `min`, `max`, `any`, `all`, `sorted`, `join` and `extend` read a generator call where it
  is written, as they read a generator expression, which a `for` loop reads too.
- `with` takes a call: of a class with `__enter__` and `__exit__`, of a function that returns one, of a
  `@contextmanager` function or of `open`. It also takes a variable or a parameter that holds an object with those two
  methods, an open file or a `sqlite3` connection, and a call of a parameter `Callable[..., C]` whose `C` has them.
  `async with` takes a variable or a field, such as a lock, as well as a call, with or without `as`.
- `__exit__` has the three parameters `exc_type: object, exc: object, tb: object`, or `*args: object` for all of them.
- The parameters of `__exit__` may be written with `type[BaseException] | None`, `BaseException | None` and
  `TracebackType | None` of `types`.
- The second one is the exception or None: `str(error)`, `isinstance(error, KeyError)` and `raise Failed("...") from error` work,
  and an object may store it. Of the first one, `is None`, `issubclass(exc_type, KeyError)` and `exc_type.__name__` can be read,
  of the third one only `is None`. An `__exit__` that returns True swallows the exception, as does a `@contextmanager` function
  with `except` around its `yield`.
- Where an `__aexit__` of the program reads its exception, `async with` takes a call or a variable, and no field.
- A `@contextmanager` function may `yield` an object that it made and use it after the block, as one that commits the
  connection it lent. The function is then written into each `with` that enters it, so it is only called there, and its
  one `yield` stands outside of a loop.
- An `@asynccontextmanager` function has its `yield` outside of a loop, an `except` and a `finally`. What follows the
  `yield` also runs when the block is left by `return`, `break` or `continue`.
- An open file, `sys.stdout`, `io.StringIO` and `io.BytesIO` are objects like any other: `TextIO` or `BinaryIO` of
  `typing` is the type of each. Reading or writing changes the file, so a function that is given one writes
  `out: inout[TextIO]`, and one that keeps it writes `own[TextIO]`.

## 4. A value of unknown shape exists only at the edge

`Any` is a JSON value from outside: a `dict`, a `list`, a `str`, an `int`, a `float`, a `bool` or
`None`. A program may also put a tuple of these in one, which stays a tuple. It enters a typed variable, a typed parameter or a model before the program computes with it.
Beside a value of another type, in `"" if x is None else data["n"]`, `x or data["n"]`, a list, a dict or the results of a
function whose result type is not written, it stays an `Any`, and the other value becomes one. Where the other type is
written, or a method or operator has fixed it, as in `["s"] + data["rows"]`, it is checked against that type instead.
An extension module copies an `Any` from Python and back, and raises `TypeError` for a set or another object.

```python reject=unsupported-operator
import json


def main() -> None:
    order = json.loads('{"price": 3, "tags": ["new"]}')
    print(order["price"] * 2)


if __name__ == "__main__":
    main()
```

```python
import json


def main() -> None:
    order = json.loads('{"price": 3, "tags": ["new"]}')
    price: int = order["price"]
    tags: list[str] = order["tags"]
    print(price * 2, tags)


if __name__ == "__main__":
    main()
```

- The check runs when the value enters. A value of another type raises `ValueError` with pydantic's text, where CPython
  goes on.
- `x["k"]`, `x[i]`, `k in x`, `x.get(k, default)`, `len(x)`, `==`, `print(x)` and a loop read an `Any` without a type,
  as do a slice `x["k"][:3]`, `a, b = x["pair"]`, `for a, b in x["pairs"]`, `x["k"] is True`, `dict(x)` and a format spec
  `f"{x['k']:>8}"`. `int(x["n"])`, `float(x["n"])` and `str(x["n"])` convert one.
- Computing with one is an error. Where the operation tells the type, as `x["name"].lower()` does, the fix writes
  `name: str = x["name"]` on the line before. Where no line can stand before, as in the test of a comprehension or an `elif`
  or after a call in the same statement that may change `x`, it writes
  `float(row["price"])`, `int(...)` or `str(...)` around the read, if the value beside it or the dicts the function
  puts in the list show the type. These also take a text or make one, so review them: they are unsafe fixes.
- `isinstance(x, Mapping)`, `MutableMapping`, `Sequence`, `MutableSequence`, `Set` and `MutableSet` test for the builtin
  types that fit them and for the classes of the program that extend them, and `Iterable` for the builtin types that
  fit them, for an `Any` and for a value that may be a dict or a list. `print(type(x))` and `f"{type(x)}"` show the class
  as CPython does; a class of a library is shown only by `type(x).__name__`.
- `isinstance(x, dict)`, `type(x) is int` and `match` tell its kind and narrow it. `list`, `tuple`, `str`, `int`, `float` and
  `bool` work the same way. Test `bool` before `int`. Give `x["k"]` a name before the test, because only a name or a
  field is narrowed.
- After `isinstance(x, (int, float))` the program may compare `x` with `<`, `<=`, `>` and `>=`. To add or multiply it, write
  `float(x)`.
- A JSON value is never `bytes`, `bytearray`, `memoryview`, `set` or `frozenset`: beside other classes, as in
  `isinstance(x, (str, bytes))`, these are left out of the test, and alone they are an error, because the answer is always
  False. A parameter that does get one, or an object of a class, names it: `x: Node | str | int`.
- `isinstance(x, datetime)`, `date`, `time`, `timedelta`, `Decimal`, `UUID`, `Path` or an enum of the program is true for a value that
  `asdict` kept, and false for every JSON value, a text of a date too. Where it is true, `x` is read as that type; a `Path` stays an
  `Any`, whose text is `str(x)`. A kept `datetime` is a `date` too, but is not read as one: test `datetime` first.
- `x["k"] = v`, `del x["k"]` and the methods `append`, `extend`, `insert`, `remove`, `reverse`, `pop`, `clear`, `update` and
  `setdefault` change it, at any depth: `x["a"]["b"].append(v)`. `sort` needs a typed list, which is stored back.
- `part = x["a"]` is a copy, which CPython shares. Changing `part["b"]`, or `x["a"]` while `part` is read later, is
  `shared-reference`. Change it where it is stored, `x["a"]["b"] = v`, and in a loop by position, `x["rows"][i]["b"] = v`.
- `tags: list[str] = x["tags"]` is a copy, which CPython shares. Changing it afterwards is `shared-reference`, and the
  help says `x["tags"][...]`, or the fix writes `copy.deepcopy(x["tags"])` where `x` is not read again. Store a changed list back: `x["tags"] = tags`.
- `dict(d)`, `{**d}`, `d.copy()`, `list(xs)`, `xs[:3]`, `sorted(xs)`, `xs + ys` and `out.append(v)` of a loop variable copy a
  `dict[str, Any]` or `list[Any]` one level deep, as CPython does. Changing what lies inside an item afterwards, as
  `d["a"]["b"] = 1`, is `shared-reference`, or a `TypeError` when it is changed through the copy.
- A `dict[str, str]` or `list[int]` goes where a `dict[str, Any]` or `list[Any]` is read or kept, as a copy. Where the
  function changes its argument, the fix declares the variable `dict[str, Any]` from the start.
- An object put into an `Any` is held as its JSON. It can be returned or written, and not read. A model that is read back,
  as by `Outer(**{"inner": Inner(size=4)})`, is checked again and counts every field as given, where CPython keeps the object; one
  with a `SecretStr`, a field of `exclude=True` or a serializer raises `TypeError`. Write `Outer(inner=Inner(size=4))`. A `Path`, `Decimal`, `UUID` or
  other value that JSON lacks does not go into one: write `str(p)`.
- A dict whose keys are `int`, `bool` or `None` goes into an `Any` and into `json.dumps`, which writes each key as text, as
  CPython does. Inside an `Any`, write `for key in d:` and `d[key]`: `d.keys()` and `d.items()` give texts, and raise `TypeError`
  for another key. It is not read back: the keys of `x: dict[str, T] = json.loads(t)` are texts.
- A `TypedDict` goes into an `Any` and into `json.dumps` with its keys in the order they were set. `row: Row = json.loads(t)`
  checks it: a missing key, a key the class lacks or a value of another type raises `ValueError`, where CPython checks nothing.
- `asdict(x)` is an `Any` that keeps each enum, date, `Decimal`, `UUID`, `Path` and tuple as CPython's dict does. They are
  printed and compared, read by a typed variable, as `kind: Kind = d["kind"]`, and written by `json.dumps(d, default=str)`;
  without `default=`, `json.dumps` raises CPython's `TypeError` for one that JSON lacks. A field that holds a `set`,
  `bytes`, an object that is no dataclass or a subclass of a base is refused. A `datetime` or `time` with a named time zone or
  `fold=1` is not read back from the dict, which raises `ValueError`, and neither is a `Path`: write `Path(str(d["path"]))`.
  A list inside a named tuple is changed after the tuple is read: `row: Row = d["row"]`; `d["row"][1].append(3)` raises `TypeError`.
- `object` is not a type here. Write the union, the class or the type variable the value has.

## 5. A rejection comes with its edit

An error holds a code, the place, notes and a `help` line with the edit.

| the help line ends with | meaning | written by |
|---|---|---|
| `(safe fix)` | there is one answer, and CPython prints what it was meant to | `typethon check --fix FILE` |
| `(unsafe fix)` | CPython may print something else, or there are several answers | `typethon check --fix --unsafe-fixes FILE` |
| nothing | only the writer of the program can choose | you |

Contracts and types are safe. A copy (`.copy()`, `copy.deepcopy(...)`) is unsafe, as is the text of a path (`str(path)`), whose
`repr` differs. `--fix` writes a copy only where no change of one would have to show in the other: where the program changes
either one while the other is still read, the help names what changes it, and you choose. An object with `__del__` that is used after it
is moved, raised out of its owner or passed twice gets advice in place of a copy, which would run `__del__` once more. An edit
adds the imports it needs.
`--format json` prints the same errors and edits as data.

## 6. A typethon file is a normal `.py` file

CPython runs the same source with the same output, outside the table of [differences](#differences-from-cpython).

- A program with `main` ends with one guard. It may hold any statements, as `sys.exit(main(sys.argv[1:]))`,
  `asyncio.run(main())` or a `try` around the call, and `main` may have parameters and a result. A module value that the
  guard assigns is changed for the whole program. A program without `main` needs no guard, and its top level runs. A file
  with `app = FastAPI(...)` needs neither. A guard that holds only `uvicorn.run(app)`, or a call of a function that holds
  only that, makes the same server; one that does more, as parsing arguments, runs as it is written and starts the server
  where it calls `uvicorn.run(app)`. A guard that never leads to `uvicorn.run` is refused (`invalid-entry-point`).
- A name CPython looks up is imported: `Any`, `Self`, `Callable`, `inout`. `list`, `dict` and the other builtins need no
  import, and `typing.List` is refused with its fix.
- A function, class or value of the module may have the name of a builtin, as `def format(...)`, when nothing at the top
  level reads the builtin before it. The names of types, as `list`, and of exceptions stay reserved (`name-conflict`).
- A signature or a field that names a class, a `NewType` or an alias defined further down needs `from __future__ import
  annotations` (`forward-reference`), as does one that writes `list[str]` below a method named `list`, and before CPython
  3.14 a field `date: date | None = None`, whose annotation reads the `None` just stored.
- `typethon build --module FILE` makes a module that Python imports under the same name, one file at a time.

## Types

| type | note |
|---|---|
| `int` | 64 bits |
| `float` | takes no `int` value: write `1.0` or `float(n)`. Arithmetic mixes the two |
| `bool`, `str`, `bytes` | a `str` and a `bytes` never compare or join |
| `list[T]`, `dict[K, V]`, `set[T]`, `frozenset[T]` | one type of item. `[1, "a"]` needs the annotation `list[int \| str]`, and `{"id": 1, "name": "x"}` `dict[str, Any]`, which the fix writes |
| `tuple[A, B]`, `tuple[T, ...]` | the first has a fixed length and takes a literal index, or any `int` when it has up to 64 items of one type that never changes, as `DAYS[n % 7]`; a loop, `zip`, `enumerate` and `list` read it, each item as a union when the items are values of several types that never change, and `sum`, `max` and `in` when they have one type. One whose items have one type and never change is taken where a `tuple[T, ...]` is. A list and a `tuple[T, ...]` also unpack, as `k, v = line.split("=")`, with CPython's `ValueError` for another count. A dict, a set, an iterator or an object with `__iter__` is put in a list first, as `first, *rest = list(d)`, which the fix writes |
| `T \| None`, `A \| B` | a union CPython cannot tell apart, such as `list[int] \| list[str]`, is refused |
| `Literal["a", "b"]` | texts, `int`s and `None`. A plain `str` or `int` in a variable is taken once `==`, `in ("a", "b")` or a `match` has told which of the values it is, nor a `list[str]` for a `list[Literal["a", "b"]]` |
| `NewType("UserId", int)` | over `int`, `float`, `bool` or `str`. Make one with `UserId(5)` |
| `class P(NamedTuple)` | fields, methods, `@property`, `@staticmethod`, `@classmethod` and `__str__`; for another special method write a `@dataclass`. One with methods is not exported by an extension module. It has `_replace(name=value)`, `_fields` and `_asdict()`, whose variable is annotated `dict[str, A \| B]` when the fields have several types. The error writes that type |
| `class M(TypedDict)` | keys are written in the code |
| enum, dataclass, class | see below and [Classes](#classes-and-subclasses) |
| `Decimal`, `UUID`, `Path`, `date`, `time`, `datetime`, `timedelta` | from their modules |
| `Callable[[A], R]` | see [Closures](#closures-and-function-values) |
| `Awaitable[T]`, `Coroutine[Any, Any, T]` | only as the result of a `Callable`, see [Tasks](#tasks-and-async) |
| `Name = Literal[...]`, `Name: TypeAlias = ...`, `Annotated[T, ...]`, `Final`, `ClassVar`, `Self`, `NoReturn` | an alias has no type variable. One that names itself is accepted for a whole JSON value, `Json = dict[str, "Json"] \| list["Json"] \| str \| int \| float \| bool \| None`, and read as `Any` |

A dict key or a set item is an `int`, `str`, `bytes`, `bool`, enum member, `Decimal`, `UUID`, date or time, or a tuple,
`frozenset`, union or optional of them, as in `dict[tuple[str, str | None], int]`, and tuples of differing lengths are
`tuple[str, ...]`. A `float` is not one.

### Optionals, narrowing and `match`

A value of `T | None` is tested before it is used as a `T` (`optional-value`).

- `is None`, `is not None`, `and`, `or`, `not`, an early `return` or `raise`, and `assert` narrow a variable or a field
  path such as `node.next`. `x == None` and `None != x` mean `x is None` and `x is not None`, except for an object of a
  Python package, whose own `==` runs. A list element is not narrowed: `first = xs[0]`, then test `first`.
- Where the test shows that the value is None, the name fits every `T | None` until a call may change it: after
  `if x is None:`, `return x` gives None whatever `x` was declared as.
- A property is a call, so a test does not narrow it, except the ones of a library whose value stays: `hostname`, `port`,
  `username` and `password` of a URL, `lastindex` and `lastgroup` of a match, `lastrowid` of a cursor and `returncode` of a
  process.
- An assignment ends a narrowing and narrows the name to what it is given, also in `lo, hi = 0, len(xs)` and
  `name, rest = pair()`. `a, b = b, a` gives each name what is known of the other.
- A narrowing also ends at a call or an `await` that may change the value, where a property, an operator, a `__str__`, a
  `__bool__` or the next item of a generator runs a method or function too. Keep the value in a local.
- `x not in (None, "")` and `x in KNOWN` show that `x` is not None, and `if exc.code == 404:` tells the type of a part of an
  exception. `int(x)`, `float(x)` and `sys.exit(x)` take a union whose members each fit.
- The branches of `a if c else b`, `and` and `or` may have different types where the value is only shown or converted, as
  in `print(n or "none")`.
- `isinstance(x, Kind)` tests an enum too, and `Kind(x)` takes a `Kind | str`. A mark such as `MISSING = object()` is
  written as an enum of one member: `x: str | Mark = Mark.MISSING`, tested with `isinstance(x, Mark)`.
- A method or a field that every member of a union has is called or read without a test: `shape.area()` of a
  `Circle | Square`, `at.isoformat()` of a `date | datetime`.
- `isinstance(x, int)` narrows a union, and so does `match`. What is left of the union is taken by a parameter or a
  variable that holds each of its types: after `if isinstance(x, str): return`, an `int | str | None` goes to an
  `int | None`.
- After a `try`, a name is narrowed where each path that goes on has narrowed it.
- A condition tests a value that can be false, or a union with such a type. An object without `__bool__` or `__len__`
  is refused (`implicit-truthiness`), and `check --fix` takes the test out.
  An `IntEnum` or a `StrEnum` with a member that is `0` or `""` is refused too, and the edit names that member.
- `a or b` and `a and b` give an operand as in Python, so `d["k"] or ""` of a `str | None` is a `str`, and
  `ok and "yes" or "no"` is a `str`. The operands that may come out have one type.
- The branches of `a if c else b` may have different types: `x if ok else None` is a `T | None`, `Dog() if big else Cat()`
  their base `Animal`, and `1 if ok else "none"` an `int | str`. `fields.get("n", 60)` of a `dict[str, str]` is an
  `int | str` in the same way, and `query.get("k", [None])[0]` a `str | None`. An empty `[]` beside `xs` has the type of `xs`. The items
  of a list display and the values of a dict display join in the first two ways, without a union, wherever the `None`
  stands: `[None, "a"]` and `["a", None]` are a `list[str | None]`, and `{None: " ", 1: "+"}` has the key type `int | None`. Only
  a dict display that reads as a record, with texts written out as its keys, as `{"count": 0, "last": None}`, needs its
  type written, which the fix does with `dict[str, Any]`.
- `x is True` and `x is False` test a `bool`, a `bool | None`, a union with `bool` or an `Any`. `type(x) is int` and
  `type(x) in (int, str)` tell the member of a union. `n in range(a, b)` tests an `int`, and `any(xs)` and `all(xs)` take
  whatever a condition takes. `len(range(a, b, c))` counts the numbers without making them.
- `x is y` compares with `None` or two members of one enum. Objects are compared by `==` or a field.
- `None` alone and `type[C]` are no types of a value: write `str | None` in each part of a tuple, and `Callable[[str], C]`
  for a class that is passed to be called.
- `month, year = None, None` after a branch that gave both a `str` makes each a `str | None`, as `month = None` does.
- A variable that is later given a `T | None`, as `step = came.get(step)`, is a `T | None` from its start, unless its type is
  written. `low = None` before a loop takes its type from `low = v if low is None else min(low, v)`, and `came = {start: None}`
  from `came[other] = at`.
- A parameter or a field whose default is `None` has the type `T | None`, which the fix writes for `x: T = None`.
- A function that always raises or exits is annotated `-> NoReturn`, and a call of it narrows as `raise` does.
- In a `match`, every value reaches a case. A missing enum member, subclass, union member or `None` is
  `non-exhaustive-match`, and a case that can never run is `unreachable-pattern`. A list matches by its items, as in
  `case ["push", n]:`, `case [Item(name="a"), _]:` and `case []:`. Mapping patterns (`{"k": v}`), starred
  patterns (`[a, *rest]`), `|` alternatives that bind names, and a class pattern on a caught `Exception` are refused;
  write `isinstance(e, ParseError)` for the last.
- A class may hold itself in a list, as `C | None` or as a member of a union, as the `left` and `right` of a syntax tree
  whose type is `Expr = Num | Binary`. Such an object is kept on the heap. A field that is always a `C` in a `C` is an error.

### Generics

```python
import copy
from collections.abc import Iterator
from typing import Generic, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")


def first(xs: list[T]) -> borrow[T]:
    return xs[0]


def each(xs: list[T]) -> Iterator[T]:
    for x in xs:
        yield copy.deepcopy(x)


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self: inout[Self], item: own[T]) -> None:
        self.items.append(item)


def main() -> None:
    stack: Stack[int] = Stack()
    stack.push(3)
    print(stack.items, first(["a", "b"]), list(each([1, 2])))


if __name__ == "__main__":
    main()
```

- Types and ownership are checked where the function or class is written, with `T` standing for every type, also one whose
  values are not shared freely, as a list. So a function that returns an item writes `borrow[T]`, one that keeps a `T` takes
  `own[T]`, and one that fills a new list with the items copies them. `first` is held to this even when only an `int` is ever
  passed, and so is a method that nothing calls.
- Each set of types gets its own copy of the function or class. A function of a library is checked for the types of the call,
  and reported there.
- A `TypeVar` takes no constraints. Its `bound` is a class of the program that is not generic.
- `Sequence[T]`, `Iterable[T]` and `Mapping[K, V]` are types of a parameter, and read-only. An `Iterable` is only looped
  over or passed on. A field, a result or a type inside another writes `list[T]` or `dict[K, V]`.
- A function passed for a `Callable[[T], R]`, or a `Callable` parameter handed on, says what `T` and `R` are, as any
  other argument does. A lambda takes its parameter types from the other arguments and says what `R` is. The same holds for a
  generic class: `Index(cities, lambda c: c.code)`.
- The arguments of `*args: T` and `**kwargs: T` say what `T` is. A list or an object among them moves into the tuple
  or dict the function reads.
- A generic function is called, not passed for a `Callable`; a lambda that calls it is.
- An annotation of a generic class names its type arguments. A bare `Stack` is refused.
- A static or class method called on the class reads the type arguments from its arguments or from the variable that takes
  the result, as the constructor does. Where neither says them and the method uses them, the call names them, as
  `Stack[int].empty()`.

### `Callable` and `TypedDict`

- A function value takes its arguments by position. It is a function, a lambda, a class, a method such as `obj.save` or
  `str.upper`, or a builtin such as `len`. A generator is not a value, and neither is `Shape.area` where it may take an object of a
  subclass that overrides `area`.
- A callback with the default `None` is `done: Callable[[int], None] | None = None`, which is also kept in a field without
  `own`; `check --fix` writes it for a parameter that has no type yet.
- A `Callable` parameter may default to a function or a builtin defined above it, as `log: Callable[[str], None] = print`. A
  function that an extension module exports has no such default.
- A function that only reads a parameter fits a `Callable` that has `inout` or `own` there. A dict or list of functions that
  differ only in that has the type with `inout` or `own`.
- `cls = A if test else B` needs no annotation when the function only calls `cls` after that line, in the same block. Every
  call, also in a `raise`, then picks the function or class again by the test, which is worked out once. Any other use needs a
  `Callable[...]`.
- A function with more parameters than the `Callable` fits when each of the others has a default, as Python calls it.
- A key of a `TypedDict` is a literal in the code: `m["name"]`, never `m[key]`.
- A key of `NotRequired[T]` is read after `if "note" in m:` or by `m.get("note")`, and it cannot hold `None`. `del` and
  `pop` take such keys only.
- A `dict[str, int]` parameter does not take a `TypedDict`.
- `TypedDict("Movie", {...})` is refused with a fix that writes the class.

### Enums and protocols

- The values are all `int` or all `str`. A plain `Enum` may also hold `float`s, or tuples of one shape.
- `auto()` numbers every member or none.
- An enum class is read like a list of its members: `sorted(Color, key=f)`, `set(Color)`, `", ".join(Word)`, `[*Color]`.
- A `StrEnum` or `IntEnum` member is taken where a `str` or an `int` is, also in a union or with `| None`, and is that
  value from there on: in a `list[str]` its `repr` is `'red'`. `text in list(Color)` compares with the values. A
  member of any other enum, `(str, Enum)` included, needs `.value`.
- `sorted`, `min`, `max` and `<` order the members of a `StrEnum`, an `IntEnum` or a `(str, Enum)` by their values.
- A member of a `StrEnum`, an `IntEnum` or a `(str, Enum)` has the methods of its value, as `state.upper()`. Read its
  characters from `state.value`.
- A `Flag` never changes, so it is shared freely and is a dict key or a set item, as an enum member is. `Fault[name]` gives the
  member of that name, or raises `KeyError`. `IntFlag` is refused,
  because it is also an `int`.
- A `Protocol` is the type of a parameter, a list item, a dict value, a field, a result or a variable, and any class with
  its methods and fields, at the same types, fits it. `list[Shape]` holds objects of all of them. `isinstance` and `match`
  test the classes, not the protocol. A union does not hold a protocol beside another class. A frozen dataclass that fits
  it keeps its fields from being changed through the protocol.

### Texts, formats and calls

- The template of `fmt.format(...)`, `fmt.format_map(d)` and `fmt % values` may be written in the code or be any `str`.
  One that only the running program knows raises CPython's errors, and it formats no `Decimal`, `Path`, date (in
  `format`), or union with a list or dict in it: write `str(x)`, or test the type first. Its fields `{0.name}` and `{0[key]}` raise a
  `ValueError`; write such a template at the call. A `bytes` template is refused: format a `str`, then `.encode()`.
  A format spec may hold fields, as
  `f"{x:{width}.{places}f}"`, or be a variable, as `format(x, spec)`, for an `int`, `float`, `bool`, `str` and a class
  with `__format__`; a `Decimal` takes a spec that is written out. The separators in a fraction that CPython 3.14 added, as
  in `.6,f`, are refused. An f-string takes `!s` and `!r`, and no `!a`.
- `str.maketrans` gives a `dict` from the numbers of characters, and `translate` takes one whose values are `int`, `str`
  or `None`. `hash` of a text is refused.
- A `sum` of `float`s or `Decimal`s needs a start: `sum(xs, 0.0)`. One of tests counts them: `sum(x > 3 for x in xs)`.
- `x in xs` of `float`s is refused.
- `open` takes the modes `r`, `w`, `a` and `x`, with `b` for bytes and `+` to read and write one file, written out, or as the only
  values that the function gives a variable: `mode = "a" if more else "w"`. Such modes are all of text or all of bytes. Text is
  UTF-8 unless `encoding=` names utf-8-sig, utf-16, utf-16-le, utf-16-be, cp1252, latin-1 or ascii. `errors=` is `strict`, `ignore`, `replace`
  or `backslashreplace`, and for `s.encode` also `xmlcharrefreplace`. `newline=` is `None`,
  `""` or `"\n"`, or an `if` expression of two of them. After a part of a text file longer than 8 KiB was read, a write
  needs a `seek` first: `f.seek(f.tell())`. A file has `closed` and `name`, and no `mode`, `encoding` or `buffering=`.
  After a part was read, `tell` raises `OSError` for a file that is utf-16 without `-le` or `-be`, holds `\r`
  or is read with `errors=`.
  A loop over `f` that goes on does not give `f` another file (`borrow-conflict`): give the other file a name of its own.
- `*args: T` and `**kwargs: T` hold one type.
- `f(*pair)` spreads a tuple, also one of a field, an item or a call, as `f(*trail[-1])` or `f(*size_of(x), True)`, and a
  list into a `*args` parameter.
- `f(**options)` fills the named parameters of `f` from a `dict[str, T]` kept in a variable or a field, with CPython's
  `TypeError` for a key that is missing or unknown. Each value of a `dict[str, Any]` is checked for its parameter.
- `**kwargs` of `Any` values cannot fill a parameter whose type no `Any` becomes, as an object. Name the keywords in place of `**kwargs`;
  `check --fix --unsafe-fixes` writes them where every call of the function is found, and takes out a `*args` or `**kwargs` without a type
  that no call fills.
- A decorator of the program is applied when the program is compiled. Its wrapper calls `func(*args, **kwargs)` and does
  not store `func`; the function may have `*args` and `**kwargs` of its own. A decorator that registers a function ends in `return func`.
- Refused builtins: `memoryview` (slice the `bytes`), `id`,
  `slice`, `vars`, `globals`, `locals`, `eval`, `exec` and `compile`.

## Differences from CPython

| what | CPython | typethon |
|---|---|---|
| `str(stop)`, `repr(stop)` and `stop.args` of the `StopIteration` of a generator that returned a value | show the value | are empty. Read `stop.value` |
| the `repr` of a `StrEnum` or `IntEnum` member kept in a place of type `str` or `int`, as an item of a printed `list[str]` | `<Color.RED: 'red'>` | the value, `'red'`. Give the place the type of the enum |
| `s.encode(name)`, `b.decode(name)`, `open(p, encoding=name)` with an encoding other than utf-8, utf-8-sig, utf-16, ascii, latin-1 and cp1252 | works | an error of the compiler, or `NotImplementedError` where `name` is a variable |
| an `int` result outside 64 bits | a larger number | `OverflowError: integer result does not fit in 64 bits`. A constant that large is `integer-overflow`, but only its final value counts: `MOST = 2**63 - 1` is one |
| `os.kill(pid, sig)` with a `sig` outside 32 bits | sends the signal its lowest 32 bits name | `OverflowError`, as every other number that goes to the system and does not fit the type the system takes |
| `1.0 / 0.0`, `0.0 / 0.0` | `ZeroDivisionError` | `inf`, `nan` |
| `math.sqrt(-1.0)`, `math.log(0.0)`, `math.exp(1000.0)` | `ValueError`, `OverflowError` | `nan`, `-inf`, `inf` |
| `1e300 ** 2`, `(-8.0) ** 0.5` | `OverflowError`, a complex number | `inf`, `nan` |
| `2 ** n` with a negative `n` | a `float` | `ValueError`. `2 ** -1`, written out, is a `float` |
| `nan` inside a list, tuple, dict or object | equal to itself when it is the same object | never equal. Sorting one raises `ValueError` |
| an object whose `__eq__` does not equal it to itself, looked for in `d.values()`, with `deque.index` or in a display with a value that may be `None`, as `x in (a, b)` | found, as it is the same object | not found, as `__eq__` decides. A list, set or dict finds it, as in CPython |
| an exception nothing catches | a traceback, exit code 1 | the same traceback without the source lines and the calls inside the standard library, and with a comprehension or a `sort` key under the function that holds it, exit code 101. Of more than 32 calls it shows the first 16 and the last 16 |
| recursion | `RecursionError` at about 1,000 frames | the same `RecursionError`, when the stack is nearly full |
| a failed write to stdout | `BrokenPipeError` or another `OSError` | a panic no `except` catches, exit code 101 |
| a new value given to an `inout` parameter by its name, as `n += 1` or `slot = None` | the caller keeps the old value | the caller sees the new value |
| an `Any` that enters a variable of another type | goes on with the wrong type | `ValueError` |
| `e.args` of an exception whose argument is not one text | a tuple | shown whole by `print`, `str` and an f-string where the class is known, else refused or `NotImplementedError`. Read `str(e)` or a field |
| an open iterator, or an object with `__del__`, of a function that raised | closed, or its `__del__` run, after the caller's `except` block | before it, from the last one the function made to the first |
| a `yield` in a `finally` while the iterator closes | prints an error and goes on | gives no item |
| a `sqlite3` row that does not fit the type written for it | the row as it is | `sqlite3.DataError` |
| a second `await` of a task that gave a list, dict, set or object | the same object | `RuntimeError` |
| a NUL in the host name of `socket.create_connection` or `socket.getaddrinfo` | looks up the part before it | `ValueError: embedded null character`, as every other text that goes to the system raises what CPython raises for a NUL |
| a lone surrogate in a `str` | allowed | refused in a literal, and `chr(0xD800)` raises `ValueError` |
| text of the system that is not UTF-8, as an argument, an environment variable, a file name, a link or a user name | a `str` with lone surrogates | `UnicodeDecodeError` where the program reads it. In the message of an exception each broken part is `\ufffd` |
| a set, object or copy that does not fit in memory | `MemoryError` | the process ends. A list, dict or text raises `MemoryError` |
| a `Decimal` operation whose exact digits need more than about 2 GB, as `Decimal(1) + Decimal("1E+3000000000")` with a precision that keeps them | computes for minutes, or `MemoryError` | `MemoryError` at once |

The order of a set of texts changes from run to run, as in CPython.

## Several files

The file given to `typethon` is the entry. The files it imports are found where CPython finds them: in the folder of a
script, or in the folder above the package when the entry is in one. All files are compiled as one program.

- Every form of import works at the top of a file and inside a function, relative ones inside a package. An import inside a
  function is `invalid-import` where moving it would change what the program does: its file, which nothing has loaded yet,
  prints as it loads, reads `os.environ`, `sys.argv`, a file, the clock or a value of another file that a function names in
  `global`, calls what may do so, or may raise, as `LEVELS["mid"]` where the table in that file has no such key, or a class or
  value it gives is read outside its block. A function may be, as `backend` after `if backend is None: from .api import run as backend`.
  Constants, tables, `Path(__file__).parent`, `re.compile(...)` and calls of quiet functions and classes of that same file are
  fine. The fix moves the import up. A relative import in a script is `invalid-import`.
- Two files may define the same name. A name that another file defines or imports and this one does not import is
  `name-conflict`. A file may import a library name from another file that imports it at its top, as `from compat import json`.
- An import cycle is accepted where CPython accepts it. No file imports an entry that is a script.
- `from counter import total` keeps the value of `total` at the import, as in CPython. Where a function of `counter.py`
  gives `total` another value, that import at the top of a file is `invalid-import`: import the module and read `counter.total`.
  Inside a function the import takes the value of that moment. Only a function
  of its own file gives a module value another one, so `counter.total = 0` in another file is refused.
- `if TYPE_CHECKING:` holds imports, classes, type aliases and type variables, and annotations alone use their names. A
  file that is imported only there is read for its types, and its top level does not run. `--fix` writes an import there
  when the type stands in a file that loads this one.
- An `if` over `sys.version_info`, `sys.platform`, `sys.implementation.name`, `os.name`, `hasattr(MODULE, "NAME")` of an
  imported standard module or a constant set from the first four keeps the branch that runs, and the other is not
  checked.
- A `try` that only imports, with `except ImportError`, is settled when the program is compiled. It keeps its imports
  where typethon has them all, and the `except` body where one of them is not installed beside that Python. An import that
  is installed and that typethon lacks, as `import numpy`, is `unresolved-import`, because CPython would run it; the fix
  writes the `except` body in place of the `try`. A project file that raises `ImportError` itself as it loads is
  `invalid-import` in such a `try`: test its condition in an `if`. In a wheel, a package that is not in the standard library is
  refused even where it is not installed, as it may be where the wheel is used.
  A read of `problem` in the body of `except ImportError as problem` is the `ModuleNotFoundError` CPython raises for the missing
  package. Where the package is there and lacks the module or the name, CPython's text names more than that, so the read is refused.
- Two files may give one name to different things, as `import json as os` in one and `import os.path` in the other. In one
  file the later import takes the name, as in CPython, and a project file that the earlier one names still runs. Where a line
  between the two reads the name, the later import is `name-conflict`: import one of them under another name. A function there that
  reads it counts too, called or not. Two imports that lead to one definition of the project are one thing, so either may stand first.
- An import may name a [typethon package](modules.md) that is installed beside the Python that runs the compiler. A file of the project and a
  library that typethon has come first.
- An error names its file, and `--fix` writes each file of the same project.

## Libraries

A module or a name that is not provided is `unresolved-import`, and the error lists what there is. The names of
`contextlib` and `typethon` are imported without `as`.

An object of a library has the fields, methods and parameters that CPython documents. What typethon keeps in it besides
is out of reach: `Fraction(1, 2).top` is `unresolved-attribute`. A program may use any of these names for its own classes,
fields and subclasses. A class that only its library makes, as `zipfile.ZipExtFile` or `sqlite3.Connection`, is named in
annotations and never called.

A library of the standard library behaves as in the CPython that runs the compiler. A package from outside it is built into
typethon and is not read from the environment, so the version you have installed changes nothing. Its behavior is that of one
version, which the tests compare with:

| package | version |
|---|---|
| `anyio` | 4.16.0 |
| `bcrypt` | 5.1.0 |
| `email-validator` | 2.4.0 |
| `fastapi` | 0.168.4 |
| `httpx` | 0.29.0 |
| `pwdlib` | 0.4.2 |
| `pydantic` | 2.14.4 |
| `pydantic-settings` | 2.16.4 |
| `pyjwt` | 2.15.1 |
| `python-dotenv` | 1.2.4 |
| `python-jose` | 3.5.0 |
| `requests` | 2.34.2 |
| `sqlmodel` | 0.0.51 |
| `starlette` | 1.11.2 |
| `uvicorn` | 0.58.0 |

Code written for an older version may see another answer. A FastAPI route behind `HTTPBearer` or `APIKeyHeader` answers a request
without credentials with 401, as FastAPI does since 0.122; before that it was 403. `passlib` follows 1.7.4, its last version.

| module | what differs, and what to write instead |
|---|---|
| `anyio` | `sleep` only. For the rest, use `asyncio` |
| `argparse` | see [below](#argparse) |
| `ast` | `literal_eval` only, given a text. Its result is an `Any`, as that of `json.loads`: keys are texts, and bytes, sets, complex numbers and `...` raise `ValueError`, whose text names the kind of the node (`<ast.Name object>`) where CPython prints its address or, from 3.14, its fields. A tuple enters a `tuple[...]` variable, and prints as a list while it is an `Any` |
| `asyncio` | see [below](#asyncio) |
| `atexit` | `atexit.register(f, a, k=b)` is a statement or the decorator `@atexit.register`, and `unregister` takes a top-level function; where the program also hands that function on as a value, none is registered through a variable. The arguments are read when `register` runs, but a list or an object in a module value that a function gives another value is read at the end of the program, as is the object of `register(LOG.close)`. Refused in an extension module and in a FastAPI app: use `lifespan` |
| `base64`, `hashlib`, `hmac`, `secrets` | no `b32encode`. `blake2b` and `blake2s` take `digest_size`, `key`, `salt` and `person`, not the tree options. `hashlib.new("sha3_256")` raises `NotImplementedError` |
| `bcrypt`, `jose`, `jwt`, `passlib`, `pwdlib` | see [below](#tokens-and-passwords) |
| `binascii` | no `uu` or quoted-printable functions. `hexlify(data, None)` is accepted, as is leaving `sep` out |
| `calendar` | a weekday is an `int`, so it prints `3` where CPython 3.12 prints `calendar.THURSDAY`. `timegm` takes a `struct_time` |
| `codecs` | `encode`, `decode`, `lookup(name).name`, `open`, the `BOM` constants and `getincrementaldecoder("utf-8")()`. `encode`, `decode` and `open` take utf-8, ascii and latin-1, written out. A file of `codecs.open` is read whole at its first read, so a byte that cannot be decoded raises there, and its `seek` takes a position only. No `getreader`, `getwriter`, `EncodedFile` or `register` |
| `collections` | write `class P(NamedTuple)` for `namedtuple`. `ChainMap(a, b)` and `new_child(m)` take their dicts, and `cm.new_child()` and `cm.parents` take the chain, so none of them is used afterwards: write `scope = scope.parents`, or `copy.deepcopy(cm).parents` to go on with both. `cm.maps` reads one dict of the chain. A program has one `defaultdict` factory for each value type. `copy()` of a table whose items can change is refused: write `copy.deepcopy(d)` |
| `collections.abc`, `typing` | a class may extend `Mapping`, `MutableMapping`, `Sequence`, `MutableSequence`, `Set`, `MutableSet`, `Iterable` or `Iterator`, and gets the methods it does not define. Such an object is annotated with its own class, not with `Mapping[K, V]`. As a parameter write `inout[dict[K, V]]` or `inout[list[T]]` for `MutableMapping` and `MutableSequence`, and `list[T]` for `Collection`. Write `x: T = value` for `x = cast(T, value)`, which raises `ValueError` for an `Any` of another type, and a union for `overload`. `assert_never(x)` stands alone in the last `case _:` of a `match`; anywhere else write `raise AssertionError(...)` |
| `configparser` | `cfg["a"]["x"] = v` is refused: write `cfg.set("a", "x", v)`. `get`, `getint`, `getfloat` and `getboolean` take no `fallback=None`. `cfg["a"]` finds a name in another case only where `optionxform` keeps names or lowers them: with another `optionxform` write `cfg.get("a", "x")` |
| `contextlib` | `suppress`, `nullcontext`, `closing` and `redirect_stdout` are written in a `with`; the name that `closing` is given, or gives to `as`, is not assigned inside. `redirect_stdout` takes an `io.StringIO` or a text file that `open` gave, or `sys.stdout` or `sys.stderr`; for an object with a `write` of its own, redirect into an `io.StringIO` and write its text to the object after the `with`. No `redirect_stderr`, `AbstractContextManager` or `AbstractAsyncContextManager`: name the class that has `__enter__` and `__exit__` |
| `contextvars` | `ContextVar`, `Token`, `copy_context` and `Context`. A value never changes: a number, a text or a tuple of them. `ctx.run` takes a function without parameters or result, as `ctx.run(lambda: f(x))`. Refused in an extension module and in a FastAPI app: use `request.state` |
| `copy` | `deepcopy`, and `copy` of a list, dict, set or object whose items and fields never change; the rest shares them, so write `copy.deepcopy(x)`. A file, connection, task, lock or queue has no copy: pass the object itself. Nor has an exception whose `__init__` gives `super().__init__` other values than it takes, as `super().__init__(f"line {line}")`, because CPython makes the copy by calling `__init__` with those |
| `csv` | a reader is made over a list of lines, a file or an `io.StringIO`, and a writer over one that a variable or a field holds. A writer is not passed on or kept: give the other function the file, as `out: inout[TextIO]`, and write `w = csv.writer(out)` there. A row is a list, a tuple, a named tuple, an `Any` or a view of a dict, and a `None` in it is written empty; a `DictWriter` also takes a `TypedDict`. A `DictReader` gives each row as a `dict[str, str]`: a row shorter than the field names raises `csv.Error` unless `restval=` is given, where CPython fills in `None`, and a longer one raises it too, where CPython keeps the rest under `None`. `field_size_limit` is asked when the reader is made. Options are keywords. No `dialect` or `QUOTE_NONNUMERIC` |
| `dataclasses` | no `InitVar`: write a field. `astuple` takes an object whose fields are values that never change, dataclasses, and lists, dicts, sets and tuples of them. `replace`, `fields` and `astuple` of a variable that holds an object of a subclass with other fields stand in a method, as `replace(self, name="x")`, where `self` has the class of the object. |
| `datetime`, `zoneinfo` | `utcnow()` and `utcfromtimestamp()` give a value without a zone, and never print the warning CPython 3.12 added. A file that uses both the module and the class gives one of them another name, as `import datetime as dt`. Zones come from the system, not from `tzdata`. A `timezone` or a `ZoneInfo` stands for a `tzinfo`; a `datetime` does not stand for a `date`: write `x.date()`. An extension module takes and returns Python's own classes. `strftime` takes `%-d`, `%-m`, `%-H`, `%-I`, `%-M`, `%-S`, `%-j` and `%-y`; `strptime` does not |
| `decimal`, `uuid` | `getcontext()`, `setcontext`, `localcontext` and `Context` have `prec` and `rounding` only: no traps, flags or `Emax`. An `await` inside `with localcontext()` is refused. An extension module takes and returns Python's own `Decimal` and `UUID`, and has a context of its own |
| `difflib` | the sequences are a `str` or a list, and `s.a` and `s.b` are not kept as fields. A generator given to `restore` or `ndiff` is put in a list first: `restore(list(delta), 1)`. `unified_diff` and `context_diff` take lists of lines. No `HtmlDiff` or `diff_bytes` |
| `email` | writes messages: `EmailMessage`, the classes of `email.mime`, `email.header.Header`, `email.encoders` and the functions of `email.utils`. No reader: no `email.parser`, `message_from_string` or `decode_header`, and no `policy=`, `localtime`, `walk` or `iter_attachments`. Every message is one type, so a function that takes any of them takes `email.message.Message`; a program does not extend it. A part is read as `msg.get_payload(0)`, bytes as `get_payload(decode=True)`, and `get_content` gives the text of a text part. `set_content` and `add_attachment` take a `str` or `bytes`, not a message. A header is a `str` or a `Header`: write `format_datetime(d)` for a date and `formataddr((name, address))` for an address. A list of addresses with a group or a comment raises `NotImplementedError`. A boundary that is not given is written but not added to `msg["Content-Type"]`. The charsets are UTF-8, ASCII, Latin-1 and cp1252 |
| `errno` | the constants and `errorcode` of the system the program is compiled on |
| `fastapi`, `starlette`, `uvicorn` | see [below](#fastapi) |
| `fractions` | `numerator` and `denominator` are 64-bit `int`s, as every `int`. `**` takes an `int` or a `float`, and `2 ** f` is refused, as the type of its result depends on `f`. `sum` needs a start: `sum(xs, Fraction(0))`. No `from_decimal`. An extension module takes and returns Python's own `fractions.Fraction` |
| `functools` | `cache` and `lru_cache` take a function whose parameters are `int`, `str`, `bool`, `bytes`, tuples of them or `None`, and which returns a number, a text or a tuple of them, or a function without parameters. A call that names an argument or leaves out a default finds the entry of the full call, where CPython runs the function again. `name = partial(f, a, k=b)` takes any function, one of a library or a builtin too, where `name` is called or passed on after that line. Given its value in several branches, a `partial` of a function of a library takes no more arguments, and the error says which `def` to write otherwise. Passed on directly, it stands where the number of arguments is known, as `key=`, `map`, `reduce` or a `Callable[[int], str]`. No `func`, `args` or `keywords` of it. No `cached_property` |
| `getpass` | `getpass`, `getuser` and `GetPassWarning`. Without a terminal, `getpass` writes the warning to stderr itself, so the filters of `warnings` do not reach it. No `echo_char` |
| `glob`, `pathlib` | `glob`, `rglob` and `iterdir` give a list. A `str` is not taken for a `Path`, nor a `Path` for a `str`: write `Path(text)` or `str(path)`. A `str \| Path` or `str \| os.PathLike[str]` takes both and is kept as its text, so `Path(p)`, `str(p)`, `open(p)` and `os` take it, and no `isinstance` or `repr` tells which of the two it was. `sorted` orders paths by their text. `PurePath` and `PurePosixPath` are one type, apart from `Path`: write `PurePath(path)`. `walk`, from Python 3.12, is written `for root, dirs, files in path.walk():`, without `on_error`. No `copy` or `move`: write `shutil.copy2` or `shutil.move`. No `PureWindowsPath`, `with_segments` or `from_uri` |
| `dotenv` (python-dotenv) | `load_dotenv`, `dotenv_values` and `find_dotenv`, for files in UTF-8. `dotenv_values` gives a `dict`. An extension module has no `load_dotenv`. No `stream=`, `get_key`, `set_key` or `unset_key` |
| `gzip`, `zlib` | `compress` and `decompress` of whole values. `gzip.open` and `gzip.GzipFile`, also with `fileobj=`, read a file, which is unpacked whole at the first read; the mode is written out, and text is UTF-8. A file is written with `f.write(gzip.compress(data))` |
| `heapq`, `bisect` | items need `<`: numbers, texts, tuples, or a class with `__lt__` |
| `http`, `http.client` | `HTTPStatus` with `phrase`, `description` and `is_success` and the rest, `responses`, `HTTPResponse` and `HTTPMessage` as the types of an answer and its headers, and the exceptions a program catches, as `HTTPException`. `HTTPConnection` and `HTTPSConnection` have `request`, `getresponse`, `connect`, `send`, `close` and `sock`, with a body of `str`, `bytes` or `None` and headers as `dict[str, str]`. No `putrequest`, `putheader`, `set_tunnel`, `source_address=`, body from a file or host name outside ASCII. The answer of a connection holds its headers in `headers`, not in `msg`. In an `async def` a request is refused: write `httpx.AsyncClient`. There is no `http.cookies` |
| `http.server` | `HTTPServer`, `BaseHTTPRequestHandler` and `SimpleHTTPRequestHandler`. The server answers one request at a time: no `ThreadingHTTPServer`, and no class that extends `HTTPServer`. `server_close` ends the server, so a function that calls it on a parameter writes `inout[HTTPServer]`. A handler that sets one of its fields, as `self.close_connection`, writes `self: inout[Self]`, and fields of its own are set in `__init__`, whose `*args, **kwargs` are handed on to `super().__init__` |
| `html`, `html.parser` | `escape` and `unescape`. An override of a handler takes `tag: str`, `attrs: list[tuple[str, str \| None]]` or `data: str`, and writes `self: inout[Self]` when it changes the parser. `HTMLParser()` does not call an overridden `reset`: set the fields of the class in `__init__`. A handler does not call `reset`, `feed` or `close`. No `html.entities` |
| `httpx`, `httpx2`, `requests`, `urllib.request` | see [below](#http-clients) |
| `importlib.metadata` | `version(NAME)` and `PackageNotFoundError`. An extension module asks Python each time it runs. A program reads it when it is compiled, from the packages beside that Python, with the name written out |
| `importlib.resources` | `files(PACKAGE)` with the name written out, `__package__` or an imported package of the program. It gives the folder as a `Path`, where the source stood when the program was compiled, as `__file__` does. No `as_file`, `read_text` or `open_text`: write `files(PACKAGE).joinpath(NAME).read_text()`. Refused in an extension module |
| `inspect` | `cleandoc` only. A signature, a docstring, a frame or source text is not there while a compiled program runs |
| `io` | `StringIO`, `BytesIO` and `UnsupportedOperation`, which is an `OSError` and a `ValueError`. A `StringIO` takes `newline=""` or `newline="\n"` and raises `NotImplementedError` for another. A parameter that takes a file as well is a `TextIO` or a `BinaryIO` of `typing` |
| `ipaddress` | `ip_address`, `ip_network` and `ip_interface` give a union: test it with `isinstance(x, IPv4Address)` before reading a member that only one of them has. An `int` is 64 bits, so `int(address)` of a larger IPv6 address and `num_addresses` of a block above 2**62 addresses raise `OverflowError`: read `packed` or `prefixlen`. Only objects of one class are compared. `collapse_addresses` takes a list of one class. An interface is not an address: write `interface.ip`. An address is made from an `int`, `str` or `bytes`, not from an address: write `str(address)`. The hash of an address differs from CPython's |
| `itertools` | takes a list, tuple, set, dict, dict view or text, and `combinations`, `permutations` and `product` also a generator, which CPython reads to its end first too. `islice` also takes an iterator, such as `count()` or a generator, where the slice is read: in a `for`, a comprehension, `list`, `sum` or `next`. `count()` may also be kept in a field or a module value, whose type is `itertools.count`, and `next(self.ids)` changes the object, so its method writes `self: inout[Self]`; a class that Python reaches in an extension module cannot hold one yet. `tee` is written `a, b = tee(xs)` over a list, tuple or text. `groupby` gives each group as a list, so it calls `key` for the item after a group before it gives that group. `product` takes `repeat=2` or `repeat=3`. `chain` takes up to four inputs: give more to `chain.from_iterable([...])` |
| `json` | `dumps`, `loads` of a `str` or of `bytes` in UTF-8 or UTF-16, both also as values, as `parse: Callable[[str], Any] = json.loads`, `dump`, `load`, `JSONDecoder` with `decode` and `raw_decode`, and `JSONDecodeError` with `msg`, `lineno`, `colno` and `pos`. `loads` and `load` take `object_hook`, `object_pairs_hook`, `parse_float`, `parse_int` and `parse_constant`: a function from a `dict[str, Any]`, a `list[tuple[str, Any]]` or a `str` to a JSON value, so not `Decimal`, `OrderedDict` or a class of the program. `indent` is an `int` or None, `separators` is written out or picked by an `if` expression, which goes together with an `indent` picked by the same test, and `default=` names a function. `dump` with `allow_nan=False` writes nothing when it raises, where CPython leaves the part before the number in the file |
| `locale` | `getpreferredencoding`, and `setlocale` with a locale, as `setlocale(LC_ALL, "")`, which checks the name and gives it back. typethon writes numbers and dates the same way in every locale, so a program that also writes or reads the name of a day or a month, as `%a` or `%B`, is refused with it. No `format_string`, `currency`, `atof`, `strcoll` or `getlocale` |
| `logging` | `getLogger`, `basicConfig`, `Logger`, `Formatter` in the three styles, `StreamHandler` over `sys.stdout` or `sys.stderr`, `FileHandler`, `NullHandler` and `handlers.RotatingFileHandler`. The `msg` of a record is the message as a text before its arguments are put in, and cannot be assigned. Write `warning` for `warn`. `getattr(logging, name, default)` gives the level of a name, or `None` for the default `None`. A method picked by name, as `getattr(logger, name)(message)`, is written `logger.log(level, message)`. A logger may be a field or a parameter. A handler keeps a copy of its formatter as it was given; `handler.formatter` lends that copy, so another handler takes `copy.deepcopy(handler.formatter)`. `handler.level` and `handler.baseFilename` are read, and `isinstance(handler, logging.FileHandler)`, or a tuple of handler classes, asks which kind a handler is. A message with arguments is a literal. No filters, `extra`, `LoggerAdapter`, `filename` or `lineno` fields, or handler classes of your own: subclass `Formatter`. `exception`, `exc_info=True` and `exc_info=err` of an exception write the message without the traceback, and are refused in a program that logs to stdout or to a file |
| `math` | no `gamma` or `lgamma`. A `float` `prod` needs `start=1.0`. `hypot`, `gcd` and `lcm` take their numbers one by one or as one `*items` of a list or tuple |
| `mimetypes` | `guess_type`, `guess_file_type` where the Python that compiles the program is 3.13 or later, `guess_extension`, `guess_all_extensions`, `add_type` and `MimeTypes`. The tables such as `types_map` are not there: call the functions |
| `operator` | `itemgetter(1)` and `attrgetter("a.b")` are written in a call, as `key=itemgetter(1)` |
| `os`, `sys` | `os.environ` is copied where it is a value: `dict(os.environ, A="1")`, `found.update(os.environ)`; a name holds `dict(os.environ)`. It is changed by `os.environ[key] = value`, `del`, `setdefault`, `pop` and `update` in a program, and is read-only in an extension module. `sys.argv` is read-only and there is no `sys.executable` or `sys.path`. `encoding` of `sys.stdout`, `sys.stderr` and `sys.stdin` is `"utf-8"`, and is refused in an extension module. `reconfigure` of `sys.stdout`, `sys.stderr` and `sys.stdin` takes `encoding="utf-8"`, `errors`, `newline`, `line_buffering` and `write_through`, and is refused in an extension module. `os.system` and the four `os.exec` functions `execv`, `execve`, `execvp` and `execvpe` write out what the program printed before they start; the others, as `execl`, are not there. `os.terminal_size((80, 24))` is given its two numbers written out. `os.walk` and `os.scandir` are called where they are read, and `onerror=` is refused. `entry.stat()` of `os.scandir` asks the system at each call, where CPython keeps its first answer |
| `orjson`, `ujson` | refused, outside the `render` of a FastAPI response class |
| `pickle` | refused. Write `json` or a model's `model_dump_json` |
| `platform` | `system`, `node`, `release`, `version`, `machine`, `platform`, `python_version` and `python_implementation`. `platform()` knows macOS and a Linux with glibc, and raises `OSError` elsewhere |
| `pprint` | a dict or a set is printed when its keys or items have an order: numbers, texts, `bytes`, tuples of them, or, for the keys of a dict, an `IntEnum` or a `StrEnum`. A `TypedDict` is refused. `PrettyPrinter` takes no `stream`: write `f.write(printer.pformat(x) + "\n")` |
| `pydantic`, `pydantic_settings` | see [below](#pydantic) |
| `queue`, `threading` | refused, as a program is one thread. Use `asyncio.Queue` and `asyncio.create_task`; `--fix` takes the locks out of a file that starts no thread |
| `random` | `seed(int)` gives CPython's numbers, also `Random(7)` with its `choices`, whose weights are floats. `sample` and `choice` take a `range`. Write `secrets` for `SystemRandom` |
| `re` | see [below](#re) |
| `shlex` | `split`, `join`, `quote` and the class `shlex`, which reads a `str`: write `shlex.shlex(f.read())` for a file. No `source`, `sourcehook`, `debug` or `next(lex)`. To read `lex.lineno` between tokens, call `lex.get_token()` in a `while` |
| `shutil`, `tempfile` | `shutil` takes and gives a `str`. `make_archive` and `unpack_archive` write and read `"zip"` only, written out: use `tarfile` for the others. `rmtree` takes `ignore_errors`, not `onerror` or `onexc`: write a `try` around it. The `ignore=` of `copytree` is `ignore_patterns(...)` or a function that gives a `set[str]`, and the `shutil.Error` of `copytree` holds its list as text. `copyfileobj` reads the whole file at once, whatever its `length`, which is not a call. `NamedTemporaryFile` and `TemporaryFile` take a mode written out, such as `"w+"`, and no `buffering` or `errors`. No `SpooledTemporaryFile` |
| `signal` | `signal.signal` takes `SIG_IGN` or `SIG_DFL`. For a function, write `loop.add_signal_handler(...)` |
| `smtplib` | `SMTP` and `SMTP_SSL` are one type, `smtplib.SMTP`, which a program does not extend. `login` tries `CRAM-MD5`, `PLAIN` and `LOGIN`. Receivers are a `str` or a `list[str]`, and options are lists. Without `context=` the certificate of the server is not checked, as in CPython: write `starttls(context=ssl.create_default_context())`. The `args` of an exception hold its text; read `smtp_code`, `smtp_error`, `sender` and `recipients`. No `LMTP`, `auth`, `source_address=`, `keyfile=` or `set_debuglevel(2)`. TLS uses the OpenSSL of the system |
| `socket` | `socket.socket` of `AF_INET`, `AF_INET6` or `AF_UNIX`, for streams and datagrams, with `connect`, `connect_ex`, `bind`, `listen`, `accept`, `send`, `sendall`, `sendto`, `recv`, `recvfrom` of a datagram, `settimeout`, `gettimeout`, `setblocking`, `setsockopt`, `getsockopt`, `getsockname`, `getpeername`, `shutdown`, `fileno`, `close` and `with`; `create_connection`, `create_server`, and `getaddrinfo` with `AF_INET` or `AF_INET6` written in the call, because their addresses have two and four parts. `accept`, `getsockname`, `getpeername` and `recvfrom` give `(host, port)`, so they work on `AF_INET` only and raise `NotImplementedError` elsewhere. A socket closes when its owner ends. No `makefile`, `recv_into`, `dup` or `select`. In an `async def` a call that waits holds up every other task, as in CPython: `asyncio.open_connection` and `asyncio.start_server` do not. Names and addresses: `gethostname`, `getfqdn`, `gethostbyname`, `gethostbyname_ex`, `gethostbyaddr`, `inet_aton`, `inet_ntoa`, `inet_pton`, `inet_ntop`, `AF_INET`, `AF_INET6`, and `gaierror` and `herror`. `socket.error` is `OSError` and `socket.timeout` is `TimeoutError`. `setdefaulttimeout` holds for new sockets, for `http.client`, for `urllib.request.urlopen`, for `smtplib` and for the connections that `http.server` accepts, where no `timeout=` is given; `requests`, `httpx` and `asyncio` do not read it, as in CPython, and neither does the search for the name of a host. `handle_request` of `http.server` waits for a request without a limit, where CPython gives up after the default timeout. It takes `None` or more than 0 seconds, and is refused in an extension module |
| `sqlite3`, `sqlmodel` | see [sqlite3](#sqlite3) and [SQLModel](#sqlmodel) |
| `ssl` | `create_default_context()` without arguments, `_create_unverified_context()`, `check_hostname`, `verify_mode`, the `CERT_` constants, `SSLError` and `SSLCertVerificationError`, for `smtplib`, `urllib.request`, `HTTPSConnection` and the `verify=` of `httpx`. `context.wrap_socket(sock, server_hostname=host)` takes a connected socket and gives a `socket.socket`; a host outside ASCII is written in its `xn--` form. No own certificates, and no `_create_default_https_context`: give the context to each request |
| `stat` | the modes, `S_ISDIR` and the others, `S_IMODE`, `S_IFMT` and `filemode`. No flag of one system alone |
| `statistics` | the data are numbers of any iterable, and the last digit can differ. `mean`, `median`, `variance` and `pvariance` of `int`s are refused, as CPython gives an `int` where the answer is whole: write `[float(x) for x in xs]` |
| `string`, `textwrap` | `Template` takes a `dict[str, str]`, and is not a base class. `TextWrapper` has the options of CPython, `wrap` and `fill`. `shorten` has no `expand_tabs`, `replace_whitespace` or `tabsize`, which change nothing there |
| `struct` | the format is a literal or a text constant of the module or of a class, as `self.LAYOUT`. `pack_into` writes into a `bytearray`. No `e` or `p` |
| `subprocess` | the command is a `str`, a list or a tuple of texts; `args` and `cmd` of the result hold it as a list. `text=True` is a literal, as it picks `str` or `bytes`. Output that was not captured is empty, not `None`. `stdout`, `output` and `stderr` of a `CalledProcessError` or a `TimeoutExpired` are always a `str`, also of a run without `text=True`, where CPython gives `bytes`. `Popen[str]` is a `Popen` made with `text=True`, and `Popen` or `Popen[bytes]` one without. `stdin=`, `stdout=` and `stderr=` take `PIPE`, `DEVNULL`, `STDOUT`, an open file or the stream of another `Popen`. `errors=` of `run` and `check_output` is `"strict"`, `"ignore"` or `"replace"`. No `preexec_fn`, no `executable=`, no `errors=` of `Popen`, and no `encoding=` but UTF-8 |
| `tarfile` | modes `r`, `w` and `x`, plain or with `:gz`; no `bz2`, `xz`, `zst`, stream mode such as `r\|gz`, or `a`. The whole archive is held in memory, and one that is damaged raises when it is opened. So a loop over an archive that was closed before its members were read gives them, where CPython raises `OSError`. Close an archive that is written, or open it in a `with`; one written into a buffer stands in `with tarfile.open(fileobj=buffer, mode="w:gz") as tar:`, which fills the buffer at its end, after an exception with the members added so far and no end mark. The function of `add(..., filter=f)` is `def f(info: own[tarfile.TarInfo]) -> tarfile.TarInfo \| None`. `filter=` of `extract` and `extractall` is `"data"`, `"tar"` or `"fully_trusted"`, and the default is the one of the Python that compiles, without its `DeprecationWarning`. `members=` takes a list of copies, `[copy.deepcopy(m) for m in tar if ...]`, which may be renamed first. `extractfile` gives `None` for a folder, so test it first. No sparse files, devices, `next()`, `replace()`, `errorlevel` or `format=` but `PAX_FORMAT`, and a name that is not UTF-8 raises `UnicodeDecodeError`. When root extracts, a symbolic link keeps root as its owner |
| `time` | a `struct_time` has its fields and `t[0]`, but no slice: write `tuple(t)[:6]`. No `timezone`, `tzname`, `altzone` or `daylight`: read `time.localtime().tm_gmtoff` and `tm_zone`. `strptime`, that of `datetime` too, takes the directives of CPython 3.11 and the digits `0` to `9`: a digit of another script raises `ValueError`. A directive given twice raises an `Exception` that is no `ValueError`, as the `re.error` of CPython is none, with a text of its own |
| `tomllib` | a date is given as its text. A number written with `0x`, `0o` or `0b` has 64 bits. `inf` and `nan` raise `TOMLDecodeError` |
| `traceback` | refused. Write `f"{type(e).__name__}: {e}"`, or read `e.__cause__`. `--fix --unsafe-fixes` writes that text for `print_exc()` and `format_exc()` in an `except` that names its classes, when the file uses nothing else of the module |
| `unicodedata` | the data of the Python that compiles the program. A default is a literal `None` or a value of the result's type, as `numeric(c, -1.0)`. An alias such as `LINE FEED` is found by `lookup` only when written as a literal. No `decomposition`, `ucd_3_2_0` or `UCD` |
| `urllib.parse` | takes `str`, not `bytes`, but `urlencode` also takes `bytes` as values. A result is an object with fields, and it is not unpacked. `errors` of `unquote` and `unquote_plus` is `strict`, `ignore` or `replace`. `quote_via` of `urlencode` is `quote` or `quote_plus`, without `doseq` |
| `urllib.robotparser` | `RobotFileParser` follows the rules of the Python that compiles the program: in newer releases, as 3.13.16 and 3.14.8, `*` and `$` in a path are patterns and the longest rule wins; in older ones, as 3.11 and 3.12, the first rule that fits wins. `mtime()` is an `int \| float`: write `float(rules.mtime())` to compute with it. In a file that is not UTF-8, a byte that cannot be read is kept as `%XX` where CPython keeps a surrogate. |
| `warnings` | `warn`, `simplefilter`, `filterwarnings`, `resetwarnings` and `catch_warnings` in a `with`. The category and the patterns are written out, and `stacklevel` is 1 or 2. A record has `message`, `filename` and `lineno`; its `category` is read as `w.category.__name__` or in `issubclass(w.category, C)`. Refused in an extension module |
| `webbrowser` | `open`, `open_new` and `open_new_tab` run the commands of `BROWSER`, then `open` or `xdg-open`. No `get` or `register` |
| `xml.etree.ElementTree` | see [below](#xmletreeelementtree) |
| `xml.sax.saxutils` | `escape`, `unescape` and `quoteattr` |
| `zipfile` | `ZIP_STORED` and `ZIP_DEFLATED` only, without passwords or `Path`. Close an archive that is written, or open it in a `with`. One written into a buffer stands in `with ZipFile(buffer, "w") as z:`, which fills the buffer at its end. Add a member with `write` or `writestr`, not `open(name, "w")`. A `ZipInfo` given to `writestr` is handed over |

### argparse

The parser is read when the program is compiled, so every option is known there. `args` has one typed field for each
destination, and a field without a default that is not required is `T | None`.

- A parser may be built by functions: one that ends in `return parser`, one that takes a parser or a group and adds to it, a
  loop over names written out, over parsers or over `subparsers.choices`, and `parents=[shared]`. A function defined inside
  the one that builds the parser may add to it too. The words of an option are literals, constants of the module,
  `__doc__`, `textwrap.dedent(...)` and f-strings of them, and `choices=` may be `sorted(SET)` or `list(DICT)` of a constant.
  A field of an option with `choices` is a `str`. It has the values of a `Literal[...]` as its type where the program needs that: where `args.style` is
  passed to a parameter `style: Literal["none", "brace"]` of a function or class of the program, returned as one or given to a variable
  annotated so, and all `choices` are among those values. This needs one option of that name, whose field nothing assigns. After
  `style = args.style` alone, `style` is a `str`; write `style: Literal["none", "brace"] = args.style`.
  A table of commands works, as `for name, spec in COMMANDS.items():` with `if spec["hidden"]: continue` in the loop and
  `add_argument("--size", **OPTIONS)`: the loop and the `if` run when the program is compiled, so they read constants and
  the arguments a function is called with.
- A parser may be passed to a function that takes `parser: argparse.ArgumentParser` and calls `error`, `print_help` or the
  like. `parse_args` in such a function needs every call to pass the same parser. A list, a dict or an object cannot keep one.
- `prog=`, `description=`, `epilog=`, `help=` and `version=` may be a call or another value that only the running program
  knows, and so may a default, as `default=os.environ.get("HOME_DIR", ".")`. Such a text is worked out when it is shown, and
  such a default when the command line is read. A text that reads a local variable needs its parser in the function that
  calls `parse_args()`.
- Help and usage are as wide as the terminal, or as `COLUMNS` says. `formatter_class=` is a formatter of `argparse`, a class
  that only joins some of them, or either with another layout, as
  `lambda prog: argparse.HelpFormatter(prog, max_help_position=40, width=100)`.
- `default=argparse.SUPPRESS` leaves the field out unless the option is given: `hasattr(args, "name")` and
  `getattr(args, "name", other)` tell, and `args.name` raises `AttributeError`. On an option that a subcommand repeats, it
  keeps the value of the main parser. An option whose value may itself be `None` is refused with it.
- `type=` is `int`, `float`, `str`, `Path` or a function of the program from a `str` to a value.
- `args: argparse.Namespace` is the type of `args` in a signature. `args, rest = parser.parse_known_args()` works too.
- After `if args.command == "add":` the fields that only `add` gives are known. `parser.set_defaults(func=add)` with
  `args.func(args)` or `args.func(client, args)` calls the function of the chosen command, and `hasattr(args, "func")` or `if args.func is None:` tells
  whether one was chosen. `getattr(args, "name", default)` reads a field that some commands lack. The name may be the
  variable of a loop over names written out, as `for name in ("a", "b"):`. A `setattr(args, name, value)` whose name
  is a variable is refused: write `args.NAME = value`.
- A function takes the namespace of one parser. A program with two parsers writes one function for each, or passes the values.
- An option may have another type in another command. It is read in the function of its command, in one that only gets the
  `args` of that command, or after a test of the command.
- A class that extends `ArgumentParser` may hold constants and its own `error(self, message)`, and `parser_class=` of
  `add_subparsers` takes it.
- `print(args)` also shows the fields of the commands that were not chosen, and `None` for one that `SUPPRESS` left out.
- Refused: `FileType`, `REMAINDER`, `parse_intermixed_args`, `vars(args)`, an action class of the program and the action
  `append_const`.

### asyncio

- `gather` gives a `list[T]`, or a tuple to unpack when the results have different types; a coroutine without a result gives
  `None` in it. It takes coroutines, and tasks that variables hold, as `await asyncio.gather(ann, bob)`, whose results stay
  readable with `ann.result()`.
- A `Queue` names its item type: `q: asyncio.Queue[int] = asyncio.Queue()`. An item is not `None`.
- `asyncio.run(f(...))` may stand in any function, and gives what `f` returns.
- `await process.communicate()` gives two `bytes`. Output that was not captured is `b""`, not `None`, as with `subprocess`.
- Standard input is read as a stream with `reader = asyncio.StreamReader()` and
  `await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)`. A file in its place raises
  `ValueError`, as in CPython. `connect_write_pipe` is refused: write to `sys.stdout` and flush it.
- A task is kept in a field, a list or a dict, and `await job.run` or `await self.tasks[i]` waits for it. `t.result()` and
  `t.exception()` read a task that has ended, and raise an `Exception` before that. A result that can change, such as a list,
  is given once.
- `async with asyncio.TaskGroup() as tg:` waits for the tasks of `tg.create_task(f(x))`, which takes no `name=` or
  `context=`. A function that takes the group writes `tg: own[asyncio.TaskGroup]`.
- `await changed.wait_for(lambda: len(jobs) == 0)` of a `Condition` takes a function that gives a `bool`.
- `async with asyncio.timeout(seconds) as limit:` gives an object whose `expired()` tells whether the time ran out. It has no
  `when` or `reschedule`. To read it in an `except`, make it before the `try`: `limit = asyncio.timeout(seconds)`.
- Refused: `to_thread` and `run_in_executor`, `wait`, `shield`, `as_completed`, `timeout_at`,
  `PriorityQueue`, and the results of `gather(return_exceptions=True)`, which hold values and exceptions. Write a `try` inside
  each task for the last one. As a statement, `await asyncio.gather(*tasks, return_exceptions=True)` waits for every task, also
  after one fails.

### re

- A pattern that is a literal or a constant is compiled with the program, and a bad one is a compile error. Any other
  text is compiled at each call, so write `p = re.compile(text)` once before a loop.
- `m.group(1)` is a `str` when the group is part of every match, and `str | None` otherwise. After
  `if m[1]:` or `if m[1] is not None:` of a match kept in a variable, `m[1]` is a `str` too. Where the compiler cannot see the
  pattern, every group but 0 is `str | None`, also after a test: keep the group in a variable and test that.
- For a pattern built at run time, `findall` raises `re.error` when there is more than one group, and `split` when a group
  took no part in a match, as `split` of a parameter `Pattern[bytes]` does. Loop over `finditer`.
- A `bytes` pattern works over `bytes` and is a literal or a constant. Its replacement is a `bytes` literal or a function.
- Refused: `re.L`, a back reference with `re.I`, `m.expand`, and `re.purge`.

### sqlite3

A column has no type in the program, so the variable that reads a row names it. A row read without one is an `Any`.

```python
import sqlite3


def main() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    with conn:
        conn.execute("INSERT INTO people (name) VALUES (?)", ("ann",))
    rows: list[tuple[int, str]] = conn.execute("SELECT id, name FROM people").fetchall()
    first: tuple[str] | None = conn.execute("SELECT name FROM people WHERE id = ?", (1,)).fetchone()
    print(rows, first)
    conn.close()


if __name__ == "__main__":
    main()
```

- `rows = cur.fetchall()` without a type is a `list[Any]`, and `cur.fetchone()` an `Any` that is `None` after the last row. Each
  row holds what `sqlite3` gives, `row[0]` or `name, score = row`, and a typed variable checks a column. A `bytes` column
  raises `sqlite3.DataError` there, as no JSON value is one: name the row, as `tuple[int, bytes]`.
- `for name, score in db.execute(...)` unpacks such a row, and a row of another length raises `ValueError`.
- A written row is a `tuple[int, str]`, a `tuple[str, ...]` or a `tuple[Any, ...]`. A column is an `int`, `float`, `str`,
  `bytes` or `Any`, with `| None` where it may be NULL.
- A parameter is an `int`, `float`, `bool`, `str`, `bytes` or `None`, or an `Any` that holds one: `params: list[Any] = [name, 3]`.
  An `Any` that holds a list or a dict raises `sqlite3.ProgrammingError`, as in CPython.
- `for row in cur` reads what is left, each row an `Any`.
- `executemany` of an `INSERT ... RETURNING` stores every row, as CPython 3.11 does. CPython from 3.12 on raises
  `sqlite3.InterfaceError` at the second one.
- `conn.row_factory = sqlite3.Row` works, and a program that names `sqlite3.Row` reads every row as one: `fetchone()` gives
  `sqlite3.Row | None`, which is tested for `None` before `row["name"]`. `row["name"]` and `row[0]` are an `Any`. `keys()`,
  `len(row)`, a loop over a row, `dict(row)` and `isinstance(row, sqlite3.Row)` work. In such a program no row is a typed
  tuple, so `sqlmodel` does not work beside it, and a `bytes` column raises `sqlite3.DataError`.
- `cur.description` is None before a `SELECT`, and then a tuple with one tuple for each column, whose first item is the name.
- Refused: another `row_factory`, `create_function`, and a
  parameter that is a `Decimal` or an enum (pass its text or `.value`).
- Read a cursor before `conn.close()`. An extension module cannot import `sqlite3`.

### SQLModel

- The database is a file: `create_engine("sqlite:///app.db")`. An in-memory one is refused.
- `session.add(hero)` writes the object as it is then, so an object that is changed is given to `session.add` after the change. A
  change that a `commit`, a `select` of the same table or, where the session is a parameter, the end of the function reaches
  first is refused.
  Every path counts: with `hero.name = name` and `changed = True` in one `if` and `session.add(hero)` in a later `if changed:`, one path
  leaves the change behind. Write `session.add(hero)` right after the change, and keep the flag for the `commit`.
  A loop may change the objects of a list and a later loop over the whole list, `for hero in heroes:`, add them.
- After `session.rollback()` SQLModel gives a changed object its stored values back, and typethon keeps the changed ones, so a
  read of it is refused until `session.refresh(hero)` or a new query. A function that calls `rollback` for its caller is not seen.
- `select` takes one table with `where`, `order_by`, `offset` and `limit`. Join conditions with `&` and `|`, each in
  parentheses, and write `col(Hero.age)` for a column that may be `None`.
  `col(Hero.id).in_(ids)` takes a list or a set, for a column of `int` or `str`; for another one the values are written out.
- A query may be built step by step: `query = select(Hero)`, then `query = query.where(...)` in an `if` or a loop, then
  `session.exec(query.limit(10))`. Such a name holds queries of one table only and is read by those calls alone.
- A column is an `int`, `str`, `float`, `bool` or `bytes`, and `Field(...)` may stand in `Annotated[...]`. A table or column named like a word of SQL, as `order`, is quoted
  as SQLAlchemy quotes it.
- `add` and `delete` run their SQL at once, so the key of a new object is set by `add`, where SQLAlchemy sets it at the
  next flush. What fails there, as a value of a unique column that is taken, is raised by the next `commit`, `flush`,
  `refresh`, `get` or `exec`, as SQLAlchemy raises it.
- Each `get` and each row of `exec` is an object of its own, also when two of them read the same row.
- As in SQLModel, neither limits, as `Field(ge=0)`, nor validators run where a table class is called or a row is read;
  `Hero.model_validate(...)` runs them. SQLModel also skips them for a table class that FastAPI reads from a request and in
  `Hero.model_validate_json`, so both are refused for a table class that has some: take a class without `table=True` and
  hand it to `Hero.model_validate`. A `field_validator` that takes `Any` is refused in a table class, as is `Hero(**data)`
  of one that has limits or validators.
- The keys of a row written as JSON, and the fields of one printed, stand in the order of the class. SQLAlchemy takes the order
  after `refresh` from a set, so CPython writes another one in each run.
- Refused: `Relationship`, joins, `group_by`, `sa_column`, `echo=True`, and `model_post_init` of a table.

### xml.etree.ElementTree

Each element is owned by its parent, and a tree by its variable. `find`, `iter`, `findall`, `root[0]` and `SubElement` lend an
element of the tree, which the program reads and changes in place.

```python
import xml.etree.ElementTree as ET


def main() -> None:
    root = ET.fromstring("<shop><item id='a'><price>3</price></item><item id='b'/></shop>")
    for item in root.findall("item"):
        item.set("price", item.findtext("price", "none"))
    note = ET.SubElement(root, "note", lang="en")
    note.text = "a < b"
    print([item.get("price", "") for item in root.iter("item")])
    print(ET.tostring(root, encoding="unicode"))


if __name__ == "__main__":
    main()
```

- `fromstring` and `XML` take a `str` or `bytes`, and `parse` and `write` a path as a `str` or an open file. `ET.parse(...)`
  gives a tree, `tree.getroot()` its element: hold the tree in a variable of its own first. Encodings are UTF-8, UTF-16,
  ASCII, Latin-1 and cp1252.
- `for item in root.iter(tag)` and `for item in root.findall(path)` work out the elements first, so one that the body adds is not
  visited, and one that the body took out with its parent raises `RuntimeError`. The items of a list that is kept, as
  `items = root.findall("item")`, are read only: change them in a `for` over the call.
- The element before `.iter(...)`, `.findall(...)` or `list(...)` is held by a variable or a field. After a `find`, which may give
  `None`, write `part = root.find("part")` and `assert part is not None` first.
- An element has one parent. To put it into a second one, write `other.append(copy.deepcopy(item))`. Two elements of one tree that
  are both still used cannot be held while the tree changes: fill the first one before adding the second.
- The tag of a `Comment` or a `ProcessingInstruction` is an empty text. `keys()` and `items()` give lists.
- An element is no key of a dict, so a table from each child to its parent is written as a loop over the parents.
- Refused: `iterparse`, `XMLParser`, `XMLPullParser`, `TreeBuilder`, `parser=`, `QName`, `XMLID`, `canonicalize`,
  `tostringlist`, and a document type with an `ATTLIST` or an entity that holds markup.

### HTTP clients

- `httpx`, `requests` and `urllib.request` work beside each other. An answer is read whole into memory, also with
  `stream=True` and `client.stream(...)`.
- `import httpx2` works as `httpx` does, with what its version 2.18.2 changed: `client.query(...)` and `httpx2.query(...)`,
  `r.iter_lines(max_line_length=...)`, which refuses a line of more than 1,048,576 characters, networks and ports in `NO_PROXY`,
  and the errors of a cut `gzip` body. A program imports `httpx` or `httpx2`, not both. Refused: `sse`, `websocket`, `Origin`,
  `FunctionAuth` and `NetRCAuth`. No client asks a server for `zstd` or `br`.
- `data: dict[str, int] = r.json()` checks the JSON. Without a type it is an `Any`.
- A session keeps `headers`, `cookies` and `params`, and a `requests` one also `auth`, `verify` and `max_redirects`:
  `session.headers.update({...})` and `session.auth = ("me", "secret")` hold for every later request.
- A `requests` answer has `history`, `links`, `is_redirect` and `is_permanent_redirect`. The answers inside `history` have an
  empty `history` of their own when more than one redirect was followed.
- A module such as `httpx` is no value: it is not kept in a variable, passed or returned.
- `auth=` takes a pair, a `BasicAuth` or `DigestAuth` of `httpx`, which also name the type of a parameter or field but not of an
  `isinstance` test, or an `HTTPBasicAuth`, `HTTPProxyAuth` or
  `HTTPDigestAuth` of `requests.auth`.
  A class of your own extends `requests.auth.AuthBase` with
  `def __call__(self, r: requests.PreparedRequest) -> requests.PreparedRequest`, which sets `r.headers[...]` and returns `r`, or extends
  `HTTPDigestAuth` and replaces `build_digest_header(self, method: str, url: str) -> str | None`. `session.auth = login` takes the
  object over, and `session.auth` reads back a pair only. Only the headers that `__call__` sets are sent, and `r.headers` shows no `Cookie`.
- `timeout=` takes a number, a pair in `requests` or an `httpx.Timeout`, and `data=` a dict, a text or `bytes`.
- `files=` of `requests` and `httpx` takes a dict or a list of pairs. Each file is `bytes`, a text, `open(path, "rb")`, a `BytesIO` or
  `(name, content)` with its type as an optional third part. A name of `None` sends no file name.
- `proxies=` and `session.proxies` of `requests`, `proxy=` of `httpx` and the variables `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` and `NO_PROXY`
  name an `http://` proxy. The proxy settings of macOS and Windows are not read.
- `urllib.request` has `urlopen` with `context=`, `urlretrieve` without `reporthook`, `Request`, `build_opener`, `install_opener`, `ProxyHandler`, `HTTPSHandler(context=...)`,
  `HTTPCookieProcessor()` and `HTTPRedirectHandler`. The answer is an `http.client.HTTPResponse`, read whole, in parts or by line, and
  an `HTTPError` is read and closed like one. The `reason` of a `URLError`
  is always a text, where CPython often holds the `OSError` itself, so ask what the text says and not `isinstance`, and its `repr` shows that text.
- A handler that refuses a redirect returns `None`, and its result is annotated all the same:
  `def redirect_request(self, req: Request, fp: HTTPResponse, code: int, msg: str, headers: HTTPMessage, newurl: str) -> Request | None`.
  It is the one method of a handler that a program overrides; `http_error_302`, `http_open` and the like are refused.
- `urlopen` opens `http` and `https` only: a `file:`, `ftp:` or `data:` URL raises `URLError`. The whole answer is read by `open`, so a
  timeout in the middle of a body is raised there and not by `read`.
- Certificates are checked unless the program says otherwise, with `verify=False` in `requests` and `httpx`, `session.verify = False`, or a
  context whose `check_hostname` and `verify_mode` are turned off in `httpx` and `urllib.request`. A file of certificates,
  as `verify="ca.pem"`, is refused: add it to those of the system, or name it in `REQUESTS_CA_BUNDLE` or `CURL_CA_BUNDLE`,
  which `requests` reads as in CPython, or in `SSL_CERT_FILE` for all of them.
- Refused: `httpx.Auth` with its `auth_flow`, a transport of `httpx`, `requests.adapters`, a `PreparedRequest` made by hand,
  `elapsed`, `ssl=` of `asyncio.open_connection`, a SOCKS or `https://` proxy, `http2` of `httpx`, and an
  `httpx.AsyncClient.stream`.
- The text of a failed connection in `requests` is its cause alone, without the `HTTPSConnectionPool(host=...)` around it.
- `except ValueError` catches the errors of `requests` that are also `ValueError`, as `JSONDecodeError` is.
- An extension module uses them too, and lets go of Python's lock while it waits, so threads send their requests side by side; see
  [Python modules](modules.md). TLS uses the OpenSSL of the system.

### Tokens and passwords

- `jwt` and `jose` sign with `HS256`, `HS384` and `HS512`. A literal algorithm of another kind is refused.
- A key is a `str`. A payload is a `dict[str, Any]`, and `exp`, `iat` and `nbf` are a `datetime` or an `int`. The payload keeps
  the `datetime`, also after `jose.jwt.encode`, which writes the seconds into the dict it is given in CPython.
- An option of `decode` that the library does not have is refused.
- `CryptContext` takes `schemes=["bcrypt"]`. `PasswordHash` is made with `recommended()` or with a tuple of hashers.

### FastAPI

A file with `app = FastAPI(...)` is a server: `typethon serve FILE`. Routes, dependencies and `/openapi.json` are worked
out when the program is compiled, so their options are literals or constants.

- A function may make the app, and is called once: `app = create_app(Store(), title="Shop")` at the top level, or
  `uvicorn.run(create_app(Store()))` as all that the guard does. Its lines are read as if they stood at that call, so its
  locals live as long as the program and the routes share them. It is a plain `def` that makes the app with
  `app = FastAPI(...)`, gives each local one value and ends with `return app`. An object that a route reads is taken as
  `store: own[Store]`, because the routes keep it. The rules of any function hold: an argument fits the type of its
  parameter, a parameter is read-only without `own`, and a module value that the function changes stands in `global`.
  Refused, each with its edit (`invalid-entry-point`): a second call, a call in a function that does something else too,
  `nonlocal`, a class in the body that reads its locals, a default that is worked out, and `factory=True` of `uvicorn.run`.
- A dependency is a function, a class, a method or an object with `__call__`, also one made in place, as `Depends(AtLeast(1))`,
  which is made once, when the program starts.
- `app.mount`, `app.include_router` and a route do not stand under an `if`, in a loop or in a `try`, as only the running
  program knows whether that part runs.
- A `def` handler runs on the event loop, so one that blocks holds up every request.
- `await request.json()` and `receive_json()` are read into a typed variable.
- A model, a date or a set in the content of `JSONResponse(...)`, in the `detail` of an `HTTPException` or in `send_json(...)` is
  an error, as FastAPI raises `TypeError` there: write `jsonable_encoder(...)` around it.
- A form model holds no `UploadFile` yet: the route takes the file and each field as parameters of its own.
- `app.state.x: T = v` gives the field its type. A literal, a display of literals of one type, an f-string, a call and
  an `or` that ends in one of them tell it too, as do `request.headers.get(k, "")`, `request.method` and
  `time.perf_counter()`. An empty value such as `[]` needs it written.
- A `FileResponse` is made in the route function. A `StreamingResponse` streams when the route returns it directly.
  With two returned `StreamingResponse`s inside one `try` or `with`, the chunks are made before the `finally` or the exit runs, and
  `content` is worked out before the other arguments, also when it is written after them.
- An `int` of a request outside 64 bits is a 422.
- The `input` of an error of a form field that was sent a file, and that field in `exc.body`, hold the `filename` and the
  `size` of the file alone.
- Refused: `Jinja2Templates` (answer with `HTMLResponse`), `run_in_threadpool`, middleware written as a plain ASGI
  class, a subclass of `Request`, `route_class=`, changing `app.openapi`, and `sse_starlette` (use
  `EventSourceResponse`).
- `response_model_include` and `response_model_exclude` are written as `include=` and `exclude=` of pydantic are, or as a
  module constant.
- `request.query_params` is a dict with the last value of each name. `request.query_params.multi_items()` and
  `request.query_params.getlist("tag")` give them all, written in one expression.

### pydantic

- A model takes its fields by keyword. A keyword that names no field is refused, unless the model has `extra="allow"`.
- The error of a bad positional argument of a `pydantic.dataclasses` class names the field, where pydantic gives its number.
- `model_dump()` of a model with a date, `Decimal`, `UUID`, set, tuple, `bytes` or enum field needs `mode="json"`, unless a `field_serializer` turns that field into another type.
- The keys of a dict in a model are texts, whole numbers, `bool`, enum members, dates, times, `timedelta`, `UUID`, `Decimal` or `Path`.
- `include=` and `exclude=` are literals: names, indexes of a list or tuple, or a dict of them, as
  `exclude={"boats": {0: {"name"}, "__all__": {"log"}}}`.
- `model_copy` needs `deep=True` when the model has a field that both copies would share.
- `model_validate_json` and the `validate_json` of a `TypeAdapter` take a `str` or `bytes`, as `Order.model_validate_json(body)`.
- A limit, as in `Count = Annotated[int, Field(gt=0)]`, works on a whole field of a model, also with `| None`, on a
  parameter of a route, on the items of a container, as `list[Count]` and `dict[Name, Count]`, and in a `TypeAdapter`. An
  item with a limit is an `int`, a `float` or a `str`, and a key beside one is a `str` or an `int`. On one member of a
  union, as the type argument of a generic model or in a class that is no model it is refused.
- `gt`, `ge`, `lt` and `le` of a `date` or `timedelta` field take a value of that type, as `Field(gt=timedelta(0))`, and those
  and `multiple_of` of a `Decimal` field also a `Decimal`. The value is made of literals, there or in a module constant.
  Fields of type `datetime` and `time` have no limits.
- `Field(discriminator="kind")` also works on the items of a container and in a `TypeAdapter`, as
  `Event = Annotated[Opened | Closed, Field(discriminator="kind")]` in `list[Event]`.
- A `TypeAdapter` is made at the top level. A plain class as a field needs `arbitrary_types_allowed=True`.
- A default that calls a function or a method, as `serial: int = take()`, is worked out once, when the class is made.
  Each object gets a copy of one that can change; for one that cannot be copied write `Field(default_factory=...)`.
- `Field(allow_inf_nan=False)` and `FiniteFloat` refuse `inf` and `nan`. `model_config` has no `allow_inf_nan`.
- Write `HttpUrl("...")` for a URL and `SecretStr(text)` for a secret held in a variable. A `str` is not taken for them.
  A `SecretStr` field takes `min_length` and `max_length`, and a route parameter may be one.
- `model_post_init(self: inout[Self], context: Any)` runs once the fields are checked, and `context` is always `None`.
- `BaseSettings` comes from `pydantic_settings`. `env_file` may be worked out, as `FOLDER / ".env"`, once when the class is made.
  Refused there: `_env_file=` in the call and `env_nested_delimiter`. A model that a call gives, as `Settings(db=Db(token=t))`, is
  read from its values, so one that has a secret, an alias or a check of its own is written `Settings(db={"token": t})`.
- `AwareDatetime` and `NaiveDatetime` are the type of a whole field or parameter, also with `| None`, not of the items of a
  list. A `datetime` read from JSON prints its zone as `datetime.timezone.utc`, where pydantic prints `TzInfo(0)`.
- `pydantic.v1` is refused, and `--fix --unsafe-fixes` writes the import from `pydantic`.
- Refused: `use_enum_values`, `strict`, `WrapValidator`, `WrapSerializer`, `InstanceOf`, `FilePath`,
  `Json`, and `model_validator` in the mode `wrap`.
- A `field_validator` in the mode `before`, or a `BeforeValidator`, whose parameter is `Any` gets the JSON value of the
  input, and what it returns, an `Any` or a typed value such as a `date`, is read as the type of the field. One that takes
  the type of the field gets the value already read, and one that takes any other type is an error that writes `Any`. A
  `before` `model_validator` takes `data: Any` or
  `data: dict[str, Any]`. A date, `Decimal` or other typed object given to such a field in a call is an error that writes
  its JSON value.
- The older names that pydantic 2 keeps are read as the new ones: `validator` with `pre`, `always`, `check_fields` and
  `allow_reuse`, `root_validator` with `pre=True` or `skip_on_failure=True`, `class Config:`, `dict`, `json`, `copy`,
  `parse_obj`, `parse_raw`, `construct`, `schema`, `__fields__` and `update_forward_refs`. CPython also prints a
  `DeprecationWarning` for them on stderr, which a compiled program does not. `values` of a `validator`, and of a
  `root_validator` that runs after the fields are read, is read one field at a time, as `values["name"]`.
- Refused with the edit: `each_item=True`, `from_orm`, `parse_file`, `schema_json`, and a setting of `Config` under a name
  that pydantic 2 warns about and ignores, as `orm_mode` for `from_attributes`.
- `.dict()` of a model with a date, set, tuple or enum field is an error that writes `model_dump(mode="json")`.
- A `float` field holds a `float`, also from its default: `price: float = 0` prints `0.0`. CPython prints `0`, because
  pydantic keeps a default as it is written. Write `price: float = 0.0` for the same output in both.
- A field with a default and the name of its type, as `date: date | None = None`, hides the type in the class. The error
  writes a second name before the class, `EntryDate = date`. Without a default, `date: date` is a field like any other.
