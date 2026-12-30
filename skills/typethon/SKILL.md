---
name: typethon
description: Write, check, fix, build and run typethon programs, which are Python files whose types and ownership are checked before they run and which compile to native code. Use when a task mentions typethon, when a project runs `typethon check`, `build`, `run` or `serve`, when code imports `inout`, `own` or `borrow` from `typethon`, when pyproject.toml has `[tool.typethon]`, or when an error looks like `error[borrow-conflict]`, `error[moved-value]` or `error[missing-annotation]`.
---

# typethon

typethon is Python whose types and ownership are checked before it runs. The first line of a function is its contract:
the compiler checks every call against what is written there, and works out the rest inside the body.

## The six rules

**1. Signatures and fields are typed.** Every parameter, result and field has a type. A local variable needs none,
except an empty `[]`, `{}` or `set()` that nothing in the function fills.

```text
def area(w: float, h: float) -> float: ...
self.items: dict[str, Item] = {}          # in __init__
```

**2. A parameter is read-only.** What a function does to it is written on the first line.

| the function | writes |
|---|---|
| changes what it is given | `xs: inout[list[int]]` |
| changes its object | `self: inout[Self]` |
| keeps what it is given, in a field, a container or a new object | `item: own[Item]` |
| returns a part of what it was given, or of a module value | `-> borrow[Item]`, `-> borrow[Item \| None]` |
| changes a module value: `N += 1`, `LOG.append(x)`, `D[k] = v` | `global LOG` as its first line; a caller of it writes nothing |
| lends a part of a module value that its caller changes | both: `global STOCK` and `-> borrow[Item]` |

**3. Each value has one owner, and is changed through one name at a time.** Handing a list, dict, set or object over
ends the use of the old name. To use both, write the copy. Numbers, texts and tuples of them are shared freely.

```text
rows = [xs.copy()]            # [xs] hands xs over
key = item.id
table[key] = item             # item is handed over
item = table[key]             # go on with the stored one
```

**4. A value of unknown shape exists only at the edge.** `Any` is a JSON value. Give each part a typed variable, or read
the text into a pydantic model, before you compute with it. `"" if x is None else data["n"]` is an `Any` too.

```text
data: Any = json.loads(text)
price: float = data["price"]  # checked when the program runs; a wrong type raises ValueError
```

**5. A rejection comes with its edit.** `help:` says what to write. `typethon check --fix` writes it where there is one
answer.

**6. A typethon file is a normal `.py` file.** `python app.py` must print what `typethon run app.py` prints. Python can
import a compiled module under the same name.

## A whole program

```python
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Self

from typethon import borrow, inout, own

SALES = 0


@dataclass
class Item:
    name: str
    price: float
    tags: list[str] = field(default_factory=list)


class Shop:
    def __init__(self, owner: str) -> None:
        self.owner: str = owner
        self.items: dict[str, Item] = {}

    def add(self: inout[Self], item: own[Item]) -> None:
        self.items[item.name] = item

    def find(self, name: str) -> borrow[Item | None]:
        return self.items.get(name)

    def total(self) -> float:
        return sum((item.price for item in self.items.values()), 0.0)


def tag_all(items: inout[list[Item]], tag: str) -> None:
    for item in items:
        item.tags.append(tag)


def sell(shop: Shop, name: str) -> float:
    global SALES
    found = shop.find(name)
    if found is None:
        raise KeyError(name)
    SALES += 1
    return found.price


def main() -> None:
    stock = [Item("pen", 1.5), Item("ink", 4.0)]
    tag_all(stock, "new")
    print(stock)
    shop = Shop("ann")
    shop.add(Item("cup", 2.5))
    shop.add(Item("bag", 9.0, ["blue"]))
    print(sell(shop, "cup"), shop.total())
    print(SALES)


if __name__ == "__main__":
    main()
```

- A program with `main` ends with one guard, whose statements may be any, as `sys.exit(main())` or `asyncio.run(main())`.
- A script without `main` runs its top-level statements and has no guard. A FastAPI file needs neither.
- Start with `from __future__ import annotations`, so an annotation may name a class defined later.

## The loop

1. Write the whole file with every type and contract. One check reports the errors of all functions.
2. `typethon check --format json app.py` prints a list, `[]` when the program is accepted.
3. `typethon check --fix app.py` rewrites the file, and the files of its project that it imports, with the safe fixes, names
   each one it changed and prints what is left. A file of another project is not changed. Read the diff
   (`git diff`) before you edit again.
4. Fix the rest by hand from `code`, `message`, `notes` and `fix`. `typethon explain CODE` shows the rule with a rejected
   and an accepted program.
5. `typethon check --fix --unsafe-fixes app.py` also applies edits that may change what CPython prints, most often a
   copy or `total = 0` to `total = 0.0`. Read each unsafe `fix` in the JSON first. It writes no copy where the program changes one
   and still reads the other; there the help names what changes it. A type it wrote may be too narrow: where the run then says `kept 1 test that has one answer`,
   read that test, as `isinstance(child, str)`, and correct the type before you run it again.
6. `typethon run app.py`, then `python app.py`, and compare the output.

A function shows its ownership errors only after its type errors are gone, and then one conflict at a time. So fix
every reported error before you check again, and look for the same mistake elsewhere in the function.

A `fix` has `applicability`: `safe` and `unsafe` carry `edits`; `display` is advice for you to carry out. `fix` is `null`
when there is none. Lines and columns count from 1 and `end` is exclusive.

## Commands

