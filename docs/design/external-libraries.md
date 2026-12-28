# External libraries

How a typethon program can use a library that typethon does not hold itself: a package from PyPI or a C library. This is a proposal.
Nothing of it is in the compiler. It was measured on 2026-12-26 at commit `1aca3236`, on an Apple M3 Pro with CPython 3.11.17, with
throwaway prototypes. Every number was measured or counted; what nobody ran is marked "not run".

## 1. Recommendation

**Let a compiled module call the package itself, check each value where it enters, and leave the package's objects on the side of Python.**
The program is started by the Python the user already has. Below this is way E; it was added to the four ways that were asked for.

One principle decides the open points since 2026-12-27: inside typethon there are only typethon values, a value from outside is checked where it
enters, and the six rules get no exception. An array or a connection is no typethon value: two names may hold it and any call may change it. So a
package's object gets no name in a typethon program. It may stand between two calls of one expression, whose result has a written type:

```python
import numpy as np


def mean_of_squares(xs: own[list[float]]) -> float:
    return float(np.square(np.array(xs)).mean())
```

An object that lives longer, such as a connection, stays in a Python file, which hands the module a function that takes and gives typethon
values. That is way D, and it works today. The prototype allowed such names, so the counts and examples below that keep one, as `a = np.array(xs)`,
show more than this recommendation; how many of the 557 programs do without such names was not counted.

Why:

- E and B are the only ways in which checked typethon code can call packages that hold C, and B needs all of E first.
- A call with a number or a short text costs about what it costs CPython: 26 to 32 ns, and 4 to 11 more for a lookup that the
  prototype skips, against 37 to 41. Loops in the program run compiled. A list is copied: 1,000 floats take 3 to 6 µs.
