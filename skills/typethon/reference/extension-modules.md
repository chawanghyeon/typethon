# Extension modules

A typethon file can be compiled into a module that Python imports under the same name.

```text
typethon check --module --format json fast.py
typethon build --module fast.py        # writes fast.<python tag>.so and fast.pyi next to the source
python -c "import fast; print(fast.__file__)"
```

- `typethon` must run under the Python that imports the module.
- `.py` and `.so` side by side: Python imports the `.so`. Build again after each change of the source.
- The file name is an ASCII identifier. The file needs no `main`, and a guard that is there does not run on import.
- Python sees every top-level function, class and constant of numbers, texts or tuples of them whose name does not start
  with `_`, or exactly those in `__all__`. A list, dict, set or object of the module stays inside: write a function that returns it.

```python
from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Tally:
    name: str
    count: int = 0

    def add(self: inout[Self], by: int) -> int:
        self.count += by
        return self.count


def total(xs: list[int]) -> int:
    n = 0
    for x in xs:
        n += x
    return n


def with_total(xs: list[int]) -> list[int]:
    ys = xs.copy()
    ys.append(total(xs))
    return ys


def reset(tally: inout[Tally]) -> None:
    tally.count = 0


def main() -> None:
    c = Tally("a")
    print(c.add(2), with_total([1, 2]))
    reset(c)
    print(c)


if __name__ == "__main__":
    main()
```

## What crosses

| crosses | does not cross (`invalid-export`) |
|---|---|
| `int` of 64 bits, `float`, `bool`, `str`, `bytes`, `bytearray`, `None` | enums: pass `member.value` |
| `list`, `dict`, `set`, `frozenset`, `tuple`, and `T \| None` and unions of what crosses | a `Callable` with `inout` or `own` as a result |
| `@dataclass` classes, classes with `__init__`, `NamedTuple` without methods | classes with subclasses, generic functions and classes, `TypedDict` |
| `Any`, copied: a `dict` with `str`, `int`, `bool` or `None` keys, a `list`, a `tuple`, a text, a number, a `bool` or `None` | a set or an object where `Any` stands: `TypeError` at the call |
| exceptions, raised, with their fields, properties and methods | async generators, an exception as a value |
| an `async def`, which Python awaits on its own event loop | an `async def` with `inout[...]` or `borrow[...]` |
| `Fraction`, `Decimal`, `UUID`, `date`, `time`, `datetime`, `timedelta`, `timezone`, `ZoneInfo`, as Python's own classes | a `datetime` for a `date`: pass `x.date()` |
| any Python callable, for a `Callable[[A], R]` parameter; a function of the module, as a result, a field or an argument | `async` callables |
| a generator, as an iterator with `close()` that keeps what it reads borrowed until it ends | a generator with `inout[list[T]]` |
| `*args: T` and `**kwargs: T`, and a default the module makes once, as `rate: Decimal = Decimal("0.2")` | positional-only parameters, a dataclass field whose default is made from anything but literals, a default built at each call such as a `default_factory` |
| special methods: `len(b)`, `b[k]`, `for x in b`, `a + b`, `a == b`, `with b` | abstract classes, classes that define `__del__` |
| | dataclasses with `eq=False`, `compare=False` or `repr=False` |

Give a function that takes something else a name that starts with `_`, or leave it out of `__all__`. Python calls a plain
function that calls it.

## Copies at the boundary

- A `list`, `dict`, `set` or tuple argument is copied at the call, and a result is a new Python object. So an exported
  function cannot take `inout[list[int]]`. Return the new list.
- An object of a class of the module is passed as itself. `inout[Tally]` changes it in place, and Python sees the change.
  An object inside a list or tuple is copied.
- Reading a field from Python gives a copy: `shelf.items.append(x)` in Python changes nothing in `shelf`. Give the class a
  method that changes it.
- The copy of a large list costs time. Pass it once and do the whole loop inside the module.
- An `own` argument is copied when Python passes it: Python keeps its object, and the docstring in the `.pyi` names each argument
  copied this way.
- Python cannot subclass a class of the module or add attributes to it.

```text
error[invalid-export]: `grow` cannot be called from Python: `xs` is inout list[int]; only a class instance passes as inout, as Python sees it change, for now
```

## Callbacks

- A parameter `f: Callable[[int], int]` takes any Python callable, and `f: Callable[[int], int] | None = None` makes it optional.
  Write `own[Callable[[int], int]]` to keep it in a field.
