# Calling installed Python packages

Stage 4 of [rust-compiler.md](rust-compiler.md). An extension module written in typethon calls packages that are installed for the
Python that imports it. This page shows what a user writes, what happens, and why it was decided so. The table at the end says
what works today.

## What a user sees

### 1. A module calls numpy

```python
import numpy as np


def mean(xs: own[list[float]]) -> float:
    return np.array(xs).mean()
```

Before: `error[unresolved-import]: typethon has no module `numpy`. After: `mean([1.0, 2.0, 6.0])` gives `3.0`. `np.array(xs)` is
an object of numpy, `.mean()` is called on it, and its answer is checked to be a `float` because the signature says so.

### 2. A value is checked where it gets a type

```python
n: int = np.array([1.5]).sum()
```

After: `TypeError: expected int, got numpy.float64`. CPython stores the float without a word. An object of a package has no
type that typethon knows, so the one check is at the annotation, the result or the parameter that gives it one. Until then it
may be used as in Python: `np.array([1, 2]) + 1`, `a[0]`, `for x in a`, `if a:`, `print(a)`, `f"{a}"`.

### 3. A list that is given away

```python
xs = [3, 1, 2]
random.shuffle(xs)
print(xs)
```

After: an error at `print(xs)`, because `xs` was moved into the call. typethon's list is not Python's list, so the package gets a new
one, and a change that it makes would be lost without a word. To give a copy, write `xs.copy()`. To get the changed list back, keep
the object of Python: `given = pkg.make_list()`.

### 4. An error of a package

```python
try:
    np.zeros(3).reshape(2)
except ValueError as e:
    print(e)
```

After: the handler runs, as in CPython. An exception that no handler takes leaves the module as the same Python object.

### 5. A package that calls back

```python
ITEMS: list[int] = [1]


def add(n: int) -> None:
    global ITEMS
    ITEMS.append(n)


def show() -> None:
    for x in ITEMS:
        pkg.notify(x)