- `pip` installs, updates and removes the packages. typethon ships none of them.
- mypyc shows that a compiled module can import any library and check the numbers and texts that come back ([M1, M9](#10-sources)). It keeps
  Python's own lists and does not check a package's class, so the copies and class checks proposed here are not proven by it.

Four things speak against expecting too much from it:

- **At most 557 of the 1,941 programs that need a package can do without handing code over or `await`.** The others give the package a function, a decorated
  function or a class, or await it. `@click.command()` and `@mcp.tool()` are the common cases. They are steps 14 to 17.
- **The simple version prints other output than CPython.** Ten such cases were found by running them. Section 7 lists them with the
  remedy, and steps 1 to 12 close them before anything is documented as supported. One difference stays open.
- **A module refuses today what a program may do**: `sqlite3`, `atexit`, `warnings` and `contextvars`. Step 11 is about this. typethon's own HTTP
  clients and `asyncio.run` work in a module since 2026-12-27.
- **The output is a module and not a native executable.** A program without outside packages stays a native executable as today.

The mixture and its order:

1. **First, whatever is chosen: repair today's border.** Seven faults of the compiler were found on the way (section 8). They are repaired.
2. **E for calls whose arguments and results are typethon values**, in the steps of section 9.
3. **B, an application folder that holds Python**, later and only for tools that must run without Python. It is the same border. An
   existing packer, PyInstaller, made such a folder from the prototype's module without code of ours.
4. **D stays as it is, and is the way for objects of a package.** Python hands in a `Callable`, whose result must have exactly the
   written type. It works today for all three examples.
5. **C, declared C functions, not now.** Only 23 programs lack nothing but a C library (14 of them pyyaml's), and a correct declaration does not
   stop a call that makes C read past a text.
6. **A, compiling a package's source, not at all.** None of 29 packages could be used, even after `--fix`.

Way 0, writing a library again inside typethon as today, stays right for a few: `mcp` alone stands in 522 of the programs.

## 2. What programs need

Two groups were counted.

- **The 424 programs already gathered** for the concept work. 272 import no package. The rest use pydantic (73), requests (60),
  fastapi (58), httpx (30), uvicorn (10), websockets (5), dotenv (5), typing_extensions (3), pydantic_settings (2), starlette (2) and
  sqlmodel, idna, jwt and orjson (1 each). typethon has nearly all of these, because having them was the condition for being chosen.
- **The programs left out then because of a library.** Their names were recorded: 11,197 projects of PyPI. The remaining filters of
  that sample (a pure wheel under 120 KB, 200 to 2,000 lines, something to run, no window or terminal toolkit) leave **1,964
  programs**. 23 of them need nothing typethon lacks today, so **1,941 need an outside package**. They name 1,581 different ones.

"Programs" counts the 1,964 by what they import. "Required by" counts all 11,197 by what they declare. "Only called" counts the
programs that neither hand the package a function or class nor await it, found by following names inside one file.

| package | programs | only called | required by | made of | its dependencies that hold C or Rust | types |
|---|---|---|---|---|---|---|
| mcp | 522 | 45 | 1,125 | pure | pydantic-core, rpds-py | py.typed |
| click | 227 | 3 | 809 | pure | | py.typed |
| rich | 161 | 155 | 623 | pure | | py.typed |
| pyyaml | 159 | 151 | 919 | C | | stubs |
| numpy | 144 | 132 | 842 | C | | py.typed |
| fastmcp | 128 | 25 | 404 | pure | pydantic-core | none in the wheel read |
| pandas | 110 | 91 | 666 | C | numpy | stubs |
| beautifulsoup4 | 104 | 95 | 530 | pure | | py.typed |
| aiohttp | 104 | 24 | 975 | C, a pure wheel exists | multidict, yarl, others | py.typed |
| typer | 91 | 2 | 391 | pure | pydantic-core | py.typed |
| pillow | 66 | 60 | 544 | C | | py.typed |
| loguru | 64 | 61 | 287 | pure | | py.typed |
| flask | 60 | 13 | 290 | pure | markupsafe | py.typed |
| tqdm | 59 | 50 | 316 | pure | | stubs |
| nonebot2 | 58 | 9 | 807 | pure | pydantic-core, yarl, others | py.typed |
| urllib3 | 41 | 39 | 406 | pure | | py.typed |
| openai | 40 | 34 | 247 | pure | pydantic-core, jiter | py.typed |
| boto3 | 38 | 36 | 245 | pure | | stubs |
| jinja2 | 36 | 33 | 352 | pure | markupsafe | py.typed |
| cryptography | 32 | 32 | 388 | Rust | cffi | py.typed |
| psycopg2, psycopg, asyncpg | 12, 10, 5 | | | C, pure over `ctypes`, C | | stubs, py.typed, stubs |
| tabulate | 10 | | | pure | | stubs |

typethon already has requests (446 programs), pydantic (416), httpx (351), dotenv (225), uvicorn (120) and fastapi (98). The latest
numpy needs Python 3.12; its row was read from 2.4.6, which 3.11 gets.

Of the 150 packages required most, 116 are pure Python and 34 hold C or Rust; 95 carry `py.typed`, 40 have stubs only and 15 have
neither. By what they declare, taken with everything that requires in turn, 1,517 of the 1,964 programs need something in C
or Rust, 343 need pure packages only, 101 declare nothing typethon lacks, and 3 could not be told. A package with both a C and a pure wheel, as aiohttp, counts as C here.

What the 1,941 programs do with their packages decides more than which packages they are. Each row adds one ability to those above it:

| the program may | programs served at most |
|---|---|
| call a function or method | 131 |
| read an attribute, catch its exceptions, index, iterate | 405 |
| use `with` and operators | 557 |
| pass a function as a callback | 630 |
| decorate a function of its own | 1,234 |
| await | 1,642 |
| extend a class of the package | 1,941 |

These are upper bounds: a program may still be refused for another reason.

## 3. The ways compared

| | A. compile the source | B. executable with CPython | C. declared C functions | D. module, Python calls the package | E. module calls the package |
|---|---|---|---|---|---|
| programs it can serve, at most | 343 need pure packages only; none was made to work | as E | 23 lack only a C library; 237 use one, by a list of such libraries made by hand | none as a typethon program: the part that uses packages stays Python | 557 without handing code over or `await`, 1,234 with functions handed over, 1,642 with `await` |
| the compiler guarantees | everything, as for own code | types and ownership of the program's own code; the type of each value that enters a typed name, with its items. The class of a package's object is proposed, the prototype accepts any | the same for callers; that the declared types convert to those in the header | types of the module; each result of a callable | as B |
| it cannot guarantee | | what the package does with an object it keeps; that a type is right before the line runs | who frees, how long a pointer lives, that a length fits | the Python side at all | as B |
| one call, int to int | as own code | 27 ns | 1.1 ns | 26 ns | 26 ns |
| shipping | one executable | a folder of 38 MB, 59 MB with numpy, one per system and processor | the C library on the user's machine, its headers where it is built | a wheel | a wheel that names the package in `Requires-Dist` |
| written for the prototype | nothing | E and a launcher of 29 lines | 223 lines | nothing | 251 lines |
| what a product still needs | a typed fork of each package | E, a build mode, signing, one build per system | out-parameters, nullable results, kept pointers, error forms, a second word list beside typethon's types | a page of documentation | section 9 |

Way 0 for comparison: writing the best 1, 5, 10, 20 or 40 packages again inside typethon serves 209, 322, 401, 484 or 621 of the 1,964, the
23 of today included. Each next package was the one that completes the most programs. The first is mcp.

## 4. The three examples, before and after

**numpy.** Before, CPython:

```text
def mean_of_squares(xs):
    a = np.array(xs)
    return np.square(a).mean()
```

**PostgreSQL.** Before, CPython with psycopg:

```text
def heroes(conn, age):
    cur = conn.execute("select id, name, age from hero where age is null or age > %s order by id", [age])
    return cur.fetchall()
```

**tabulate.** Before, CPython:

```text
def table(rows):
    return tabulate(rows, headers=["name", "count"], tablefmt="github")
```

### A. Compile the source

None of the three works. numpy is C. psycopg without its C part loads libpq through `ctypes`, which typethon refuses. tabulate, copied
beside the program, gives 221 errors and still 95 after `--fix --unsafe-fixes`. Of 29 pure packages tried, 27 are refused at the bare
`import`, one crashes the compiler, and `packaging` passes the import and is refused at `packaging.version`. idna gives 19 errors, then 11; six 91, then 70;
platformdirs 3, then 76, because later stages see what the first fixes let through. The packages are not only untyped. They import `ctypes`, read package data and pick helpers while loading.

### B and E. Call the package

The source is the same for both. The prototype ran all three with the output of CPython.

```text
def mean_of_squares(xs: own[list[float]]) -> float:
    a = np.array(xs)
    return float(np.square(a).mean())


def heroes(conn: psycopg.Connection, age: int) -> list[tuple[int, str, int | None]]:
    cur = conn.execute("select id, name, age from hero where age is null or age > %s order by id", [age])
    rows: list[tuple[int, str, int | None]] = cur.fetchall()
    return rows


def table(rows: own[list[tuple[str, int]]]) -> str:
    text: str = tabulate(rows, headers=["name", "count"], tablefmt="github")
    return text
```

A result without a type, such as `a` or `cur`, is an object of Python: its methods can be called, and `float()`, `int()` and `str()`
convert it. A result with a type such as `int` or `list[...]` is checked and copied. That a `psycopg.Connection` is one is proposed;
the prototype accepts any object there. The `own` stands for the proposal of section 5; the prototype ran without it.

### C. Declare the C functions

numpy does not work: its arrays are objects of CPython, so there is no library to call without it ([B14](#10-sources)). tabulate does
not work: it holds no C. PostgreSQL works and prints what the psycopg version prints:

```text
pq = Library("pq", header="libpq-fe.h")


@pq.handle("PGresult", free="PQclear")
class Result: ...


@pq.function
def PQexec(conn: inout[Connection], command: str) -> Result: ...


@pq.function
def PQgetvalue(res: Result, row: int, column: int) -> str: ...


def heroes(conn: inout[Connection], age: int) -> list[tuple[int, str, int | None]]:
    r = run(conn, f"select id, name, age from hero where age is null or age > {age} order by id")
    rows: list[tuple[int, str, int | None]] = []
    for i in range(PQntuples(r)):
        years = None if PQgetisnull(r, i, 2) else int(PQgetvalue(r, i, 2))
        rows.append((int(PQgetvalue(r, i, 0)), PQgetvalue(r, i, 1), years))
    return rows
```

`run` is a function of the program that calls `PQexec` and raises when its status says so.

Eight functions and two handles were declared. The values stand inside the SQL text, because `PQexecParams` takes arrays, which the
form cannot say.

### D. Python hands the function in

All three work with today's compiler and print what CPython prints.

```python
from collections.abc import Callable


def mean_of_squares(xs: list[float], square: Callable[[list[float]], list[float]]) -> float:
    ys = square(xs)
    return sum(ys, 0.0) / len(ys)


def heroes(query: Callable[[str, int], list[tuple[int, str, int | None]]], age: int) -> list[str]:
    rows = query("select id, name, age from hero where age is null or age > %s order by id", age)
    return [f"{id} {name} {years}" for id, name, years in rows]


def table(rows: list[tuple[str, int]], tabulate: Callable[[list[tuple[str, int]], list[str]], str]) -> str:
    return tabulate(rows, ["name", "count"])
```

The Python file beside it holds the import, the connection and one adapter per call, `lambda xs: np.square(xs).tolist()`, which nothing checks.

## 5. The syntax, and the errors

The proposal adds no new word. What is new is that a package's name may stand where a type stands.

| written | meaning |
|---|---|
| `import numpy as np` | the installed package, but not for a name typethon has, as requests (question 5); loaded when the module loads, in the order of the file |
| `np.zeros(3).sum()` | an object of Python inside one expression; its methods, attributes, items and operators give objects again |
| `a = np.zeros(3)` | refused: the object would get a name |
| `n: int = pkg.count()` | checked to be exactly an `int`, then an ordinary value |
| `rows: list[tuple[int, str]] = psycopg.connect(dsn).execute(q).fetchall()` | every item checked, then copied |
| `def f(conn: psycopg.Connection) -> None:` | refused, for the same reason |
| `np.array(xs)` | hands `xs` over; `np.array(xs.copy())` keeps it |
| `except psycopg.Error as e:` | compared with the real class |

The stubs of a package are read to find a wrong annotation early and to write a missing one in `--fix`. They are never trusted: the
check at run time decides. TypeScript trusts its declarations and checks nothing at run time ([T2, T4, T6](#10-sources)); mypyc checks what it
can unbox and lets a package's own class pass ([M9, M11](#10-sources)); Codon asks for exactly an int, bool, text or list,
but takes a float from anything that converts ([X7](#10-sources)).

Wrong uses. "Now" is what the prototype printed; "proposed" was not built.

| written | error | edit |
|---|---|---|
| `r: int = np.array(xs).sum()`, which gives a `numpy.int64` | now, at run time: `TypeError: result of 'sum' must be int, not numpy.int64`. CPython prints 6 | proposed, added to the message: `int(np.array(xs).sum())` |
| `x: float = yaml.safe_load("2")` | now: none, and the program prints 2.0 where CPython prints 2. Proposed: `must be float, not int` | `float(...)` |
| `np.random.shuffle(xs)`, then `print(xs)` | now, with one line of the prototype changed: `error[moved-value]: xs is used after it was moved` | written by `--fix --unsafe-fixes`: `np.random.shuffle(xs.copy())`. Then both print the unshuffled list |
| `np.array(xs)` of a parameter `xs: list[float]` | now, with the same change: `error[readonly-parameter]: this keeps xs, which the caller only lends` | written by `--fix`: `own[list[float]]` |
| `print(np.zeros(3).sum() + 1)` | the prototype: `error[unsupported-operator]`. Since step 9: none, because an operator gives an object again | |
| `def twice(a) -> float:` | now: `error[missing-annotation]`, with the edit `: PythonObject` | proposed: a parameter cannot hold an object of a package: do this in a Python file, and take the numbers |
| `except psycopg.Error as e:` | now: `error[invalid-raise]`, naming an internal name | proposed: accepted |
| `import numpy` in a native executable | today: `error[unresolved-import]: typethon has no module numpy` | proposed: `build --module`, with the line that starts it |

## 6. The six rules

No rule changes, because a package's object gets no name.

| rule | what follows from it |
|---|---|
| 2, read-only parameters | nothing in a package tells which method changes its object, so no parameter of a typethon function takes one |
| 3, one owner | a package may keep or change the list it is given, so giving it is handing over, as with `own`; this turned a silent loss into a compile error with an edit |
| 4, unknown shapes at the edge | a result has a written type and is checked exactly; an object between two calls of one expression never becomes a value of the program |
| 6, same output as CPython | a list taken from a package is a copy, as every list that enters a module is; a later change by the package shows under CPython only (section 7) |

The first version of this proposal added a sentence to rules 2, 3, 4 and 6 so that a program could hold such objects as shared handles. That would let
two names see each other's changes and a method change its object without `inout`, which is what the rules exist to exclude.

**Places affected.**

- Programs: of the 2,878 Python files of `tests/run`, `tests/ui` and `tests/web` none uses an installed package that typethon lacks. The few unknown
  imports belong to tests of the import error.
- Exact types: the results of callables that Python hands in are exact since 2026-12-27; arguments are not, as `docs/reference/modules.md` documents.

For C two more would be needed: a mark for files that may call raw C functions, as Rust's `unsafe extern` ([R4](#10-sources)), and a word for
"this result needs that argument alive".

## 7. Measurements and refutations

One agent per way tried to refute it from the source. The points that decide something were then run.

### Cost

| one call, ns | CPython | B | E | D | C |
|---|---|---|---|---|---|
| own function, `n + 1` | 37 | 1.9 | 1.9 | | |
| int to int | 41 | 27 | 26 | 26 | 1.1 |
| short text to text | 37 | 30 | 32 | 30 | 6.9 |
| method of an object | 35 | 25 | 25 | | 2.2 |
| take a list of 1,000 floats | 42 | 3,270 | 3,270 | 3,280 | |
| give a list of 1,000 floats | 53 | 5,670 | 5,700 | 5,610 | |

A call from Python into a module, which D always pays, takes 45 ns. The C declarations run under CPython through `ctypes` and take
335 ns for the int. The prototype keeps the function it found; looking it up in the package at each call, which correct behaviour
needs, adds 4 to 11 ns. Releasing the lock of Python and asking for signals are not in these times. A list crosses as a copy, so a program that works on single items of a large array should take it out once.

| whole program | CPython | E | C |
|---|---|---|---|
| loop over 1,000,000 floats of an array | 25 ms | 2.0 ms, and 10 to 14 ms to take them out | |
| 100,000 rows of PostgreSQL into typed tuples | 38 to 54 ms | 32 to 40 ms | 26 to 38 ms |

| | start, ms | size |
|---|---|---|
| native hello | 10.3 | 35 KB |
| Python, hello | 22.0; 19.5 without `site` | |
| B, hello | 21.3 | 38 MB |
| B with numpy | 58.0 | 59 MB, 78 MB with compiled bytecode, which this time needs |
| Python with numpy | 57.9 | |
| E module | not measured | 58 to 113 KB |
| C with libpq | | 70 KB, and libpq |

Each start includes 9.7 ms of the sandbox. In a second run PyInstaller's folder with numpy (30 MB) started in 69.6 ms and B's in 52.7 ms.

### Memory

AddressSanitizer and UBSan found nothing in B with numpy, psycopg, refused values and exceptions, and nothing in the correct C program. 200,000 calls in E grew
the heap by at most 7 blocks. No library threads, cycles or child processes were in these runs. Two faults were found elsewhere:

- `PQfinish(conn: Connection)` declared without `own` compiles and frees twice. Written correctly with `own`, the compiled program is right and
  the CPython run of the prototype crashes, because `ctypes` never learns of it.
- Reading a `list[Fraction]` whose items run Python code that shortens the list ended the process. It was today's border (section 8), and raises `RuntimeError` now.

### Same output as CPython

Run and different, in E unless named:

| program | CPython | compiled | remedy |
|---|---|---|---|
| `np.random.shuffle(xs)` | shuffled | unshuffled | giving hands over (section 5) |
| `d: dict[str, int] = pkg.table(); d["a"] = 5`, then ask the package again | 5 | 0 | a list or dict from a package cannot be changed before it is copied, as for an item of an `Any` |
| `s: str = markupsafe.escape("a"); print(s + "<b>")` | `a&lt;b&gt;` | `a<b>` | exact types |
| `x: float = yaml.safe_load("2")` | 2 | 2.0 | exact types |
| `b: int = pkg.flag()` that gives `True` | True | 1 | exact types |
| a thread of a package counts while the program sleeps | counts | stands still | done: a module releases the lock of Python around calls that wait |
| the package calls back into the module | works | `RuntimeError: Already borrowed` | done: a module value is lent out during a call of a package, unless the statement uses a list, dict, set or object of it |
| `except IndexError` around numpy's `AxisError`, which is a `ValueError` and an `IndexError` | caught | not caught | compare with the real class |
| a package that prints while loading | first | at the first call | load where the `import` stands |
| `random.seed(1)`, then a package draws a number | always the same number | another one | refuse or forward, module by module |
| B: `print("café")` | café | `UnicodeEncodeError` | start Python with its normal settings |
| B: Ctrl-C in a loop | stops | still running after 3 s | done for a module: a loop asks Python for signals |
| C: `crc32` and `sqrtf` declared with `int` and `float` | -390611389 and 0.0 | 3904355907 and 1.414, the right ones | one compiled wrapper for both sides |
| C: `write(1, "hi", 5000)` | prints 5,000 bytes, nearly all of them other memory | hands C the same text and length; printed nothing | none in the declaration: it is right and the call is wrong |

One difference stays open: when the package changes its own list after the program took it, CPython's name sees the change and the
copy does not. No check can see that. Question 4 asks what to do about it.

### Handing functions to a package

A function of a compiled module is a builtin to Python, so it has no annotations and takes no attributes. click fails on it. mcp accepts it and describes
the parameter `count: int` as a "string", without a word. A Python `def` with the same signature and docstring, which only calls the compiled
function, worked with click, typer and mcp, and costs 88 ns a call instead of 70. The compiler has to write that shell; the prototype's was written by hand.

### Found by reading, not run

- B: a package that starts a child process through `multiprocessing` starts the program again, without end. It was not run on purpose.
- B: other people's macOS needs every library in the folder signed. There is no Linux launcher.
- E: a wheel fits one minor version of Python and one system. The build cannot see the package or its stubs unless they are build requirements.
- E: an object that holds something which holds it is never freed.
- C: a result that needs its parent alive, a pointer that C keeps, and a callback from a thread of C cannot be declared.
- C: 6 of the 30 SQLite functions typethon calls today cannot be declared, among them the two that open a database and prepare a statement.
- C: a library installed outside the default folders is not found, and an update does not rebuild the module.
- A: a compiled package is a second copy, so its exceptions are not those of the installed one. Licences have to be shipped with it.

## 8. Faults of the compiler found on the way

All were run on the compiler of 2026-12-26, and all are repaired since.

| fault | now |
|---|---|
| a list, dict or set that Python code changed while the module read it ended the process | `RuntimeError` |
| a text of the system that is not UTF-8 became a `str` unchecked | `UnicodeDecodeError` |
| a callable that changed the list it was given had no effect: `mod.run(list.sort)` | `RuntimeError` that names the edit |
| `try: from numpy import sqrt` with `except ImportError:` took the handler, though numpy was installed | a compile error |
| `localcontext()` in one thread changed the precision in another | each thread has its own context |
| a `numpy.float64` that a callable returned became a plain float | `TypeError` that names the edit |
| the check of `python_multipart` ended inside the compiler | errors of the program |

## 9. Steps

Each is small enough to show as before → after. Each ends with `scripts/check --quick` and the checks named. The parts of the
prototype are read for them, not merged.

Steps 1 to 10 and 12 to 14 are built, in `libraries/python_packages/`, `resolve/packages.py`, `typeck/open_steps.py` and `runtime/core/packages.h`. The rows
with psycopg were not run, as they need a server.

| step | what works after it | checks that must pass |
|---|---|---|
| 0 | done: the seven faults of section 8 | |
| 1 | `import pkg` in a module: loaded where it stands; which package a name means | the load order row; an unknown package is an error at the import; `import requests` stays typethon's own |
| 2 | calls with numbers, texts and tuples, and methods of an object within one expression; a name for such an object is refused, with the edit that moves it into a Python file | the same file as module and under CPython, with a small package in `tests/` |
| 3 | exact types of results | the `Markup`, `True`, `safe_load` and `numpy.float64` rows |
| 4 | lists, dicts and objects given | `moved-value` and `readonly-parameter` cases with their `.fixed` |
| 5 | lists and dicts taken | changing one that was not copied is refused, with its edit |
| 6 | a variable, field or parameter that would hold an object of a package is refused | the error with its edit |
| 7 | `except pkg.Error` | `AxisError` and `psycopg.errors.UniqueViolation` |
| 8 | attributes, items and loops | the three examples of section 4 |
| 9 | `with` and operators | a transaction of psycopg; arithmetic on arrays |
| 10 | done: stubs read: a wrong annotation found by `check`, a missing one written by `--fix` | a `.err` and `.fixed` for each; a package without stubs still works |
| 11 | a program started by Python: arguments, input, `sys.stderr`, and `sqlite3`, `atexit`, `warnings` and `contextvars` or a reason for each refusal; random, logging and decimal state shared or refused | the `random.seed` row; each name once |
| 12 | done: threads of packages, Ctrl-C, calls back into the module | the thread, borrow and signal rows; the cost of signals in loops with `bench/run.py`. **From here E is documented** |
| 13 | done: `asyncio.run` in a module | |
| 14 | done: functions handed over as callbacks, through the written shell | a call from a second thread; an exception that passes through the package |
| 15 | done: decorators of a package | click, typer and mcp give the same help text and schema as under CPython |
| 16 | `await` on a package, on Python's own event loop | the same order of output as CPython with an async package; cancellation |
| 17 | classes that extend a class of a package | designed after step 15; it needs another object layout |
| 18 | B, a folder that holds Python, made by an existing packer first | macOS and an Ubuntu container without Python; `café`, Ctrl-C, a child process |

A prototype exists for the calls and methods of step 2 and for the copies of steps 4 and 5; the check of step 4 is one changed line, and
that of step 3 was tried for callables. The other steps have none beyond the shell of section 7, so their size is not known. The wheel needs no step of its own: the
build backend already writes the `dependencies` of a project into the wheel.

## 10. Sources

Read at fixed versions. 326 claims were checked against the pages a second time; the 6 that failed are not used here.

- Rust: a declaration of a C function is the author's promise, the compiler cannot check it, and calling is `unsafe` unless marked
  `safe`. R4 [Reference, external blocks](https://github.com/rust-lang/reference/blob/3989fe91f1a601b51684a582ad17b2503f221787/src/items/external-blocks.md),
  [Nomicon, FFI](https://github.com/rust-lang/nomicon/blob/b0bb569883a3e65ab19d4f1adf1b8dbc1629d0a6/src/ffi.md).
- bindgen writes declarations from the header, all unsafe, with raw pointers; it cannot tell a pointer to free from one that is
  lent. [Generated libpq bindings](https://github.com/sgrif/pq-sys/blob/v0.7.10/src/bindings_linux.rs),
  [code generation](https://github.com/rust-lang/rust-bindgen/blob/v0.73.2/bindgen/codegen/mod.rs). cxx includes the header and asserts each signature:
  [extern "C++"](https://github.com/dtolnay/cxx/blob/1.0.206/book/src/extern-c++.md).
- PyO3: `extract` checks and converts where it is called, and a token proves that the lock of Python is held.
  [Conversions](https://github.com/PyO3/pyo3/blob/v0.30.1/guide/src/conversions/tables.md),
  [the token](https://github.com/PyO3/pyo3/blob/v0.30.1/src/marker.rs).
- mypyc: M1 [any library may be imported](https://github.com/python/mypy/blob/v2.5.0/mypyc/doc/introduction.rst);
  M9 [the type of a stub is checked at run time](https://github.com/python/mypy/blob/v2.5.0/mypyc/doc/differences_from_python.rst);
  M11 [a class from outside is not checked](https://github.com/python/mypy/blob/v2.5.0/mypyc/doc/using_type_annotations.rst).
- Cython: the user writes each C declaration again and the C compiler sees the real header; ownership has no form.
  [External C code](https://raw.githubusercontent.com/cython/cython/3.3.2/docs/src/userguide/external_C_code.rst),
  [wrapping a library](https://raw.githubusercontent.com/cython/cython/3.3.2/docs/src/tutorial/clibraries.rst).
- Mojo: Python values are one unchecked type and conversion is explicit; the interpreter is found at run time and not shipped; C signatures are not checked.
  [Python from Mojo](https://mojolang.org/docs/manual/python/python-from-mojo.md), [types](https://mojolang.org/docs/manual/python/types.md).
- TypeScript: T2 [the declaration is believed](https://github.com/microsoft/TypeScript-Website/blob/0f42ac73308b35e5d595f1a6d8c593e59be05054/packages/documentation/copy/en/modules-reference/Theory.md);
  T4 [types are erased](https://github.com/microsoft/TypeScript/wiki/FAQ);
  T6 [a wrong assertion raises nothing](https://github.com/microsoft/TypeScript-Website/blob/0f42ac73308b35e5d595f1a6d8c593e59be05054/packages/documentation/copy/en/handbook-v2/Everyday%20Types.md).
- Python stubs: [distributing type information](https://github.com/python/typing/blob/8e4590e7487134ef2bc017906eb4afee26ae3602/docs/spec/distributing.rst).
- Codon: [a converted list is a copy](https://github.com/exaloop/codon/blob/v0.20.9/docs/integrations/python/python-from-codon.md);
  X7 is `_ensure_type` in `python.codon` of its standard library.
- numpy: B14, an array starts with the header of a Python object.
  [ndarraytypes.h](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/include/numpy/ndarraytypes.h).
  PostgreSQL: [libpq](https://www.postgresql.org/docs/19/libpq.html). CPython: [embedding](https://docs.python.org/3/c-api/init_config.html).

## 11. Questions to decide

1. **May a typethon program that uses a package such as numpy need an installed Python to run?** The package is then installed with
   `pip`, and programs without packages stay executables. The other choice is a folder of about 60 MB per program that holds Python.
   Recommended: yes, and the folder later.
2. **An array, a table or a database connection of a package can be changed by any call and through any name. Should a typethon program be unable to keep
   one in a variable, and use it only inside one expression, as `float(np.square(np.array(xs)).mean())`?** What lives longer stays in a Python file, which
   hands the module a function. The other choice is to allow the variable and to write into the rules that typethon does not track such objects.
   Recommended: yes, keep them out, because the six rules then need no exception.
3. **When a package gives a `numpy.float64` where the program wrote `float`, or `True` where it wrote `int`, should the program stop and name
   the edit, `float(...)` or `int(...)`?** If it goes on, it can print something else than under CPython. The results of
   callables that Python hands in are checked this way already. Recommended: stop.
4. **A list that is given to or taken from a package is copied. Is it right that the program must write the copy when it goes on using a list
   it gave, as `np.array(xs.copy())`, and that a list it took is only documented as a copy?** `--fix` writes the first. For the second, a later change by
   the package stays invisible; the stricter choice is to demand `list(...)` around every list taken. Recommended: yes to both.
5. **When requests is installed, should `import requests` in a compiled module go on meaning typethon's own?** It works in a module now, and its errors are
   those of the installed package. The other choice is the installed one, which has every feature, but then the same line means two things in a module
   and in a native program. Recommended: typethon's own.
6. **Should functions with a package's decorator, as `@click.command()` and `@mcp.tool()`, and `await` follow after plain calls?** Without them at
   most 557 of 1,941 programs are served, with them 1,642. They are the larger and less certain half of the work. Recommended: yes, but decide
   again when plain calls work.
