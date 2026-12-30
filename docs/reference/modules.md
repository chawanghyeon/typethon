# Python modules

`typethon build --module NAME.py` writes `NAME` plus the running interpreter's extension suffix, such as
`NAME.cpython-311-darwin.so`, which that interpreter imports as `import NAME`. `NAME` is an ASCII identifier and not a
keyword, as Cargo limits a crate name to ASCII; `my-mod.py` is refused with `my_mod` suggested, because a non-ASCII
name needs the multi-phase initialization of PEP 489 and other names cannot be imported. Every top-level function and class whose
name does not start with `_` is visible from Python, unless the module sets `__all__`, as PEP 8 declares a public API.
So is a constant of numbers, texts, `bytes`, or tuples and frozensets of them, as `VERSION = "1.0"`; a list, a dict, a set, an object
and a value that a function changes through `global` are not, so write a function that returns what the caller needs;
a class the compiler adds for a library, such as the pattern of `re`, is never visible. With `__all__`, exactly the functions, classes and constants it lists are visible, so helpers taking types Python cannot pass yet stay inside;
a generic function listed there is rejected, as it has a copy only for the types the module calls it with. The
file needs no `main` or guard; a guard that is there does not run on import, as in CPython. A module-level list, dict, set or object is built when the module is imported, in the module's order, and an initializer that raises makes the `import` raise that exception; one process holds the module once, so a second import gives the same module and an import in another interpreter of the process raises `ImportError`; a function that names it in `global` changes it, as in a program, and it lives until the interpreter exits. Python does not see it as an attribute of the module. A class constant is read from the class, as `Item.LIMIT`, and from an object; one that the program changes, as `Counter.made += 1`, only from an object, as `Counter().made`; one that is a list, a dict, a set or an object is not an attribute at all, so give it to Python with a method. A `Flag` reaches Python as a class with its members, as `Need.PLUG`, and is neither an `enum.Flag` nor a list of them. A nested class stands beside its outer class, as `mod.Options` for `Reader.Options`, and a second name of a class or function, as `Late = Error`, is not an attribute of the module. The docstring of the file, of a function, a method, a property, a class and an exception is its `__doc__`. Each module value that a function changes counts its borrows as an object does: a call made while another call of the module runs, as from `sys.stdout.write`, raises `RuntimeError` when one of the two changes a value the other uses. Every program in
`tests/run`, `examples` and `bench` builds as a module with `__all__ = ["main"]`, and its `main()` prints there what it
prints as a program. A module function takes and returns `int`, `float`, `bool`, `str`, `bytes`, classes, and lists, dicts,
sets, tuples and optionals of them, and may return `None`. A list, dict, tuple or optional argument is copied into a typethon value, as PyO3 extracts a `Vec` or a
`HashMap`, so the function never shares a Python object; a result is a new `list`, `dict` in insertion order,
`tuple`, or `None` for an empty optional. A `set` of `int`, `bool` or tuples of them crosses slot for slot in both directions,
reading and writing CPython's `PySetObject` table with its deleted slots and `pop` finger, so the set iterates in
the same order on both sides, up to CPython 3.14; from 3.15 on and on a free-threaded one, whose tables typethon does not know, it is rebuilt item by item; a `set` holding `str` is rebuilt item by item. A `frozenset` crosses the same way, as a
`frozenset` object, and a `frozenset` parameter rejects a `set` as a `set` parameter rejects a `frozenset`. A `list` parameter takes a `list`, a `tuple`
parameter a `tuple` of its length, a `dict` parameter a `dict` and a `set` parameter a `set`, as mypyc checks them. An argument
of another type raises `TypeError` naming where the wrong value is, as typeguard does, as in
`shout() argument 's' must be str, not int` or `total() argument 'xs' item 1 must be int, not str`; an `int` passed
for a `float` becomes a `float` by its value, without calling a subclass's `__float__`, and an `int` outside 64 bits raises `OverflowError`. A key or item that a subclass makes hash or compare unlike its type raises `TypeError` instead of losing an entry, as in `width() argument 'd' key 3 must be int, not int equal to another key` or `size() argument 's' item 1 must be int, not Odd with its own __hash__`. An `Any` takes a dict in the same way. A `defaultdict` or a `Counter` given for a `dict[K, V]` is read as a plain `dict`, so `d[key]` of a missing key raises `KeyError`; write `d.get(key, 0)`. An `int` of more than 4300 digits in an `Any` raises `ValueError`, as its text does in CPython. An object of a subclass is taken as the type it extends, so a `Stamp(datetime)` given for a `datetime` comes back as a plain `datetime`. A `PureWindowsPath` is not taken for a `PurePath`. A subclass of `UUID`, `Fraction` or `Path` may run Python code while it is read. When that code changes the size of the list or dict being read, the call raises `RuntimeError` with the message a `for` over it has, `list changed size during iteration` or `dictionary changed size during iteration`. A `Fraction` that is not in lowest terms and a `Path` whose text is not one a `Path` has, as `a//b`, which only changed private fields or a subclass give, raise `TypeError`. A panic unwinds to the module function Python called and raises the
exception CPython raises there, such as `ValueError` for `int("abc")`, `ZeroDivisionError` for `1 // 0`,
`IndexError` for `xs[5]` or `KeyError` for a missing key, as code compiled by mypyc raises what the interpreted code
raises; the module keeps working after it. Recursion that would run past the last quarter of the thread's stack, or
its last 256 KiB, raises `RecursionError` before the frame starts, as CPython compares the stack address with a
soft limit (`c_stack_soft_limit`), so the interpreter keeps the stack it needs to handle the exception; copying, comparing or printing a chain of objects
that deep raises it too, and so does an `Any` that nests deeper than `sys.getrecursionlimit()` when it is given to Python. A list, dict or string that cannot grow raises `MemoryError`, while any other allocation the
system refuses still ends the Python process. An `int` result outside 64 bits raises
`OverflowError` where CPython would give a larger integer. A `KeyError` carries the missing key itself, as CPython's
`dict` does, so `e.args[0]` is the key, a tuple key included, and the traceback of a program shows its `repr`; a key that stays inside the module,
as a member of an enum, arrives as a text that shows it. An exception of Python or of a library, as `json.JSONDecodeError` or
`subprocess.CalledProcessError`, arrives as an object of that very class with the `args` and fields CPython gives it, and `except` in the
module catches it by the same class. A `raise` reaches Python as the
exception it names, with the message as its only argument or with none, and each exception class of the module is a
Python exception type of that module built on its base, as PyO3's `create_exception!` makes one, so
`except ValueError` catches a `ParseError` and `mod.ParseError` names it. Its `__cause__`, `__context__`,
`__suppress_context__` and notes arrive with it, so a traceback in Python shows the whole chain. An exception class with fields arrives with
its fields, properties, public methods, text and `args`, and Python builds one with `mod.ParseError(...)` and subclasses it; a
method reads the fields from the Python object at each call. A Python class of two exceptions of the module is caught as each. One that never
sets a field passes through the module as the same object, and `except ParseError` raises the `AttributeError` for the field. The module itself shows an object of such a Python subclass as its own class would, without the
`__str__` and `__repr__` of the subclass. What the module adds to an exception that came from Python, a note, a
cause or a context, stands on that object, and an `ExceptionGroup` is split by its own `derive`. An exception class whose name Python cannot reach brings
the fields that cross. An exception with a field that stays inside the module is caught again with that field when it comes back through a
callable; one that Python made itself, which has no such field, raises `TypeError` there. A `bytes` argument takes a `bytes` and
copies it, and a `bytes` result is a new `bytes`.