```

After: an error at the loop. `pkg.notify` runs Python code, which may call `add`, and the list would move while the loop reads it. The
help says to copy what the loop needs of `ITEMS` into a local first, as `for x in ITEMS.copy()` does.

### 6. A program cannot do this

`typethon build app.py` of a file that imports `numpy` stays an error, and it names `--module`, because a program has no Python in it.

## How it works

**An import is a module value.** `import numpy as np` becomes an assignment to `np` where the import stands, so the order files load in,
the error for a name read too early and the rules for module values hold for it without a line of their own. `syntax` writes the
assignment, as it writes other forms of one meaning one way. PyO3 does the same by hand with `py.import("numpy")`.

**The object is a class of `library/`.** `library/builtins/packages.py` holds one counted reference to a Python object, as
`Bound<PyAny>` of PyO3 does. Its copy counts up and its end counts down. Operators, `len`, `in`, loops and printing are its special
methods, so they take the paths that every class takes. What no class has, an attribute of any name and a call, is in one file of
the checker, `check/src/expr/packages.rs`.

**Conversions are written for each type**, as for `Any`: generic functions of `library/` walk a list or a dict, and the checker writes
the step for its item. A value of a package is not first read into an `Any`, because a tuple, a set or another object of a package
inside a list would be lost.

**Python code may call back.** Any call that runs Python code, `print` among them, counts for the borrow checker as a call of every function that the
module offers. Then the rules that exist reject what is unsafe: a borrow of a module value across a call that may change it, and a test of one
that may be stale. PyO3 finds this while the program runs, with a flag per object, and panics. Here the compiler sees every function that Python can
reach, so it costs nothing at run time and the error comes with its edit. It covers threads too: another thread runs only while
Python code runs, because the module holds the lock of Python (the GIL) everywhere else.

**An object of Python ends at the next crossing.** When the module lets its last reference go, the object is put in a queue, and the next call of
Python empties it. Its `__del__` may run any Python code, and a module can lose a value in the middle of a change. So a `__del__` may print later
than under CPython.

**An error keeps its object.** An exception of Python becomes the nearest exception that typethon knows, and the Python object stays beside
it. `except ValueError` works by the class, and the object itself leaves the module.

**Only stable functions of CPython are called**, declared by hand in `sys/src/python.rs`, so no package is needed.
`PyObject_Vectorcall` takes the arguments of a call as they lie in memory, without a tuple or a dict.

## Decided without asking

- The compiler does not look whether a package is installed. The machine that compiles may not be the one that imports. A missing
  package gives Python's own `ModuleNotFoundError` at the import.
- A module of Python's standard library that typethon does not have yet, as `time` or `random`, is called in the same way. Stage 5
  replaces these one by one, and the programs stay as they are.
- `except BaseException` and `except Exception` keep their meaning: a `KeyboardInterrupt` of Python passes through `except Exception`.

## What a module gives Python

**A class is a Python type whose objects hold the typethon value.** A parameter that only reads lends it for the call, `inout` lends it alone, and a
second use meanwhile raises `RuntimeError`, as `PyRefMut` of PyO3 does. `own` copies, because Python may keep its name. A result that the function
owns moves into a new object. A part of another object that is read from Python is a copy, and changing that copy raises `TypeError`, where a silent
change of the copy would be lost. Subclasses and abstract classes of the module are subclasses in Python too.

**A generator and an `async def` are objects that own their frame.** The same frame that a program uses is stepped by `send`, `throw` and `close`.

**In a module, `asyncio` is Python's own.** `library/asyncio.module.py` is a thin layer over it, where a program uses the event loop of
`library/asyncio.py`. A module that brought a second loop could not await an object of a package, and Python could not await the module. Every wait
goes through one function, `package_awaited`.

**A function that a package is given keeps its signature.** It is wrapped in a small `def` with the written parameters, defaults and docstring, because
click, typer and mcp read them.

## What works today

Measured on 2027-01-02 against CPython 3.11 on macOS: each row is compared with the output of CPython by a test of `tests/new/module`.

| what | test |
|---|---|
| numbers, texts, `bytes`, `None`, lists, tuples, dicts, sets and frozensets, both ways | `containers`, `bytes_cross` |
| objects of packages: attributes, calls, operators, loops, `with`, `getattr`, `setattr` | `package_objects`, `package_fields`, `numpy_calls` |
| `Any` | `any_crosses` |
| exceptions, their `args`, cause and groups, both ways | `errors_cross`, `package_errors` |
| classes, subclasses, enums, named tuples | `objects`, `families_cross`, `records_enums` |
| functions as values, both ways, and decorators of packages | `functions_cross`, `callbacks`, `decorators` |
| generators | `iterators_cross` |
| `async def`, `await` of a package, tasks, locks, queues | `coroutines_...`, `tasks_started` |
| click and typer; `tests/packages/mcp_tools.py` for mcp printed the same by hand and has no test here | `commands`, `typed_commands` |

Not there yet:

- `inspect.signature` and `__doc__` of a function that Python imports from the module. A function given to a package has both.
- An `Any`, a list field and a dict field reach Python as copies, so a change there does not come back.
- A function value or nested function that is given twice is a new Python object each time, and is named `function`.
- A cycle between an object of the module and Python is not collected.
- Python cannot subclass a class of the module, pickle it or read `vars` of it. It can subclass its exceptions.
- Not given to Python: async generators, generic classes, classes with a mixin or `__del__`, and module values that are lists or dicts.
- `pathlib.Path`, `re.Pattern`, `datetime` and the like as types of a signature need stage 5.
- A `float` parameter given an `int` holds a float; a parameter of a `NamedTuple` refuses a plain tuple.

Crossing costs more than in CPython, because a value is checked and converted each time: reading an int field takes 103 ns against 14, a method call
134 against 43, a new object of two fields 246 against 102, and a step of a generator about three times as long. A module gains when the work is inside it.