| command | effect |
|---|---|
| `typethon check FILE [--module] [--fix [--unsafe-fixes]] [--format json]` | report errors, build nothing |
| `typethon check FOLDER` | the same for the modules a project lists, or for every program in the folder and the files none of them imports |
| `typethon run FILE` | build in a temporary folder and run; takes no program arguments |
| `typethon build FILE [-o OUT] [--module]` | write the executable next to the source; with `--module`, an extension module and its `.pyi` |
| `typethon serve FILE [--host H] [--port 8000] [--reload]` | build and serve a FastAPI app |
| `typethon explain [CODE]` | explain a code, or list all |

To pass program arguments: `typethon build tool.py -o tool && ./tool input.txt`. Text errors go to stderr, JSON to stdout.
Exit code 0 is success, 1 a rejected program, 2 an unreadable file or bad command line. 101 is an uncaught exception
of the program (stderr has a traceback with the file, line and function of each call, as CPython prints it), or, with
`internal compiler error`, a compiler bug: write your last change
another way.

## Habit in Python -> what to write (most frequent first)

| habit | write |
|---|---|
| `def f(x, y=1):`, `self.n = 0` | `def f(x: str, y: int = 1) -> None:`, `self.n: int = 0` |
| change a container while a loop or a local still reads it | `for k in list(d):`, or copy the text or number you need into a local first |
| `u = users[0]; users.append(v); print(u.name)` | `name = users[0].name` before the change |
| `d.get(k) + 1`, `found.name` on `Item \| None` | bind it to a name and test `is not None` |
| `x: float = 1`, `sum(floats)` | `x: float = 1.0`, `sum(floats, 0.0)` |
| store a list or object and go on using the old name | read it back: `item = rows[-1]`, `item = self.last`, or store `xs.copy()` |
| `return [u for u in users if u.active]` of objects | `return copy.deepcopy([...])`, or return names or indices |
| `list(rows)`, `rows.copy()`, `a.extend(b)` with `b` used afterwards or a field, `[[0]] * 3` of lists or objects, and `a + b` that is stored, returned or handed over (`for x in a + b` needs nothing) | `copy.deepcopy(rows)`; append `copy.deepcopy(x)` of each in a loop; `[[0] for _ in range(3)]` |
| `x = 1`, later `x = "a"`; `xs = sorted(xs)` on a parameter | a new name for the new value; `check --fix` writes it |
| `DAYS = ("Mon", "Tue")` read as `DAYS[i]` | `DAYS: tuple[str, ...] = ("Mon", "Tue")`; in a class `ClassVar[tuple[str, ...]]`; `check --fix` writes it |
| `[1, "a"]`, `{"a": 1, "b": "x"}` | `xs: list[int \| str]`, a `@dataclass`, or `dict[str, Any]` for JSON |
| `for row in rows: row = [0]` | `for i in range(len(rows)): rows[i] = [0]` |
| `f = lambda x: x + 1` | a `def`, which `check --fix` writes, or `f: Callable[[int], int] = lambda x: x + 1` |
| `pairs = zip(a, b)`, `r = range(n)`, `ks = d.keys()` | `list(zip(a, b))`, `list(range(n))`, `list(d)` |
| `if obj:` for an object; a `match` that leaves values out | a test of a field or `is not None`; the missing case or `case _:` |
| `last: ParseError \| None`, then `last = e` in `except ParseError as e` | `last: Exception \| None`; `isinstance(last, ParseError)` reads its fields |
| `except:` | `except BaseException:`, which `check --fix` writes; `except Exception:` catches no exit or Ctrl-C |
| `print(obj)`, `a == b` on a plain class | `@dataclass`, or define `__repr__` and `__eq__` |

Use `.copy()` for a list, dict or set of numbers and texts, and `copy.deepcopy(x)` (`import copy`) for everything else.

## What never works

| in Python | in its place |
|---|---|
| `eval`, `exec`, `globals`, `vars`, `inspect.signature` | a `dict[str, Callable[...]]` of functions |
| `threading`, `queue`, `multiprocessing`, `asyncio.to_thread` | `asyncio.create_task`, `asyncio.Queue`; a file that uses only the locks of `threading` needs none, and `check --fix --unsafe-fixes` takes them out |
| `pickle`, `traceback`, a `socket` call in `async def` | `json`, `f"{type(e).__name__}: {e}"`, `asyncio.open_connection`; `check --fix --unsafe-fixes` writes the second for `print_exc()` and `format_exc()` in a handler |
| numpy, pandas, any package not in the references | lists and the standard library |
| shared nodes, parent pointers, `id(x)`, `x is y` of two objects | indices into one list, or an `int` or `str` key |
| `it = iter(xs)` kept in a variable | `next(iter(xs))` for the first item, `next((x for x in xs if ...), None)` for the first that fits, or an index |
| `MISSING = object()` as a mark | `class Mark(Enum): MISSING = "missing"`, `x: str \| Mark = Mark.MISSING`, `isinstance(x, Mark)`; or `None` |
| `object` as a type outside `__eq__` and `__exit__`, `cast`, `overload` | a union with `isinstance`, or a `TypeVar` |
| `namedtuple(...)`, `cached_property`, `__hash__` | `class P(NamedTuple)`, a field set in `__init__`, a tuple key |
| float or object as dict key or set item | `int`, `str`, `bool`, `bytes`, enum, `Decimal`, `UUID`, date, or a tuple or `T \| None` of them |
| `int` above 64 bits (raises `OverflowError`) | `% MOD` at each step, `Decimal`, or `float` |

## Read when the task needs it

- [reference/ownership.md](reference/ownership.md): contracts in full, copies, loops, closures, generators, `async`
- [reference/stdlib.md](reference/stdlib.md): the limits of each module
- [reference/web.md](reference/web.md): FastAPI, pydantic, SQLite in a server
- [reference/extension-modules.md](reference/extension-modules.md): modules that Python imports, and packaging
- [reference/errors.md](reference/errors.md): what to do for each error code