An `inout` parameter may be a class or a `list`, `dict` or `set` whose items never change: numbers, texts, `bytes`, and tuples
and optionals of them. The module works on its copy and, when the function returns or raises, writes what changed into the
same Python object, so the caller sees each change made before a `raise`, a dict keeps the place of each key as CPython does, and a
loop of the caller over it goes on or raises `dictionary changed size during iteration`. An item that did not change stays the same object, also when the function moved it to another place of the list, and also one of a subclass, as a `str` with its own `__eq__`; the module itself reads it as its plain value. One
that did is a new object of the declared type, so `True` in a `list[int]` comes back as `1`. Code that runs during the call, such as
`sys.stdout.write`, still sees the old items, which are released once every argument is written back. Where such code changes the object too, neither change can be kept for the other,
so the call writes nothing and raises `RuntimeError`, as in `Python code changed grow() argument 'xs' during the call, which changes it too; change
it before or after the call`. A list of lists or of
objects is a compile error, because writing it back would put copies in place of the lists the caller holds; return the
new value, or take a class that holds it. One object given twice to a call that changes it, also inside another argument, raises `RuntimeError`, as in
`merge() argument 'rows' item 1 is the same list as 'xs', which merge() changes; pass a copy for one of them`. An `OrderedDict`
raises `TypeError`, as it keeps an order of its own beside the dict's.

`Decimal`, `Fraction`, `UUID`, `Path`, `date`, `time`, `datetime`, `timedelta`, `timezone`, `tzinfo` and `ZoneInfo` cross as Python's own
classes in both directions, alone, in a field and inside a list, dict, tuple or optional. A `datetime` takes a `timezone` or a
`ZoneInfo` of the system's zone files, a `time` a `timezone` without a name; any other zone raises `TypeError`, as in
`later() argument 'at' must be datetime, not datetime.datetime whose tzinfo is neither a timezone nor a ZoneInfo of the system's zone files`;
a `ZoneInfo.from_file` is refused, as its key names other data.
A `date` parameter rejects a `datetime`, as its hours would be lost. A `Path` parameter rejects a `str` and a `str` one a
`Path`, and `str | Path` takes both. A result or a field of type `str | Path` reaches Python as a `Path`, also where it holds a
text, so a function that gives a text back has `-> str`, as `return str(p)`.

No other class of a library crosses, as `re.Pattern`, `logging.Logger`, `difflib.Match`, `HttpUrl` or an address of `ipaddress`:
Python would get an object that is not one of the class it knows, and could reach the fields the library keeps to itself. Take
and return the text, as `str(address)`, and build the object inside the module; for an element of `xml.etree.ElementTree`, take
the document as a `str` or `bytes` and return `ET.tostring(root)`. A class of the module may extend a class of a library. Python
sees the fields the library documents, and `copy.copy` or `pickle.dumps` of the object raises `TypeError` where the library
keeps others. One with a method that takes a library's object, as `format(self, record: logging.LogRecord)` of a
`logging.Formatter`, is for the module alone: name it `_Shouting`.