- A result of another type raises `TypeError`, as in `result of double() must be int, not str`.
- An exception the callable raises reaches the caller as it is. `except ValueError` inside the module may catch it.
- A callable that calls the module again and changes an object or module value the running call uses gets `RuntimeError`.

## Inside a module

- A function changes a module value it names in `global`, as in a program. A call that Python makes from inside another
  call, such as from `sys.stdout.write`, raises `RuntimeError` when one of them changes a value the other uses.
- Not available: `input`, `sys.stdin`, `sys.stderr`, `sys.argv`, `sqlite3`, `socket.setdefaulttimeout`,
  `sys.stdout.encoding`. `requests`, `httpx` and `urllib.request` work; a function Python calls returns the text or the numbers, not the
  `Response`.
- `random`, `logging` and `decimal` contexts keep their own state: `random.seed` in Python does not seed the module.
- An exception reaches Python as its own class. An argument of a wrong type raises `TypeError`, and an `int` above 64 bits
  `OverflowError`. `sys.exit` raises `SystemExit`.

## Calling a PyPI package

A module, not an executable, may call an installed package that typethon does not have, such as numpy or yaml.

```python
import numpy as np


def mean_of_squares(xs: list[float]) -> float:
    return float(np.square(np.array(xs.copy())).mean())
```

- What a package gives has no name: go on in the same expression, or give the result a type, as `rows: list[int] = pkg.rows()`.
  A variable, field or parameter that would hold a package's object is refused (`package-object`); keep that part in a
  Python file.
- `typethon check --fix` writes the type of a result where the package declares it in its stubs or with `py.typed`. A written
  type that these contradict is an error.
- The result must be exactly the written type: write `float(...)` around a `numpy.float64`, `int(...)` around a `bool`.
- `name: str = pkg.find(k) or "nobody"` takes the default where the package gives any false value, and `pkg.find(k) and "yes"` the second
  value after any true one. Only the value that comes out must be of the written type.
- A list or dict given is handed over: pass `xs.copy()` to go on using it. One taken is a copy: write `.copy()` before changing it.
- `pkg.options.width = 80` and `pkg.table["key"] = value` store into an object of a package; `+=` and `del` do not.
- `except pkg.Error as e` gives the fields and methods of its class, as `code: int = e.code`.
- A package may call a function of the module back, which reads and changes module values. One that the calling statement still uses,
  as the list of a `for` loop, raises `RuntimeError: Already borrowed`: loop over a `.copy()`. A text, a number or a tuple of them that
  was read before the call keeps its old value, as in CPython.
- Give a package a function by its name, as `signal.connect(on_save)`: it sees the signature and docstring of the source, may keep the
  function and may call it from another thread. Write a `def`, not a lambda with parameters; a `Callable` parameter that is handed on needs `own[...]`.
- `@click.command()`, `@app.command()` of typer and `@mcp.tool()` stand on a `def` at the top level of the module; `app = typer.Typer()`
  and `LEVELS = click.Choice([...])` may be named there when a decorator uses them. Write `name: Annotated[str, typer.Option("--name")] = "x"`,
  not `name: str = typer.Option("x", "--name")` (`check --fix --unsafe-fixes` does it). A `ctx: click.Context` parameter and a method
  under such a decorator are refused; an `async def` works.
- `n: int = await client.count()` and `async with pkg.connect():` work in an `async def`. `gather`, `create_task` and `wait_for` take a call of the
  module's own `async def`: write one that awaits the package.
- `with pkg.manager():` and builtins such as `len` and `list` work. `*xs` and `**d` as arguments do not.

## Packaging

```text
[build-system]
requires = ["typethon>=0.1"]
build-backend = "typethon.backend"

[tool.typethon]
modules = ["src/myproj/fast.py"]
```

- `uv build` writes a wheel with the compiled module and its `.pyi` beside `fast.py`, and an sdist with the source.
- Another typethon program imports an installed package made this way, as `from myproj.fast import total`: it is compiled with that source,
  so `inout`, `own` and `borrow` are checked. In a module such an import stays inside unless `__all__` names it.
- `uv sync` or `pip install -e .` compiles each listed module beside its source.
- `[project]` takes every standard key but `dynamic`: write the `version` out.
- A listed module may import other files of its package. They are compiled into it, so two listed modules that import
  one file each have their own classes from it.
- Keep the `.so` and `.pyi` files out of version control.