A `Callable[[A], R]` parameter takes any Python callable, also as `| None`, in a list or dict, as `*fs: Callable[...]`, and as `own[...]` to keep it in
a field. Each call converts the arguments as results are converted, so a list or an object of the module arrives as a
copy. A change of that copy would not reach the module, so it raises `RuntimeError`: at the line that sets a field of an object, as the
module lends it while the callable runs, and for a list, dict, set or `bytearray` when the callable returns, as in `list.sort() changed what the
module gave it, which is a copy; return the changed value instead`. In the same way a list, dict or set that the caller passed to be read
must not change while the module reads its copy: a function that calls a callable raises `Python code changed each() argument 'xs' during the call,
which reads a copy of it; change it before or after the call`, and a generator raises it when it ends. What comes back must have
exactly the type written in the `Callable`, as its class is of code the module did not write: a `bool` for an `int`, an `int` for a `float` and
an object of a subclass raise `result of double() must be int, not bool; write int(...) around it, or change the type in the Callable`. An exception the callable raises unwinds the module and
reaches the caller as the same object with its traceback. `except ValueError` in the module catches it when its class is a
`ValueError`, also beside other classes, and an exception class of the module catches its own; `KeyboardInterrupt` and other classes that
are not an `Exception` are caught by `except BaseException`. `{e!r}` shows what `repr` of the object shows, and `e.filename` is a text. A list, dict or object that comes back is copied, as an argument is, so a later change of it in Python does not reach the module. While the callable runs, the module values and objects the call uses keep their borrows, so
a callable that calls the module and changes one of them gets `RuntimeError`. The module holds one reference to a callable it keeps
and releases it with the field. An object or a generator that keeps a callable takes part in Python's cycle collector, so one
whose callable leads back to it is freed when nothing else refers to it: a generator is closed first and runs its `finally`, and
then the callable of each object is replaced by `None`. A callable that two values of the module share, as a copy of an object
holds it, is left to its counts. Two fields are equal when they hold the same object, the
same method of one object, or the same builtin method of one. An `==` that the class of a callable defines is not called. A function of the
module that Python is given, as a result, in a field or as an argument of a callable, is a Python function with the signature,
defaults, annotations and docstring of the source, so `inspect.signature` and `typing.get_type_hints` answer as for the `.py` file.
Its signature may name a private class, alias or constant, which does not become an attribute of the module. One that needs what only
the module has, as a private function or a list that the module changes, is `invalid-export`.
The same function is the same object each time, and a function that reads variables of the one around it keeps them until Python
lets go of it. One that changes such a variable gets `RuntimeError: Already borrowed` when it is called again while it runs. A bound
method, a class or a builtin given where a `Callable[...]` stands is shown with the parameters of that `Callable`.

A project ships its typethon modules through `typethon.backend`, a PEP 517 build backend, as a PyO3 project ships
through maturin:

```toml
[build-system]
requires = ["typethon>=0.1"]
build-backend = "typethon.backend"

[tool.typethon]
modules = ["src/myproj/fast.py"]
```

A wheel is for one version of CPython, so a project publishes one for each version it supports, as `cibuildwheel` builds them. There is no wheel for all versions
(`abi3`), because the compiled module holds what differs between versions: the messages of exceptions, the Unicode tables and the order of a `set` are those of the
CPython that built it. A free-threaded CPython turns its GIL on again when it imports the module and says so in a `RuntimeWarning`, as it does for every module that does
not declare that it runs without one.

`requires` also says which version of the compiler the package needs, as `rust-version` does in Cargo: with `typethon>=0.2`, `uv build` and
`pip install` get that version or stop with `Because only typethon==0.1.0 is available and you require typethon>=0.2`. `typethon --version` prints the
one you have.

`uv build` writes an sdist of the sources, with the files of other packages that a listed module is built from, and a wheel tagged for the running interpreter, such as
`myproj-0.1.0-cp311-cp311-macosx_11_0_arm64.whl`, which holds each listed module compiled with its `.pyi`, a
`py.typed`, and the rest of its package as it is. The listed `.py` goes in beside the compiled module, as mypyc does: Python takes the compiled
one, and another typethon program is compiled with the source. A module's name is its path from the first folder without an `__init__.py`, as mypy finds a module's name, so
`src/myproj/fast.py` is `myproj.fast`. On macOS the module is compiled for the oldest macOS the interpreter runs on,
as setuptools does, raised to 10.13, whose calls the runtime uses, and to 11.0 on Apple silicon, where macOS starts, as
maturin does, and rounded to `11.0`,
`12.0` and so on from macOS 11, the only versions pip's tags name. The wheel is tagged with that version and the
architecture the module is built for, as `wheel` tags a wheel by its binaries, so a `macosx-10.9-universal2`
interpreter on Apple silicon makes a `macosx_11_0_arm64` wheel that an Intel Mac does not install. `uv sync` or `pip install -e .` compiles each module beside its source
and installs a `.pth` naming the source folder, as PEP 660 and `maturin develop` do; build again after changing a
module, and leave the `.so` and `.pyi` it writes out of version control. The backend reads every key of `[project]`
that PEP 621 and PEP 639 define, `license`, `authors`, `urls` and `optional-dependencies` among them, but `dynamic`, and rejects
any other key, so a wheel never leaves out metadata the project declares. `license` is an SPDX expression, as `license = "MIT"`, or the older table with `file` or `text`.
The files that `license-files` names, or without it `LICENSE*`, `COPYING*`, `NOTICE*` and `AUTHORS*` beside the `pyproject.toml`, go into the wheel and
the sdist, as setuptools and hatchling do.

While you edit, `import typethon.importer; typethon.importer.install()` before the first import of the project, in a
`conftest.py` for example, builds each listed module when Python imports it, as `pyximport` does. It reads
`[tool.typethon] modules` of the `pyproject.toml` nearest to the file, keeps the extension under
`~/.cache/typethon/modules` (`$XDG_CACHE_HOME` when set) and builds again only when a project file the module imports, the
compiler, the interpreter, `CC` or `CFLAGS` changed; a running process keeps the module it has. A file typethon rejects
raises `ImportError` with the errors, a module that is not listed is left to Python, and `uninstall()` removes the hook.

A typethon program or module uses a package made this way as Rust uses a crate: install it beside the Python that runs `typethon`, and write
`from shapes.area import scale`. The compiler reads the source, so the contracts `inout`, `own` and `borrow` are checked, a generic function works
with your types, and the package is compiled into what you build, at the version installed then. The wheel names the files that may be read this way in
`typethon.json` of its `.dist-info`: the listed modules and the files of the package they import. A listed module that needs a file the wheel does not hold is left out. An
error inside the package is reported and never fixed by `--fix`. In an extension module, what you import from such a package is for the module itself: Python gets it only
when `__all__` names it, and a class of the package cannot be given to Python, which would have another class of that name from the package itself.

A module may import the other files of its package (`from .schemas import Item`, `from app.routers import users`):
the compiler reads them from the folder above the package, as CPython finds them, and joins them into the module, as
the language reference describes for several files. The module
exports the public functions and classes its own file defines or imports without an alias, unless the file sets
`__all__`; a class defined in an imported file keeps its written name in `repr`, its stub and its errors, and a diagnostic names the file it is in.

Listed modules that import one another are compiled together, as mypyc compiles a group, so a class, an exception and a
module value of a file exist once. With `modules = ["src/pkg/errors.py", "src/pkg/state.py", "src/pkg/fast.py"]`, where `fast.py` raises
`ParseError` of `errors.py` and calls `bump()` of `state.py`:

```text
import pkg.errors, pkg.fast, pkg.state

try:
    pkg.fast.parse("")
except pkg.errors.ParseError:       # the class that `fast` raised
    print(pkg.state.total())        # counts the calls that `fast` made
```

The wheel then holds one extension beside the packages, `pkg_errors__typethon` after the first of them, with the code of
all, and a small one for each module, `pkg/fast.cpython-311-darwin.so`, which hands out its part. Each file runs once, when
the first import reaches it, in the order CPython runs them. If one raises, the import raises, and the next import runs the files that did not end;
the others keep what they built. A module whose files are still loading cannot be imported by Python code that runs meanwhile, such as the `write` of a replaced `sys.stdout`:
that raises `ImportError`, where CPython gives the half-made module. A thread that imports a module waits only while another
thread loads a file that this module needs. An import inside a function does not make the module an attribute of its package.

A project file that a listed module imports and that is not listed itself stays a Python file, and the compiled module holds a
copy of it. That is fine for functions and constants. Where the two copies would differ, the build stops and asks to list the file:
a class or named tuple that Python can meet, an exception, a value that a function or another file changes, the results that a `@cache` function keeps, and a top-level statement that shows something or reads the clock, the
environment or a file. `__init__.py` cannot be listed.
`typethon build --module` knows no list, so it checks none of this: the files it joins are copies.

Python runs the `__init__.py` files above a module before the module itself, so the compiled module leaves them out, and reads one only when it takes a
name from it, as in `from pkg import VERSION`.

A dataclass whose field or `__init__` default is built for each call, as `field(default_factory=list)`, is rejected from `__all__` and from what an exported function reaches, because the module cannot run it yet.

A parameter may default to a value that the module makes once, as `rate: Decimal = Decimal("0.2")`, `at: time = time(9, 0)`,
`folder: Path = Path("out")` or a value of the module such as `wait: timedelta = WAIT`. A dataclass field of
an exported class may too, where the value is one call of its type with literals; `price: Decimal = PRICES["base"]` is refused.

Python builds a pydantic model with its fields as keywords of their own types. It may leave out a field whose default is a number, a text or `None`, unless the model
checks its values with a limit or a validator, and it cannot set a frozen field or a field of a frozen model, which raises `AttributeError`.

Each class is a Python type whose objects hold the typethon value itself, as PyO3 makes a `#[pyclass]`. It is built
with the dataclass's `__init__` signature, shows as the dataclass's `repr`, compares with `==` field by field and is
unhashable, as `@dataclass` with `eq=True` makes it, or hashed by its fields' tuple and read-only when it is `frozen=True`, where setting a field raises `AttributeError`, the base of CPython's `FrozenInstanceError`; it takes weak references, and no other attributes and no subclasses, as a PyO3 class
does by default. A subclass in the module is a type of its own, without its base in `__bases__` or in its stub, and a function or class that takes, returns or holds a class with subclasses is rejected, because such a value does not cross into Python yet. It has each inherited public method that compiles for it, and leaves out one that does not, such as a `@classmethod` whose `cls(name)` the subclass's `__init__` does not take, where CPython would raise `TypeError` at the call. Its public methods are Python methods, as `#[pymethods]` are, except a generic method, which has a copy only for the types the module calls it with and is left out of the class and its stub. A class that extends a class of `collections.abc` has the methods it gets from there. Where its values are numbers, texts, `bytes` or tuples of them, that includes the generic ones: for Python `update` takes a dict, a list of pairs or an object of the class, `extend` a list or an object of the class, `isdisjoint` those or a set, and `pop` of a `MutableMapping` a default. `==` and the comparisons that such a class takes from `Mapping` or `Set` take a Python dict or set too. A field reads as a copy, as
`#[pyo3(get)]` clones it, so `shelf.items.append(item)` changes a new list and not the shelf, and a field set to a
value of the wrong type raises `TypeError`, as in `Item.count must be int, not str`. A field takes a copy too, so after `node.after = node`
the field holds the node as it was before. A read parameter or `self`
borrows the object's value for the call and an `inout` one changes it in place, so Python sees the change, as PyO3
lends `PyRef` and `PyRefMut`; an `own` parameter or `self` takes a copy, and a class inside a list, dict, tuple or
optional argument is copied. Each object counts its borrows, so passing one object as `inout` and again in the same
call, or setting its field from `sys.stdout.write` while a call holds it, raises `RuntimeError`, as PyO3's borrow
flag does.

While the module waits for the system, in `time.sleep`, a child process, a socket, a file or a name lookup, it lets go of
Python's lock, so other Python threads run, as CPython's own functions do. Everything else, such as a long loop or
`zlib.compress`, holds the lock until it ends. A list, dict or set given to the module was copied when the call began, so another
thread may change it meanwhile. An object or a module value that a waiting call holds is not changed under it: a call of
another thread that needs it waits until that call is done, as here, where CPython may lose an addition:

```text
def add(self: inout["Counter"], by: int) -> None:
    before = self.n
    time.sleep(0.1)
    self.n = before + by
```

Two threads that call `c.add(1)` at once take 0.2 seconds and add 2. A call that needs several objects, as `move(a, b)`, takes
them together, so `move(a, b)` beside `move(b, a)` waits too, and so does a call beside one whose `print` waits in a slow
`sys.stdout`. Where waiting could last forever, because the holder is the same
thread, a call that is inside a Python function it was given, or an iterator that nobody steps, the call raises
`RuntimeError: Already borrowed`. Python's signal handlers run while a call waits, so Ctrl-C ends `time.sleep` with `KeyboardInterrupt`.
A process that `os.fork` makes has only the thread that called it. What another thread was changing at that moment stays taken in
the child, so a call there that needs it raises `RuntimeError`.
What a library keeps for the whole module, such as the handlers of `logging`, is held only while a function of the library runs, so
a callback may log during a call that logs.

A long loop of the module asks Python for signals every 256 turns, so Ctrl-C ends it with `KeyboardInterrupt`, as it ends a loop of CPython.
A loop that does almost nothing, as one that only adds numbers, takes up to a third more time for it; a loop that does more shows no
difference. One call that takes long by itself, such as a sort, ends first.

`requests`, `httpx`, `httpx2` and `urllib.request` work in a module as in a program. The module sends the requests itself, over connections of its
own. An error leaves it as the class of the installed package, so `except requests.HTTPError as e` catches it, and
`e.response` is a real `requests.Response` or `httpx.Response` with the status, the headers, the body and the cookies of the answer. Its
`request` holds the method and the address only, and `history` is empty. Where the package is not installed beside the Python that
imports the module, the requests work all the same, and an error leaves as a class of the module that has no `response`. A function that Python calls does not take or return a
`Response`, a `Session` or a `Client` yet: return the text or the numbers, and keep the session in a module value or in a class
whose name starts with `_`. Threads that share a session send side by side, but where the session has a login object, as
`session.auth = HTTPDigestAuth(...)`, one request at a time.

A special method the class defines is the slot of the Python type, as PyO3 makes one: `len(b)`, `x in b`, `b[k]`,
`b[k] = v`, `del b[k]`, `for x in b`, `reversed(b)`, `b(...)`, `with b`, `str`, `repr`, `==`, the orders and the operators call it. An
operand of a type the method does not take is left to the other operand, as `NotImplemented` leaves it in CPython, so
`b + 1` raises CPython's `TypeError` and `b == 1` is `False`, and `b.__add__(1)` or `b.__iadd__(1)` called by name gives `NotImplemented`. An `__eq__` that does more for an object of another class than return
`NotImplemented` or `False`, such as raise an exception, is rejected, because that part would not run. A class with `__eq__` is unhashable. The iterator `__iter__`
gives borrows the object until it ends or is deleted, so the object cannot change meanwhile. A class with `__del__` is
rejected, because it would run for every copy. A property with a setter takes `obj.name = value` from Python and runs
the setter.

A `@contextmanager` function gives Python what CPython's gives, so `with mod.opened(p) as f:` and `@mod.opened(p)` work. An
`@asynccontextmanager` function is written into the `async with` of the module that enters it, so Python does not see it. Nor
does it see a `@contextmanager` function that uses the list, dict or object it gave after its `yield`; a value that never
changes, as a `str`, a `Path` or a `date`, may be used there.

A generator function gives Python an iterator with `send`, `throw` and `close`, which is an instance of
`collections.abc.Generator`. `throw` raises the exception at the `yield` where the function stands, also inside a generator
that it reads with `yield from`, and gives the next item when the function catches it. What is sent has no reader, as `yield`
gives no value in typethon, so `send(x)` steps the function as `next` does. The function borrows at its first step what it was given,
and keeps it until the iterator ends, is closed or is dropped; the objects inside a list or dict are borrowed from the call on. An exception raised in a `finally` while it closes reaches the caller of `close`, and goes
to `sys.unraisablehook` when the iterator is dropped, as in CPython. A step or a `close` made while a step runs, also from the
Python code that makes the item, raises `ValueError: generator already executing`. A function that yields again when it is closed makes `close`
raise `RuntimeError: generator ignored GeneratorExit` and goes on from there at the next step. The iterator has no `gi_frame`, `gi_code`, `gi_running` or `__name__`, and
`inspect.isgenerator` gives `False` for it.

A `NamedTuple` crosses as a Python `NamedTuple`: when the module is imported, `typing.NamedTuple` builds a class with
the same fields, annotations and defaults, which the module exports when the name is public, and a result is that
class called with its items, so `p._fields`, `p._replace` and `p == (1, 2)` work in Python as on the original. A
parameter takes an object of that class and rejects a plain tuple, as mypy does, and the stub declares it as a
`NamedTuple` class.

A class is also a dataclass to Python: when the module is imported, `@dataclass` runs on a Python class with the
same fields and defaults, and the type takes its `__dataclass_fields__`, `__dataclass_params__`, `__match_args__`,
`__annotations__`, `__doc__` and `__replace__`, as mypyc's `CPyDataclass_SleightOfHand` does for a native class. So
`dataclasses.replace`, `fields`, `asdict` and `astuple` and a `case Item(name, count)` pattern work as on the
dataclass, and each annotation is the type CPython gives it, a string under `from __future__ import annotations`,
with an alias written as what it names and `Optional[str]` as `str | None`. A
`ClassVar[T]` stands among them at its place, and `typing.get_type_hints(Item)` and `get_type_hints(Point)` of a `NamedTuple` give
the types themselves. `Item.count` read from the class is the default of the field, and a field without one raises `AttributeError`.
`inspect.signature` reads each function, method and class constructor from a text signature in the Argument Clinic form
CPython's own C functions carry, such as `total($module, /, items, label='a')`: the parameter names and defaults
without annotations, which a text signature cannot hold; the `.pyi` stub has the types, with a class constant as `ClassVar[T]`. `inspect` reads a text signature as ASCII, so a function, method or class with a parameter name of other letters has none, and `inspect.signature` raises `ValueError` as for a C function without one.
A default that such a text cannot hold, as `set()` or an object, is shown as `Ellipsis`.
Python keeps the object it passes for an `own` parameter, and the module takes a copy. The stub says so where the value can change, and an
editor shows it at the call: `def keep(xs: own[list[int]]) -> None` becomes `def keep(xs: list[int]) -> None:` with the docstring
``Takes a copy of `xs`: later changes to one do not show in the other.``
`__reduce__` returns the type and the fields, as the `pickle` documentation asks of an extension type, so
`copy.copy`, `copy.deepcopy` and `pickle` build a new object through the constructor; a copy shares no list with
the original, because the fields it reads are copies. A class with `__init__` is built from Python through
`__init__`'s parameters, and its `__reduce__` returns the class's `_typethon_restore` with the fields, which sets
them without running `__init__`, as CPython's `object.__reduce_ex__` restores a plain object through
`cls.__new__` and its state; such a class is not a dataclass to Python unless it has `@dataclass`, and prints
and compares as `object` does. Pickle finds a class by its module and name, so an object of a
class left out of the module, by a leading `_` or `__all__`, does not pickle. Calling `__init__` of an object again, as `p.__init__(7)`,
builds a new value that takes the place of the old one, so an `__init__` that raises leaves the object as it was.

A module opens files and writes to `sys.stdout` as a program does: each part of a `print`, also an empty one, is a call of its
`write`, a `sys.stdout` that is `None` or deleted raises what CPython raises, and `flush=True` and `sys.stdout.flush()` flush the
`sys.stdout` of Python. `redirect_stdout` puts a buffer in place of that `sys.stdout` until its `with` ends, so it also takes what Python code
prints meanwhile. A `sys.stdout` that the module kept in a variable or a field is the one Python has at each write, so inside a
`redirect_stdout` it writes into the buffer too. `with` works inside it, since the module holds its manager and files itself. `input`, `sys.stdin` and `sys.stderr` are rejected in a module, because Python owns the
process's stdin and may have replaced `sys.stderr`, and a file closed by a manager is closed before the call returns.
`signal.signal` is the one of Python: `signal.getsignal` tells what the module chose, and only the main thread may call it.

`os`, `time`, `random` and `logging` work in a module as in a program, but they keep their own state: the module's
`random` is seeded by its own `random.seed` and not by Python's, and its `logging` has its own tree of loggers: it
writes to the process's stderr, to the `sys.stdout` that stood there when the handler was made or to a file, and never reaches the handlers
Python configured. `decimal.getcontext()` in a module is the module's own context, one per thread, not Python's.
`sys.argv` and `__name__` as a logger name are rejected in a module, as Python owns them, and `sys.exit` raises
`SystemExit` in Python, so the interpreter ends when the caller does not catch it.

Python awaits an `async def` of the module as any other, on the event loop that Python runs:

```python
import asyncio


async def _part(n: int) -> int:
    await asyncio.sleep(0.1)
    return n * n


async def squares(count: int) -> list[int]:
    return await asyncio.gather(*[_part(n) for n in range(count)])
```

`await mod.squares(3)` gives `[0, 1, 4]` in Python, which may also cancel it, bound it with `asyncio.wait_for` or run it beside its own
tasks; the module's tasks, locks, queues and timers run on the same loop. The arguments are converted when the coroutine is
made and the result when it ends. A coroutine that changes an argument (`inout[...]`), one that lends a result and an async generator
are refused where Python could call them: return the new value or a list, or start the name with `_`. A module value that the coroutine changes
is taken only while the module's code runs, not while it waits. Making such a coroutine or closing it before it began takes the value too, so a
callback that does either while the module reads that value gets `RuntimeError: Already borrowed`. `inspect.iscoroutinefunction(mod.squares)` is False, as for any
function written in C, although the call gives a coroutine. A coroutine goes on and ends on the thread where it began, and a module works
on one event loop of a thread at a time: either raises `RuntimeError` where CPython would go on. In a module `asyncio.wait_for`
runs its coroutine in the task that awaits it, as CPython does from 3.12 on. So under 3.11 a context variable that the inner coroutine
sets stays set, closing the outer coroutine closes the inner one at once, and the inner one sees the message of `task.cancel("why")`.
An async generator that its reader left is closed to its end, also when the main coroutine ends, as in CPython 3.14.
A `StopIteration` thrown into a coroutine that waits raises `RuntimeError: coroutine raised StopIteration`, also where CPython
names a generator.

A plain function of a module may call `asyncio.run(f(...))`. In a module that exports no `async def`, awaits no package and calls
`asyncio.create_task` in no plain function, the event loop is typethon's own and lives as long as that call, on the thread that made it; in the others it is Python's. Other Python threads run
while it waits, and each may run a loop of its own:

```python
import asyncio


async def _name(n: int) -> str:
    await asyncio.sleep(0.1)
    return f"n{n}"


async def _names(count: int) -> list[str]:
    return await asyncio.gather(*[_name(n) for n in range(count)])


def names(count: int) -> list[str]:
    return asyncio.run(_names(count))
```

As in CPython, `asyncio.run` raises `RuntimeError` where the thread already runs an event loop, Python's or the module's: call `names`
there through `asyncio.to_thread(mod.names, 3)`. Signals stay with Python: Ctrl-C raises `KeyboardInterrupt` out of
`asyncio.run` after the tasks were cancelled, and `loop.add_signal_handler` is refused. A module value that holds a lock, a
queue, a task or another object of a loop is used by one call at a time, so a second thread that needs it waits for the
first call to end. To stop a loop from another thread, pass a `Callable[[], bool]` that the coroutine asks.

A module that imports `atexit`, `contextvars` or `warnings` is refused, because Python keeps the end of the program, the
context of each task and the warning filters: register, set or warn in the Python code that calls the module.

A module cannot `import sqlite3`: the program that holds the connection is a native executable linked with `-lsqlite3`, and
an extension module is linked with nothing but Python.

## Calling a package

A module may import a package that is installed beside Python and that typethon does not have itself, such as numpy, jinja2
or yaml, and call it. The import runs where it stands, when the module is loaded. A native executable holds no Python, so
there the import is refused, with the command that builds the file as a module. A name typethon has, such as `requests`,
stays typethon's own.

```python
import numpy as np
import yaml


def mean_of_squares(xs: list[float]) -> float:
    return float(np.square(np.array(xs.copy())).mean())


def ports(text: str) -> dict[str, int]:
    found: dict[str, int] = yaml.safe_load(text)
    return found
```

- **What a package gives has no name.** `np.array(...)` is an object of Python. Its methods, attributes, items, operators
  and comparisons give such objects again, inside one expression. A variable, a field, a parameter, a list or the `as` of
  a `with` cannot hold one (`package-object`): the program gives the result a type, or a Python file does this part.
- **A result is what its type says, or an error.** `n: int = pkg.flag()` raises `TypeError` when the package gives `True`,
  and `x: float = ...` when it gives an `int` or a `numpy.float64`; the message names the edit, `int(...)` or `float(...)`.
  CPython would go on with the other type. `float(...)`, `int(...)`, `str(...)` and `bool(...)` convert as CPython does.
- `name: str = pkg.find(k) or "nobody"` takes the default where the package gives `None` or any other false value, as `0` or an empty
  list. `and` and longer chains go on in the same way: `name: str | None = pkg.find(k) and pkg.name_of(k)` takes the second value after a
  number. Only the value that comes out must be what its type says, or it raises `TypeError`.
- **The types a package declares are read, never trusted.** Where its stub files, or its source with `py.typed`, declare
  another type than the one written, `typethon check` refuses the line. Where a result has no type, `check --fix` writes the
  declared one: `n = pkg.count(text)` becomes `n: int = pkg.count(text)`. The running module still checks every result, and
  a package that declares nothing works the same, with the type written by hand.
- **A list, dict, set or object given to a package is handed over**, as to a parameter with `own`, because the package may
  keep or change it. `np.array(xs.copy())` keeps it.
- **A list, dict or set taken is a copy.** A program that then changes it is refused, with the edit `.copy()`, because the
  package may still hold its own. A later change by the package itself is not seen.
- `except pkg.Error` catches by the package's class. An exception that nothing catches reaches the caller as the same object.
  Under `except pkg.Error as e:` the fields and methods of the class are read as on any object of a package: `code: int = e.code`.
- `with pkg.manager():` calls `__enter__` and `__exit__`. An exception raised by the module's own code reaches
  `__exit__` without a traceback. Where the manager hides an exception and the function then has no value to
  return, CPython returns `None` and typethon raises `RuntimeError`.
- `pkg.options.width = 80` and `pkg.table["key"] = value` store a value in such an object, and the value is handed over as an
  argument is. Write `x = x + 1` for `x += 1`, and call the method for `del`, as `pkg.table.pop("key")`.
- `len`, `list`, `dict`, `sorted`, `sum`, `isinstance` and the other builtins that read a value work on such an object.
- **A package may call the module back.** While the package runs, the module lends out the module values that the statement does not
  use, so a function that the package calls reads and changes them, and the module reads the new value after the call. A value in
  use stays taken: in `for x in ITEMS: pkg.notify(x)`, a call back that appends to `ITEMS` raises `RuntimeError: Already borrowed`,
  as the loop still reads the list. Loop over `ITEMS.copy()`. A text, a number or a tuple of them that was read before the call keeps
  its old value, as in CPython: in `print(TEXT, pkg.notify(1), TEXT)`, a call back that gives `TEXT` another value changes only the second
  one, and `TEXT += str(pkg.notify(1))` adds to the old one. A list, dict, set or object that is in use stays taken. The same holds for a
  module value that is `T | None`, a union or a base class and that the calling function tests, and for what a library keeps, as the
  handlers of `logging`.
- A thread that a package started runs while the module waits, as in `time.sleep`, and while Python code runs. It stands still during
  a loop of the module.
- **A function of the module may be given to a package**, as `signal.connect(on_save)`: a `def`, a nested one, a lambda without
  parameters, a class, an exception class or a builtin. The package sees the signature, defaults, annotations and docstring of the source, and the same
  object each time. It may call the function from another thread, and an exception goes through the package unchanged. A function
  that the caller only lends, as a parameter `f: Callable[[int], int]`, needs `own[...]`, because the package may keep it. A lambda with
  parameters, a generator function and a bound method are refused: write a `def`, or give the method a name with its type,
  `add: Callable[[int], int] = box.add`.
- **A decorator of a package is taken by a function at the top level of a module**, as `@click.command()`, `@app.command()` of
  typer and `@mcp.tool()`. The package gets a Python function with the signature, defaults, annotations and docstring of the
  source, so its help text and schema are those under CPython, and the name stands for what the decorator returns.
- **An object that a decorator starts from, that one is given, or that the metadata of a signature names, may have a name at the top
  level**: `app = typer.Typer()`, `LEVELS = click.Choice(["low", "high"])`, what a statement then calls it with, as
  `app.add_typer(other)`, and `KEY = typer.Option(help="the key")` for `key: Annotated[str, KEY]` or for an alias
  `Key = Annotated[str, KEY]`. It is made once, and every signature that names it holds that one object. Python finds it as
  an attribute of the module, so an entry point `tool.cli:app` works, unless the name starts with `_` or the file has an `__all__`
  without it. A function uses it inside one expression, as `app()`. In modules that import one another each file that keeps such an
  object is listed, so all share the one object.
  A name that is assigned twice or in a branch cannot hold one.
- A parameter whose default is an object of a package, as `name: str = typer.Option("x", "--name")`, is refused with the edit
  `name: Annotated[str, typer.Option("--name")] = "x"`, which `check --fix --unsafe-fixes` writes: the type of the parameter is then
  true for a plain call as well.
- **A coroutine of a package is awaited**, as `n: int = await client.count()`, in an `async def` of the module: both run on Python's event
  loop, and a cancellation reaches the package. `async with pkg.connect():` works as in CPython. `asyncio.run(pkg.main())` runs one from
  a plain function. `asyncio.gather`, `create_task` and `wait_for` take a coroutine of the module: write an `async def` that awaits the package's,
  or for a limit `async with asyncio.timeout(5):`. `async for` over an object of a package is refused.
- An `async def` of the module may stand under a decorator of a package, as `@mcp.tool()`, or be given to a package, which awaits it.
- Refused under a decorator of a package: a method, a function inside another one, a decorator of the program
  above it, and a parameter that holds an object of a package, as `ctx: click.Context`.
- An argument `*xs` or `**d` is refused.
