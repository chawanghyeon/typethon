# Architecture

This page describes the compiler in Python. The one in Rust, which replaces it, is described in [compiler.md](compiler.md).

## Stages

`src/typethon/` holds one package per stage, as rustc keeps one crate per stage in `compiler/`, and a package imports only
the packages below it in this order:

| package | what it does | modeled on |
|---|---|---|
| `backend.py`, `importer.py`, `start.py`, `cli.py`, `fixing.py`, `targets.py`, `serve.py`, `driver.py`, `items.py`, `cuts.py`, `metadata.py`, `units.py`, `objects.py`, `manifest.py`, `shipped.py` | entry points and the driver that runs the stages | `rustc_driver`, `rustc_interface` |
| `libraries/` | one folder per library: its typethon source, the forms it rewrites (FastAPI apps, pydantic models), the calls it types and the C it writes from their types, named in one table | `rustc_builtin_macros`, CPython `Modules/` |
| `typeck/` | types and use modes of every expression | `rustc_hir_typeck`, Clang `lib/Sema` |
| `codegen/` | MIR to C | `rustc_codegen_ssa`, `mypyc/codegen` |
| `lowering/` | desugaring before names are resolved | `rustc_ast_lowering` |
| `mir/` | MIR, its construction, the borrow checker and the passes over it | `rustc_mir_build`, `rustc_borrowck`, `rustc_mir_transform` |
| `resolve/` | names, constants and the files of a program | `rustc_resolve`, `rustc_const_eval` |
| `expand/` | decorators and library forms expanded, and the definitions of a library written in typethon added to the program that names them, before validation | `rustc_expand`, `rustc_builtin_macros` |
| `validate/` | the shape of modules, classes and signatures | `rustc_ast_passes` |
| `middle/` | the typed program, and the types and tables the stages above share | `rustc_middle` |
| `syntax/` | helpers over the syntax tree | `rustc_ast` |
| `diagnostics/` | errors, their codes, and `diagnostics/explain/` with one page per code | `rustc_errors`, `rustc_error_codes` |

Two places hold no compiler code: each `libraries/NAME/definitions.py` is a Python module written in typethon, as rustc
keeps `library/` beside `compiler/`, and `runtime/` is the C the output includes, in one folder per concern as CPython splits `Objects/`
from `Modules/`: `core/`, `objects/`, `numbers/`, `time/`, `text/`, `json/`, `system/`, `aio/` (the event loop), `server/`,
`client/` and `crypto/`.

The front end is `typeck/`, `lowering/`, `resolve/`, `expand/` and `validate/`; it fills
`middle/program.py`. The middle and back end, `mir/` and `codegen/`, never import a front-end package, as
`rustc_codegen_ssa` depends on `rustc_middle` and not on `rustc_hir_typeck`. `driver.front_end` runs the front end as
stages, each taking the output of the one before: `syntax.validate`, `lower.lower_module`, `resolve.resolve_module`,
`check.check_types`, as `rustc_interface` runs lowering, resolution and type checking in turn. `lint-imports` fails on an
import against the order of the packages or of the modules inside one, and on a module missing from the `layers` of its
package in `pyproject.toml`.

### `src/typethon/`

Entry points: the command line, the build backend, the import hook, and the driver that runs the stages (rustc `rustc_driver`, `rustc_interface`).

| module | stage | modeled on |
|---|---|---|
| `backend.py` | the PEP 517 build backend: wheels and sdists of a project with typethon modules | maturin |
| `targets.py` | what `check` is given: one file, or a folder, as the modules its project lists, each program or app in it with the files it imports, and each file that none of these reads | `cargo check` over the targets of a package |
| `fixing.py` | `check --fix`: the fixes of each round written to the files of the same project, where two errors with the same edits get them once, a second type for one place waits for the next round and a guessed type waits until every other fix is written, and the message for a file of another project | `cargo fix` |
| `metadata.py` | `[project]` of a `pyproject.toml` read into the core metadata, the entry points and the license files of a wheel or an sdist | `pyproject-metadata`, PEP 621, PEP 639 |
| `start.py` | the `typethon` command: has Python look for unused objects less often, as a compiler ends soon, before it loads `cli.py` | `rustc`'s arenas, freed at the end |
| `cli.py` | command line | |
| `driver.py` | has a library write out what it reads of the joined program as top-level code (`Library.unfolds`), runs the stages, and the stages each library declares at the phase each names, once for a program, with one `Diagnostics` that collects each stage's errors and from which a stage takes the items that are left; only a program with a web app, whose routes, dependencies and state are written together into shared functions, starts again without the items that failed, and so does one where a stage raised instead of recording; calls the C compiler `CC` names with the link flags of the `CProgram` | `rustc_interface`, `rustc_errors::DiagCtxt`, setuptools |
| `cuts.py` | what is left of an item after an error inside it: a statement that failed, or that reads a name that was lost, binds its names to an unknown value, which the checker skips without an error; an annotation that failed, or that names a lost name, becomes an unknown type, so the body and the callers are still checked; a function body or a class member that a stage gave up in the middle of is taken out, while its signature, the rest of the class and the callers stay, and an `__init__` keeps its assignments to fields with unknown values, and `syntax/astutil.py` keeps the whole function beside it for the types that a body shows | `rustc_errors` poisoned types (`ty::Error`), `rustc_ast` `ExprKind::Err` |
| `items.py` | the `Keeper` of `Diagnostics`: which top-level item each error belongs to, whether the item is lost or only a part of it that `cuts.py` takes out, which items need the names a lost item defined in a base, a decorator or a default, and which statements of a tree are left without them, so `errors.settle(tree)` at the end of a stage takes them out there and the stages after it go on with the rest; an error inside an item already taken out is not reported; and an error on a line that names something lost, in an item without a fix of its own, is held back, as is an `unresolved-reference` to a name that a failed import lost | `rustc_errors` poisoned types (`ty::Error`), `rustc_resolve` error recovery |
| `importer.py` | the import hook: `install()` puts a finder first on `sys.meta_path`, whose loader builds a listed module, after the import system has let go of its global lock, with those it is bundled with, into `~/.cache/typethon/modules`, in a folder named by their build key, and loads the extension from there | pyximport, `maturin_import_hook` |
| `units.py` | the C of a program cut into units that are compiled apart: the literals and the lines of a traceback, the functions of the runtime and the libraries that reach nothing of the program, and the program in up to four parts. A small function stands in each unit that calls it, so it is still inlined, and every other definition stands in one | rustc codegen units, `#[inline]` functions |
| `objects.py` | the object files of the units of a program, compiled four at a time and kept in `~/.cache/typethon/objects` under a hash of the C of the unit, the command and the C compiler, up to 48 MiB, the ones not used for the longest time deleted first | ccache, rustc's incremental `.o` files |
| `manifest.py` | the modules `[tool.typethon] modules` of a `pyproject.toml` lists, read by `backend.py` and `importer.py`; the project files each is built from, and which of them are bundled as one reads the other; whether a package is installed beside the running Python, found without importing it; and the build key, a hash of those files, which of the packages they import are installed, the source of those that are typethon packages, the compiler's source, the interpreter and the C compiler. It imports no compiler stage, so an import that builds nothing stays quick | `setuptools_rust`, ccache |
| `shipped.py` | the list a wheel holds of the typethon source files that another program may be compiled with, written by `backend.py` and read by `resolve/project.py` from the packages installed beside the running Python | Cargo's registry sources, PEP 561 `py.typed` |
| `serve.py` | `typethon serve`: runs the built server, forwards signals to it, and with `--reload` builds and restarts it when a `.py` file changes | uvicorn `Server`, `StatReload` |

### `libraries/`

One folder per library. A library is a `Library` of `middle/library.py`, listed in `libraries/registry.py`, which only `driver.py` imports; the checker, MIR and the emitter find it by the names it gives.
`tests/repo/test_core_names.py` fails when a core package names a library, one of its names or its C.
Deleting a folder and its line in the registry removes the library.

A library rewrites the program before it is validated in the `stages` of its record, each a `Stage` of one `Phase` with a function of the tree and
the `Expansion`, which holds the diagnostics, the typed result each library kept under its name and what one library needs of another, such as the
class behind `Any`. The phases stand between the core forms:

| phase | runs after | what needs that place |
|---|---|---|
| `WRITTEN` | the files are joined | tests taken out of a served program, `from pydantic import X as Y` read as `X`, and the names of pydantic 1 written as those of pydantic 2 |
| `NAMED` | module names are the ones later stages know, and constants in library calls are written out | dataclasses of routes read as models, before decorators are applied |
| `DECORATED` | decorators are applied | forms that become calls of a library written in typethon |
| `INCLUDED` | those libraries are in the program | digest functions, then the pattern of `CORSMiddleware`, then JWT and password functions; what they add holds no name for a library module to resolve |
| `FLAGS` | each `Flag` is a class | `fields` and `astuple` of the dataclasses written so far, before enums lose their classes |
| `ENUMS` | enum methods are functions | patterns, URL types and the classes of `asyncio` |
| `TYPED_DICTS` | each `TypedDict` is a class | a model that is also a `TypedDict` refused; locals that tasks share |
| `PROGRAMS` | the same | tables, connections and web apps, which write models and calls of their own |
| `MODELS` | coroutine nodes are set | models, then `asdict`, then the class behind `Any` if one of those before needs it |

Within a phase the libraries run from the last line of the registry to the first, so a library stands above the ones that write its calls:
`sqlmodel` writes calls of `sqlite3` and models, `fastapi` writes models, and all of them write `Any`, so `json` is the first line. After type checking the
`finish` of each record runs from the first line to the last, as `fastapi` reads the models that `pydantic` finished.

A Python module written in typethon is the file `definitions.py` of its folder, which the `sources` of the record name.
It may import from another `definitions.py` under `libraries/`, whose definitions then stand in place of the import.
`string`, `statistics`, `binascii`, `textwrap`, `calendar`, `fnmatch`, `glob`, `zlib`, `stat`, `keyword`, `shlex` and
`webbrowser` need no more than that file, so their records stand in `libraries/registry.py`; the folders of the others are below.

| module | stage | modeled on |
|---|---|---|
| `libraries/registry.py` | the table of the libraries, with the record of each that is only its definitions | CPython `Modules/config.c.in` |
| `libraries/entries.py` | a table of module functions as data: the arguments, result, C and headers of each, the arguments that go to the system and whether it waits, and the one check and the one emitter that read such a table | CPython Argument Clinic |

### `libraries/ast/`

`ast.literal_eval`; its reader is typethon source in `libraries/ast/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/ast/library.py` | `ast.literal_eval(text)` as `json.loads` of the JSON text its definitions make of a Python literal, and `SyntaxError` as an exception of the program | CPython `Lib/ast.py` `literal_eval` |

### `libraries/asyncio/`

The locks, queues, streams, processes and shared objects of `asyncio`.

| module | stage | modeled on |
|---|---|---|
| `libraries/asyncio/library.py` | what `asyncio` gives the compiler: its calls, the headers of the loop they need (`aio/sync.h`, `aio/groups.h`, `aio/streams.h`, `aio/listen.h`, `aio/signals.h` and `aio/children.h`), the classes that are handles, `asyncio.Task[T]` and `asyncio.run` | |
| `libraries/asyncio/calls.py` | `asyncio.sleep`, `create_task`, `gather` and `wait_for`: the arguments each takes and the future or task it gives, and the names of `asyncio` refused with what to write | `rustc_hir_typeck::callee` |
| `libraries/asyncio/groups.py` | `create_task` of a task group, typed by the class of its receiver: an `asyncio.create_task` whose task `runtime/aio/groups.h` adds to the group | CPython `Lib/asyncio/taskgroups.py` |
| `libraries/asyncio/queue.py` | `sync_push` and `sync_pop`: their types, and the C of one pair for each item type of a queue: move the item into the block's ring buffer, with the drop of its type for the items left at the end, and out again | |
| `libraries/asyncio/sync.py` | `asyncio.Lock`, `Event`, `Condition`, `Semaphore`, `BoundedSemaphore`, `Queue`, `QueueFull`, `QueueEmpty`, `TaskGroup` and `timeout` before the web stages: each name written as the class of the prelude it stands for, with the forms of `stream_forms.py` and `loop_forms.py`, `asyncio.timeout(s)` as `AsyncioTimeout(s)`, `gather(*[f(x) for x in xs])` as a `gather` of a list of the tasks that `gather` starts together once it has them all, and the classes the program names put after the imports; `BuiltinErrors` reads `asyncio.CancelledError` and `asyncio.TimeoutError` as the builtin names | CPython `Lib/asyncio/locks.py`, `queues.py`, `timeouts.py` |
| `libraries/asyncio/prelude.py` | the classes that port `locks.py`, `queues.py` and `timeouts.py` line by line over a few native calls on one shared block, `runtime/aio/sync.h`: its waiter list, its two counters and the items of a queue; a waiter is a future of the loop that a wake-up, a cancel or the end of the wait marks | CPython `Lib/asyncio/locks.py`, `queues.py`, `timeouts.py` |
| `libraries/asyncio/stream_forms.py` | `asyncio.open_connection`, `asyncio.start_server`, `get_extra_info` and a `StreamReader` that `connect_read_pipe` fills from standard input, part of the rewrite of `libraries/asyncio/sync.py`: a `start_server` call becomes a nested coroutine that listens and one that accepts, which starts the handler as a task for each connection, and `async with await asyncio.start_server(...) as s` an assignment and an `async with s` | CPython `Lib/asyncio/streams.py` |
| `libraries/asyncio/loop_forms.py` | `asyncio.get_running_loop`, `loop.add_signal_handler`, whose function and arguments become one function value of the signal, `loop.create_task` as `asyncio.create_task`, and `create_subprocess_exec`, `create_subprocess_shell` and the names of `asyncio.subprocess` | CPython `Lib/asyncio/unix_events.py`, `subprocess.py` |
| `libraries/asyncio/stream_prelude.py` | `StreamReader`, `StreamWriter`, `Server` and their exceptions, written in typethon over the native calls of `runtime/aio/streams.h` (one connection or pipe: its buffers, limits and close) and `runtime/aio/listen.h` (the listening sockets and the connections not yet taken) | CPython `Lib/asyncio/streams.py`, `selector_events.py`, `base_events.py` `Server` |
| `libraries/asyncio/process_prelude.py` | the event loop object with its signal handlers, over `runtime/aio/signals.h`, and `Process`, over `runtime/aio/children.h`, which starts a child with `system/process.h`, reaps it on SIGCHLD, in a module when a thread that waits for that child tells the loop, and kills it when the loop closes | CPython `Lib/asyncio/unix_events.py`, `base_subprocess.py`, `subprocess.py` |

### `libraries/atexit/`

`atexit`.

| module | stage | modeled on |
|---|---|---|
| `libraries/atexit/library.py` | the stage, and the function that `main` of the C runs last (`runs_last`) | CPython `Modules/atexitmodule.c` |
| `libraries/atexit/forms.py` | before the library is added: each `atexit.register(f, a, k=b)` and `@atexit.register` as a function value that calls `f` with the arguments worked out there, and its name for `atexit.unregister`; both refused in an extension module and in a served app | CPython `Modules/atexitmodule.c` |

### `libraries/bisect/`

`bisect`.

| module | stage | modeled on |
|---|---|---|
| `libraries/bisect/library.py` | what `bisect` gives the compiler: the definition a search with `key=` calls |  |

### `libraries/bytearray/`

The builtin `bytearray`; its class is typethon source in `libraries/bytearray/definitions.py`, over one `bytes` field that `objects/bytearray.h` changes in place.

| module | stage | modeled on |
|---|---|---|
| `libraries/bytearray/library.py` | the stage that adds the import of the class to a program that names `bytearray`, the definition a constructor, a comparison or `extend` picks by the type of its argument, the calls that change the field, and the class as Python's own `bytearray` in an extension module | CPython `Objects/bytearrayobject.c` |

### `libraries/codecs/`

`codecs`; its classes are typethon source in `libraries/codecs/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/codecs/library.py` | what `codecs` gives the compiler: the byte order of its marks, the names that work only as a call, and the stage that reads `from codecs import open` as `codecs.open`, so it is not taken for the builtin | CPython `Lib/codecs.py` |
| `libraries/codecs/forms.py` | `codecs.encode` and `codecs.decode` as the methods of `str` and `bytes`, `codecs.lookup` with a table of every alias and codec name of the running CPython, `codecs.getincrementaldecoder("utf-8")` as the class that decodes in pieces, and `codecs.open` as an object over the file opened in binary | CPython `Lib/codecs.py`, `Lib/encodings/__init__.py` |
| `libraries/codecs/handlers/definitions.py` | `decoded_by` and `encoded_by`, which take the name of an error handler that only the running program knows and look at it once a character fails, for `bytearray`, `pathlib` and `urllib.parse` | CPython `Python/codecs.c` `PyCodec_LookupError` |

### `libraries/collections/`

`collections`.

| module | stage | modeled on |
|---|---|---|
| `libraries/collections/library.py` | what `collections` gives the compiler: the definition a `deque`, `OrderedDict`, `Counter` or `ChainMap` made from items calls, the field that holds the items of each class, and `namedtuple` refused with the `NamedTuple` class to write, whose types are those of the literals its calls pass | CPython `Lib/collections/__init__.py` |
| `libraries/collections/forms.py` | the arguments of `Counter` and `ChainMap` as one list or dict, and the factory of each `defaultdict(...)`: a builtin or library class, a class, a function or a lambda of the module, found before the rewrite so an annotation `defaultdict[K, V]` picks the factory whose value type it names, with a lambda's type read from its literal, class call or nested `defaultdict`, and the value type's free parts bound by matching | Python `defaultdict`, rustc's trait selection by type |
| `libraries/collections/factories.py` | `defaultdict` as a copy of one template class for each kind of value, with the default written in place of `made()` | C++ class templates |

### `libraries/collections_abc/`

The classes of `collections.abc` as bases.

| module | stage | modeled on |
|---|---|---|
| `libraries/collections_abc/library.py` | the stage that completes the classes | |
| `libraries/collections_abc/forms.py` | a class that extends `Mapping[K, V]`, `MutableMapping`, `Sequence[T]`, `MutableSequence`, `Set`, `MutableSet`, `Iterable` or `Iterator`: the methods CPython's class would give it written into its body with its own types, an abstract method for each one it lacks, and `ABC` and `Generic[...]` in place of the base; each written method is checked only when it is called, and its error stands at the base | CPython `Lib/_collections_abc.py`, Rust's default trait methods |
| `libraries/collections_abc/prelude.py` | those methods, written in typethon | CPython `Lib/_collections_abc.py` |

### `libraries/configparser/`

`configparser`.

| module | stage | modeled on |
|---|---|---|
| `libraries/configparser/library.py` | `interpolation=None` of a parser as `expands=False`, `cfg.write(f)` of a variable that holds a parser as `f.write(cfg.format_ini())`, and the file classes that `read_file` shares with `io` | CPython `Lib/configparser.py` |

### `libraries/contextlib/`

`contextlib`.

| module | stage | modeled on |
|---|---|---|
| `libraries/contextlib/library.py` | the stage that rewrites the forms of `contextlib`, and the check that `redirect_stdout` is given a buffer or a file, whose own method then takes what is printed | |
| `libraries/contextlib/forms.py` | before everything else: `with contextlib.suppress(...)`, `nullcontext`, `closing` and `redirect_stdout` into the `try` each means; and `AbstractContextManager` and `AbstractAsyncContextManager` refused with what to write | CPython `Lib/contextlib.py`, `rustc_ast_lowering` |

### `libraries/contextvars/`

`contextvars`.

| module | stage | modeled on |
|---|---|---|
| `libraries/contextvars/library.py` | what `contextvars` gives the compiler: the calls over `core/context.h`, which holds the running context, its values and the tokens, and the three classes as handles | CPython `Python/context.c` |
| `libraries/contextvars/forms.py` | before the library is added: the `default=` of `ContextVar` as a list of no or one item, and the refusal in an extension module and in a served app | |
| `libraries/contextvars/values.py` | the C that puts a value of each type into the context and reads a copy of it, and the refusal of a value that can change | CPython `Python/context.c` |

### `libraries/dataclasses/`

`dataclasses`.

| module | stage | modeled on |
|---|---|---|
| `libraries/dataclasses/library.py` | the hidden calls of `replace`, `astuple`, `fields`, `is_dataclass` and `asdict`: `replace` as the constructor call with the old field read for each field not given, `is_dataclass` of a value as the test that its type leaves open, the others as calls of the functions `libraries/dataclasses/functions.py` wrote, and the check that an `Any` holds each field `asdict` gives | CPython `Lib/dataclasses.py` |
| `libraries/dataclasses/functions.py` | `replace`, `astuple`, `fields` and `is_dataclass` of `dataclasses`: each call becomes a hidden call the checker resolves by the class of its argument, with the functions `C__astuple` and `C__fields` written for each dataclass | CPython `Lib/dataclasses.py` |
| `libraries/dataclasses/tuples.py` | the tuple that `astuple` makes, from the annotations of the fields: a value that never changes as it is, a dataclass as its own tuple, and a list, dict, set or tuple as a new one of them | CPython `Lib/dataclasses.py` `_astuple_inner` |
| `libraries/dataclasses/values.py` | the C that makes the tree of `asdict(obj)`: a dataclass as an object, and an enum, a date, a `Decimal`, a `UUID`, a `Path` or a named tuple as a kept value, which holds its `repr`, its `str`, its JSON and its class | CPython `Lib/dataclasses.py` `_asdict_inner` |
| `libraries/dataclasses/asdict.py` | each `asdict(obj)` as a hidden call | CPython `Lib/dataclasses.py` `asdict` |

### `libraries/csv/`

`csv`; its functions are typethon source in `libraries/csv/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/csv/library.py` | the definitions of `csv` and the stage that rewrites its readers and writers | |
| `libraries/csv/forms.py` | before everything else: a `csv` reader over a file into a reader over `f.readlines()`, a `csv` writer and its `writerow` and `writeheader` into `f.write(...)` of the formatted text, and `writerows` into a loop that writes each row; a row of values of several types, of a named tuple, a `TypedDict` or an `Any`, each cell as the text `csv` writes for it | `rustc_ast_lowering` |

### `libraries/datetime/`

`datetime` and `zoneinfo`.

| module | stage | modeled on |
|---|---|---|
| `libraries/datetime/library.py` | what `datetime` and `zoneinfo` give the compiler: the names `from datetime import` and `from zoneinfo import` give, the classes with their constructors and methods, and the C headers in the order the output needs them: `runtime/time/zoneinfo.h` (the TZif reader, its cache and lookups, with the POSIX footer), `time/datetime.h` and `time/datetime_text.h` | CPython `Lib/datetime.py`, `Lib/zoneinfo/_zoneinfo.py` |
| `libraries/datetime/names.py` | `datetime.date` of the module read as one name, and `UTC` and the constants of the classes, as `date.min`, written as calls; `import datetime as dt` beside `from datetime import datetime` keeps both names | `rustc_resolve` |
| `libraries/datetime/calls.py` | the check of a constructor, class method or method against its signature: the defaults, a zone argument written as its kind and its number, and the directives of a format written out | `rustc_hir_typeck::callee` |
| `libraries/datetime/emit.py` | the C of the reads that may give `None`: `tzinfo`, `utcoffset`, `dst` and `tzname` | CPython `Modules/_datetimemodule.c` |
| `libraries/datetime/table.py` | the parameters and the result of each constructor, class method and method, and the ones refused with a reason | CPython `Lib/datetime.py` |
| `libraries/datetime/bounds.py` | the limits `gt`, `ge`, `lt` and `le` of a `date` or `timedelta` field of a model: their text in a message and the C that checks one | pydantic-core `validators/date.rs`, `timedelta.rs` |
| `libraries/datetime/type.py` | the types `date`, `time`, `datetime`, `timedelta`, `timezone`, `tzinfo`, `ZoneInfo` and `IsoCalendarDate` as records of ints (a `datetime` holds the zone's number beside its offset, and `ZoneInfo` is that number): what each operator, comparison and conversion gives and its C, its JSON over `json/datetime_json.h`, and its crossing into Python over `time/datetime_python.h` | CPython `Lib/datetime.py`, `Modules/_datetimemodule.c`, speedate |

### `libraries/decimal/`

`decimal`.

| module | stage | modeled on |
|---|---|---|
| `libraries/decimal/library.py` | `Decimal(...)`, its methods, `quantize` with its rounding name, the names `decimal` provides and its C headers with `numbers/decimal_context.h` | CPython `Lib/_pydecimal.py` |
| `libraries/decimal/contexts.py` | `getcontext`, `setcontext`, `localcontext` and `Context`: the class that stands for a context, with its precision and rounding, written in typethon over `numbers/decimal_context.h`, and the stage that writes each use as a call of it | CPython `Lib/_pydecimal.py` `Context` |
| `libraries/decimal/type.py` | the type `Decimal`: what each operator, comparison and conversion gives and its C, its format spec, and the limits a model field checks | CPython `Lib/_pydecimal.py`, pydantic-core `decimal.rs` |

### `libraries/difflib/`

`difflib`; its functions are typethon source in `libraries/difflib/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/difflib/library.py` | what `difflib` gives the compiler: the definition a `SequenceMatcher` made with its two sequences and an `ndiff` with `charjunk` call, and `HtmlDiff` and `diff_bytes` refused | CPython `Lib/difflib.py` |

### `libraries/dotenv/`

`dotenv` of python-dotenv; its functions are typethon source in `libraries/dotenv/definitions.py`, which `pydantic_settings` reads its files with.

| module | stage | modeled on |
|---|---|---|
| `libraries/dotenv/library.py` | the stage, and the functions refused with what to write | python-dotenv `main.py` |
| `libraries/dotenv/forms.py` | before the library is added: the folder of the file that calls `find_dotenv`, `load_dotenv` or `dotenv_values`, where the search starts, given to the call; `load_dotenv` refused in an extension module | python-dotenv `main.py` `find_dotenv` |

### `libraries/email/`

`email` and its modules, which share one set of definitions.

| module | stage | modeled on |
|---|---|---|
| `libraries/email/library.py` | `from email import encoders` read as `import email.encoders as encoders` before module names are; one record for each module of `email`, over the same definitions; which of CPython's versions of header folding and header checks the running one has; the definition a call picks for `bytes`, a part's number or `decode=`; and the calls that make a `datetime` | CPython `Lib/email/` |
| `libraries/email/forms.py` | `policy=`, `_encoder=`, `_subparts=` and a class that extends a message refused | CPython `Lib/email/message.py` |
| `libraries/email/definitions.py` | the one message class behind `EmailMessage` and the classes of `email.mime`, the writer of its text and bytes, and `email.encoders` | CPython `Lib/email/message.py`, `generator.py`, `contentmanager.py`, `mime/` |
| `libraries/email/bodies/definitions.py` | the options of a header such as `Content-Type`, and the encoding a body is sent in | CPython `Lib/email/message.py`, `contentmanager.py` |
| `libraries/email/folding/definitions.py` | the parts of a header of `EmailMessage`, the text it is read as, and its lines | CPython `Lib/email/_header_value_parser.py` |
| `libraries/email/addresses/definitions.py` | `email.utils`: addresses, dates as its functions give them, and message identifiers | CPython `Lib/email/utils.py`, `_parseaddr.py` |
| `libraries/email/dates/definitions.py` | the date of a header read and written, which `http.server` also uses | CPython `Lib/email/_parseaddr.py`, `utils.py` |
| `libraries/email/coding/definitions.py` | charsets, base64 and quoted-printable, `Header` and the exceptions | CPython `Lib/email/header.py`, `charset.py`, `quoprimime.py` |

### `libraries/errno/`

`errno`.

| module | stage | modeled on |
|---|---|---|
| `libraries/errno/library.py` | every constant of the running CPython's `errno`, written as its value | CPython `Modules/errnomodule.c` |
| `libraries/errno/forms.py` | `errno.errorcode` as a module value, a `dict[int, str]` with the running CPython's entries in its order, added after the imports of a program that names it | CPython `Modules/errnomodule.c` |

### `libraries/filesystem/`

The C functions over files, processes and zlib that `pathlib`, `os`, `shutil`, `glob`, `tempfile`, `subprocess`, `gzip`, `zlib`, `platform`, `getpass`, `struct` and `contextlib` share.

| module | stage | modeled on |
|---|---|---|
| `libraries/filesystem/library.py` | the `$native_fs_...` and `$native_sink_...` calls: their types, the `tt_fs_` C each becomes and the headers it needs, `system/fs.h`, `system/process.h`, `system/sockets.h`, which `socket`, the streams of `asyncio` and both kinds of server read, and `system/gzip.h`, which links `-lz`, beside `system/system.h`, which the tables of `libraries/entries.py` call, and `system/sinks.h`, which holds what `redirect_stdout` puts in place of `sys.stdout`: one counted text per buffer or file, a Python `io.StringIO` in a module | CPython `Modules/posixmodule.c`, `Modules/_posixsubprocess.c`, `Modules/zlibmodule.c` |

### `libraries/fastapi/`

FastAPI apps collected and written as functions, the calls those make to read a request and write an answer, and `main` of a server.

| module | stage | modeled on |
|---|---|---|
| `libraries/fastapi/library.py` | what FastAPI gives the compiler: its calls, the C headers of the server and the entry of its programs | |
| `libraries/fastapi/natives.py` | the typed C functions of `runtime/server/` that the web stages call | |
| `libraries/fastapi/calls.py` | the types of the calls whose C depends on a type: a parameter read, an answer written, a value as JSON | FastAPI `routing.py` `serialize_response` |
| `libraries/fastapi/answers.py` | the C of those calls: one function per route or parameter and type, with the JSON readers and writers it needs | FastAPI `routing.py` `get_request_handler` |
| `libraries/fastapi/readers.py` | the C that reads a parameter from the path, query, headers, cookies, body or form into its type, or records the error FastAPI gives | FastAPI `dependencies/utils.py` |
| `libraries/fastapi/files.py` | the C that guesses a file's type from its name with the tables of the running CPython's `mimetypes`, emitted only for a program that sends a file | CPython `Lib/mimetypes.py` |
| `libraries/fastapi/main.py` | the table of routes, pages and mounts, one per mounted app, the job that runs one request as a coroutine, and `main`, or, where the guard does more than start the server, the C function behind `uvicorn.run` beside the `main` of the program | uvicorn `Server`, starlette `routing.py` |
| `libraries/fastapi/dataclasses.py` | before `expand_decorators`, in a program with a `FastAPI` app: the standard-library `@dataclass` classes that a route function, a `Depends` function or a `response_model` reaches, through field annotations and bases, read as `pydantic.dataclasses.dataclass` classes by `pydantic_imports.as_model`, and the `BaseModel` and `Field` imports they need; options a model cannot take are rejected | FastAPI `_compat`, pydantic `dataclasses.py` |
| `libraries/fastapi/collect.py` | a program with `app = FastAPI(...)`: collects the apps (the served one and those it mounts, as a tree of `web_model.WebApp`s with their `Mount`s), their routers, `include_router` calls, route decorators and exception handlers into a `web_model.WebApp` each, one `RouteSpec` per route with its prefixes, tags, dependencies and responses merged as FastAPI merges them, and removes them from the module; where a function makes the app in a way that `libraries/fastapi/factory.py` cannot read, that is an error, and an app of no options with the routers that no other one includes stands in for it, without the decorators that name it and with an `Annotated` alias of that function read as its type, so the rest of the program is still checked | FastAPI `routing.py` |
| `libraries/fastapi/factory.py` | an app made in a function, `app = create_app(...)` at the top level or `uvicorn.run(create_app(...))` as all that the guard does: before the errors are divided among the items of the program, the lines of the function stand in place of the call, its parameters as values of the module, or, where the function only reads one that is given a name, as that name, which a call of a function with the same parameters checks, with a name that something else in the program has replaced by one of its own; and the error, with its place and its edit, for a function that is called twice, called by a command, keeps what it was only lent or is not read from its first line to its last | `rustc_mir_transform::inline` |
| `libraries/fastapi/frontend.py` | `app.frontend(...)` and `router.frontend(...)`: two low-priority routes per frontend (the path and what is under it) that call the prelude's `ttw__frontend_response`, a `check_dir` check at start, and the specificity that orders them after every other route | FastAPI `routing.py` `_FrontendRouteGroup` |
| `libraries/fastapi/ids.py` | a `generate_unique_id_function` evaluated at compile time for each route | FastAPI `generate_unique_id` |
| `libraries/fastapi/json.py` | `response_class=UJSONResponse`, `ORJSONResponse` and a class of the program whose `render` returns `orjson.dumps(content, option=...)`: the style of JSON that route writes (escaped `/`, orjson floats, indent, sorted keys, newline) as the `tt_json_style` bits `runtime/json/json.h` and `server/web.h` read, the removal of an `import orjson` nothing else uses, and the refusal at build time of an answer type whose floats or keys typethon cannot write as the package does | FastAPI `responses.py`, ujson, orjson |
| `libraries/fastapi/mounts.py` | `app.mount` and `StaticFiles`: which app serves, which it mounts and at which path, and the route a served folder is, mixed into the scanner of `libraries/fastapi/collect.py` | starlette `routing.py` `Mount` |
| `libraries/fastapi/rewrite.py` | the names of `fastapi` and `starlette` in the rest of the module: `Request` and the response classes become `WebRequest` and `WebResponse`, `status.HTTP_...` the number, a `JSONResponse(...)` call its intrinsic, `x: T = await request.json()` a read of `T`, and a route's parameters lose their `Annotated` markers and `Depends(...)` defaults | |
| `libraries/fastapi/docs.py` | a call of `get_swagger_ui_html`, `get_redoc_html` or `get_swagger_ui_oauth2_redirect_html` with arguments known at compile time (literals, constants, `app.title`, `app.openapi_url` and the other options of `FastAPI(...)`): the page worked out by `libraries/fastapi/openapi/pages.py`, answered as `HTMLResponse` | FastAPI `openapi/docs.py` |
| `libraries/fastapi/options.py` | `swagger_ui_parameters`, `swagger_ui_init_oauth`, `swagger_ui_oauth2_redirect_url` and `separate_input_output_schemas` of `FastAPI(...)` read into the `WebApp`, the slot each text and url worked out when the server starts has in the documents and page paths, `max_body_size` and `form_limits` read into the settings of an app, router or route, the options `telemetry` and `route_class` refused with their reason, `response_class=FileResponse` written as a route that returns `FileResponse(path)`, the functions of one call each that lead from the guard to `uvicorn.run(app)`, and the edit that gives it the app a text such as `"shop.api:app"` names | FastAPI `applications.py` |
| `libraries/fastapi/routes.py` | the routers of a program while `libraries/fastapi/collect.py` reads it: the settings each merges into its routes and the routes that wait to be made, and which parameters a websocket route may have | FastAPI `routing.py` |
| `libraries/fastapi/serving.py` | what starts the server: which functions the guard leads through to `uvicorn.run(app)`, whether it does more than that, the options of the call, and for a guard that does more each `uvicorn.run` written as a call of a typethon function that checks the port and the log level, runs the server and raises `SystemExit(3)` where it cannot start | uvicorn `main.py` `run` |
| `libraries/fastapi/security.py` | `OAuth2PasswordBearer`, `HTTPBearer`, `HTTPBasic`, `APIKey*` and the classes of `fastapi.security`: the dependency function each scheme assigned at module level means, its 401 answer and the security scheme `libraries/fastapi/openapi/document.py` lists | FastAPI `fastapi/security/` |
| `libraries/fastapi/state.py` | `app.state.NAME`, `request.app.state.NAME`, `request.state.NAME` and the state a lifespan yields, in the functions of the program and in the module's own statements: the type of each field from its assignments, one class `WebState` of the app and one `WebRequestState` in each request, a read that raises `AttributeError` where nothing has assigned the field yet, and the module's statements moved to the start of the lifespan | Starlette `State`, `Request.state` |
| `libraries/fastapi/lower.py` | each route as a function `$web_routeN` that reads its parameters through `$web_...` intrinsics typed by the target annotation, solves dependencies in FastAPI's order with per-request caching, calls the handler and writes its response; one function per app that dispatches its routes with starlette's 404 and 405 and answers its own exception handlers; the entry `$web_entry` that picks the app whose routes decided the request | FastAPI `dependencies/utils.py`, starlette `routing.py` |
| `libraries/fastapi/startup.py` | the function that runs the lifespan: `lifespan=`, the startup and shutdown handlers, the module's own statements and the dependencies of `scope="lifespan"`, each in the order FastAPI runs them | FastAPI `routing.py`, starlette `routing.py` `_DefaultLifespan` |
| `libraries/fastapi/program.py` | the web program every stage above reads: its server, its functions, what each stage adds to it, and the call of a dependency written as source | |
| `libraries/fastapi/classify.py` | the parameters of each route and dependency, each classified by `libraries/fastapi/params.py`'s rules, a route's own dependencies, and the signature the handler copy gets | FastAPI `get_dependant` |
| `libraries/fastapi/generators.py` | a route function that yields (`yield` with `-> Iterable[Item]` or none, `response_class=EventSourceResponse`, or `response_class=StreamingResponse` or a subclass of it): which kind of stream it is, a copy of the generator `$genN` whose each `yield` writes the item as a JSON line (`line_typed` for a type, `line` for none), as the `data:` of an event, or stays a chunk, and a handler that returns the `StreamingResponse` of that copy, which `libraries/fastapi/stream.py` then streams; the `fastapi.routing._PING_INTERVAL` of the keep-alive comment is read by `libraries/fastapi/collect.py` | FastAPI `routing.py` `get_request_handler`, `fastapi/sse.py` |
| `libraries/fastapi/handlers.py` | a copy of each handler whose every `return` writes the answer, a dict or list display as JSON text in place | |
| `libraries/fastapi/inline.py` | a dependency that yields written into the route around the statements that follow it | `rustc_mir_transform::inline` |
| `libraries/fastapi/lifespan.py` | `Depends(f, scope="lifespan")`: the dependencies of every route that run once at startup, in FastAPI's order and without repeats, which route `libraries/fastapi/lower.py` writes the lifespan function from, and the field of `WEB_STATE` that holds the value each request reads; a mounted app's is refused | FastAPI `routing.py` `_lifespan_dependencies`, `dependencies/utils.py` `solve_dependencies` |
| `libraries/fastapi/middleware.py` | each middleware as a function of its own that takes the request and gives the response of the layer inside it, outermost first: `@app.middleware("http")` and the `dispatch` of a `BaseHTTPMiddleware` class with `call_next` replaced by the layer inside, and `CORSMiddleware`, `TrustedHostMiddleware`, `HTTPSRedirectMiddleware`, `GZipMiddleware` and `SessionMiddleware` written as source from their options; the innermost layer runs the routes (a route that streams runs as a job of its own that `$web_run_inner` starts and polls up to its head, and that `tt_web_poll` keeps polling after the layers have returned) and takes their answer out of the request | starlette `applications.py` `build_middleware_stack`, `middleware/base.py` |
| `libraries/fastapi/startup_options.py` | the options of a middleware that are not known at compile time: one module value `WEB_OPTIONSn` per middleware, made at the line that adds it, that holds what starlette's `__init__` works out from them (`WebCors`, `WebHosts`, `WebSessions`, `WebZipping`), and one per argument of a class of the program that is more than a name or a field; a middleware whose options are all constants keeps the source `libraries/fastapi/middleware.py` writes from them | starlette `middleware/cors.py`, `trustedhost.py`, `sessions.py`, `gzip.py` |
| `libraries/fastapi/gzip.py` | the rules that decide whether an answer is compressed, the headers it gets, and the layer of `GZipMiddleware`; the bytes come from `tt_gzip_compress` in `runtime/system/gzip.h`, which calls the system zlib with the settings of CPython's `zlib.compressobj(level, DEFLATED, 31)`; for a live stream `ttw__gzip_open` sets a deflater on the connection (`tt_gzip_live`), which sync-flushes each chunk and finishes at the end | starlette `middleware/gzip.py` |
| `libraries/fastapi/origin.py` | `CORSMiddleware(allow_origin_regex=...)`: before the `re` stage, each pattern written as the `re.fullmatch` function of the origin it means, so `libraries/re/module.py` compiles it, and the name of that function in the option | starlette `middleware/cors.py` |
| `libraries/fastapi/file_prelude.py` | `FileResponse` and the folders of `StaticFiles` and `app.frontend`, written in typethon | Starlette `responses.py`, `staticfiles.py` |
| `libraries/fastapi/prelude.py` | `Request`, `Response`, `HTTPException`, `UploadFile` and the rest, written in typethon | Starlette `requests.py`, `responses.py` |
| `libraries/fastapi/session.py` | the `WebSession` class that `request.session` is, the signing and reading of its cookie as itsdangerous's `TimestampSigner` does it, written as typethon source over the natives of `crypto/digest.h`, and the layer of `SessionMiddleware` that reads the cookie before the request and sets or clears it after | starlette `middleware/sessions.py`, itsdangerous `signer.py` |
| `libraries/fastapi/socket_prelude.py` | `WebSocket` and its methods, written in typethon over the frames `server/http.h` reads and sends | Starlette `websockets.py` |
| `libraries/fastapi/stream.py` | a `return StreamingResponse(X, ...)` in a route function, which `libraries/fastapi/rewrite.py` first writes as the chunks of `X` joined, written in the handler copy as the head sent, then each chunk of `X` sent as it is made, then the end, inside the route's own frame (as `try` or `with` around the `return` is left first, by a `while True` around the function), and which of the calls `X` makes are async generators | Starlette `StreamingResponse.stream_response` |
| `libraries/fastapi/tasks.py` | each function a program passes to `BackgroundTasks.add_task` as a class of its arguments and a branch of the coroutine that runs them | Starlette `BackgroundTasks` |
| `libraries/fastapi/names.py` | the names the web stages write into the program: the `$web_...` intrinsics and what each takes and gives, the classes `Request` and `Response` stand for, and their declarations | |
| `libraries/fastapi/params.py` | the kind of each route parameter, as FastAPI's `analyze_param` decides it, its constraints, aliases and dependencies, and the types of annotations | FastAPI `dependencies/utils.py` |
| `libraries/fastapi/testclient.py` | before everything else in a served program: functions that use `TestClient`, `pytest` or the `ASGITransport` of `httpx` or `httpx2` and that nothing calls, `client = TestClient(app)`, and the imports only they used, taken out | |
| `libraries/fastapi/callables.py` | after `libraries/fastapi/testclient.py`: an object made in a `Depends(...)` or a `Security(...)`, as `Depends(AtLeast(1))`, as a value of the module, made on the line before the statement that names it, where CPython makes it | FastAPI `dependencies/utils.py` `get_dependant` |
| `libraries/fastapi/urls.py` | `request.url_for`, `app.url_path_for` and `router.url_path_for` of a literal route name: the route that has the name and the path parameters, its path built with the convertors' checks, and `NoMatchFound` as a compile error | starlette `routing.py`, `datastructures.URLPath` |
| `libraries/fastapi/web_model.py` | the data the stages here share: routes, parameters, dependencies, apps and what each route reads and answers | FastAPI `routing.py`, `dependencies/models.py` |

### `libraries/fastapi/openapi/`

The OpenAPI document and its pages (FastAPI `openapi/`).

| module | stage | modeled on |
|---|---|---|
| `libraries/fastapi/openapi/document.py` | the bytes of `/openapi.json` and the pages of `/docs`, `/docs/oauth2-redirect` and `/redoc`, worked out at compile time from the collected `WebApp`: operations, parameters, request bodies, responses, the 422 response and security schemes, as `fastapi.openapi.utils` makes them | FastAPI `openapi/utils.py`, `openapi/docs.py` |
| `libraries/fastapi/openapi/pages.py` | the HTML of the Swagger UI, ReDoc and OAuth2 redirect pages as `fastapi.openapi.docs` writes them, for `libraries/fastapi/openapi/document.py` and for a route that calls `get_swagger_ui_html`, `get_redoc_html` or `get_swagger_ui_oauth2_redirect_html` with arguments known at compile time | FastAPI `openapi/docs.py` |
| `libraries/fastapi/openapi/order.py` | the key order and number types of FastAPI's `OpenAPI` pydantic models, applied to the finished document, and the removal of `None` values | FastAPI `openapi/models.py` |
| `libraries/fastapi/openapi/links.py` | the URLs and email addresses written for the document, normalized as `AnyUrl` and `EmailStr` write them, and refused where that needs more than ASCII rules | WHATWG URL, `email-validator` |
| `libraries/fastapi/openapi/flat_models.py` | every model and enum in the types of the routes' fields, given a definition even where no shown schema refers to it | FastAPI `_compat/v2.py` `get_definitions`, `get_flat_models_from_fields` |

### `libraries/fractions/`

`fractions`.

| module | stage | modeled on |
|---|---|---|
| `libraries/fractions/library.py` | what `fractions` gives the compiler: the method that an operator or a comparison of a `Fraction` with an `int` or a `float` calls, and the methods that hash it, add it and compare it as a number, for keys, `sum`, `min` and unions | CPython `Lib/fractions.py` |

### `libraries/ipaddress/`

`ipaddress`.

| module | stage | modeled on |
|---|---|---|
| `libraries/ipaddress/library.py` | what `ipaddress` gives the compiler: the private, shared and reserved blocks of the running CPython as texts of leading bits, the definition that `summarize_address_range` and `collapse_addresses` pick by the type of their argument, and the method that hashes each class as a key | CPython `Lib/ipaddress.py` |
| `libraries/ipaddress/definitions.py` | the addresses, interfaces and networks, each over an address of four 32-bit words | CPython `Lib/ipaddress.py` |
| `libraries/ipaddress/words/definitions.py` | the functions over those four words: arithmetic, masks, reading, printing, the flags of an address, and the blocks of a range | CPython `Lib/ipaddress.py` `_BaseV4`, `_BaseV6` |

### `libraries/mimetypes/`

`mimetypes`.

| module | stage | modeled on |
|---|---|---|
| `libraries/mimetypes/library.py` | the tables of the running CPython's `mimetypes`, one row per line, which its definitions read when the program first asks | CPython `Lib/mimetypes.py` |

### `libraries/platform/`

`platform`; its functions are typethon source in `libraries/platform/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/platform/library.py` | whether the running CPython names the format of its own file, `Mach-O`, in `platform()` | CPython `Lib/platform.py` |

### `libraries/pprint/`

`pprint`; the layout is typethon source in `libraries/pprint/definitions.py`, over a tree of `Node`s that holds the text and the parts of a value.

| module | stage | modeled on |
|---|---|---|
| `libraries/pprint/library.py` | `$native_pprint_node`, the call that turns a value into its tree, and `stream=f` of `pprint` and `pp` written as `f.write(pformat(...) + "\n")` | CPython `Lib/pprint.py` |
| `libraries/pprint/nodes.py` | the call of the definitions that makes the tree of a value, chosen by its type: a list, dict, set, tuple, dataclass or class of `collections` by its parts, a union or a base class by an `isinstance` test for each member or subclass, and any other value by its `repr` | CPython `Lib/pprint.py` `_dispatch` |

### `libraries/pydantic/`

Pydantic models rewritten as classes (pydantic).

| module | stage | modeled on |
|---|---|---|
| `libraries/pydantic/email_prelude.py` | before `collect_web`: `EmailStr` and `NameEmail` taken out of the pydantic imports, `EmailStr` left as a `str` that the model checks and normalizes with `$native_email_part`, and the class `NameEmail` that holds a name and an address written in typethon | pydantic `networks.py`, `email-validator` |
| `libraries/pydantic/schemas.py` | after checking, each marked `model_json_schema` text replaced by the schema `libraries/pydantic/json_schema.py` makes of the model, in pydantic's `$defs` form | pydantic `json_schema.py` |
| `libraries/pydantic/finish.py` | after checking, each model's fields with their checked types for the web stages, and the errors for a model printed with `str`, a frozen model assigned to | `rustc_hir_typeck` after-checks, pydantic `BaseModel` |
| `libraries/pydantic/imports.py` | before `libraries/pydantic/rewrite.py`: `from pydantic import X as Y` read as `X`, and each class decorated with `pydantic.dataclasses.dataclass` written as the `BaseModel` that checks the same fields, its `field(...)` defaults as `Field(...)` | pydantic `dataclasses.py` |
| `libraries/pydantic/v1_imports.py` | before `libraries/pydantic/imports.py`: an import from `pydantic.v1` or `fastapi.temp_pydantic_v1_params` refused, with the edit that imports the names from `pydantic` or `fastapi` and writes the `None` that pydantic 1 gives a field without a default | pydantic `v1/` |
| `libraries/pydantic/v1.py` | right after `libraries/pydantic/imports.py`, before module names are read: `validator`, `root_validator`, `Extra`, `class Config` and the methods of pydantic 1 that pydantic 2 keeps, each written as the form of pydantic 2 it means, and the ones refused with what to write | pydantic `deprecated/`, `_internal/_config.py` |
| `libraries/pydantic/url_prelude.py` | before `collect_web`: each name of pydantic's URL types (`HttpUrl`, `AnyUrl`, `PostgresDsn`, `RedisDsn` and the rest) a program imports into a class of its own that holds the normalized text and reads its parts, and each `Annotated[AnyUrl, UrlConstraints(...)]` into a class named for its constraints | pydantic `networks.py` |
| `libraries/pydantic/rewrite.py` | before `validate/syntax.py`: each `class M(BaseModel)` into a `@dataclass` class, each call of a model with its defaults filled in, and the `pydantic` imports removed | pydantic `_model_construction`, `rustc_ast_lowering` |
| `libraries/pydantic/v1_methods.py` | `dict`, `json`, `copy` and `parse_raw` of a model, written as source where the program calls one and the model defines none of that name | pydantic `main.py` |
| `libraries/pydantic/scan.py` | what a program does with its models, read once: the attributes and keywords it uses, the fields it changes in place and the names it updates in a copy | |
| `libraries/pydantic/support.py` | the source a program with a model gets beside its classes: `ValidationError`, `SecretStr`, the helpers of the checks and the imports they need, and the removal of an `Annotated` nothing uses any more | pydantic-core `ValidationError` |
| `libraries/pydantic/aliases.py` | `NAME = Annotated[T, AfterValidator(f), ...]` at module level, which `expand/type_aliases.py` has written into each annotation that names it, taken out of the module, and refused where `NAME` is used outside a model field | pydantic `Annotated` type aliases |
| `libraries/pydantic/annotated.py` | `AfterValidator`, `BeforeValidator` and `PlainSerializer` in the `Annotated[...]` of a model field, each written as the method a `@field_validator` or `@field_serializer` would be, calling the function, lambda or `str` method it names, and the `str_to_lower`, `str_to_upper`, `str_min_length` and `str_max_length` of `model_config` as the checks of each `str` field | pydantic `functional_validators.py`, `functional_serializers.py` |
| `libraries/pydantic/calls.py` | `Model.model_construct(...)` as a call that skips the checks, `Model.model_json_schema(...)` as a marked text, and `Model.model_fields` where only its keys are read | pydantic `BaseModel` |
| `libraries/pydantic/classes.py` | a model field that names a plain class of the program, refused unless the model sets `arbitrary_types_allowed`, and an annotation that reads the default of a field with the name of its type, refused with the edit that gives the type a second name | pydantic `GenerateSchema` for an arbitrary type |
| `libraries/pydantic/computed.py` | the options of `@computed_field(alias=, repr=, return_type=, title=, description=)`, and the docstring that is its description | pydantic `ComputedFieldInfo` |
| `libraries/pydantic/generics.py` | a generic model's type variables, the fields a child of `Page[int]` or `Page[T]` takes with the type argument in place of the variable, and `TypeVar(bound=BaseModel)` read as a plain type variable | pydantic `_generics.py` |
| `libraries/pydantic/held_defaults.py` | a default of a field or a private attribute that calls a function or a method, made once as a module value before the class and copied for each object where it can change, and the refusal of one whose copy is not safe, as an object with a `__del__` or an open file | pydantic-core `validators/with_default.rs` |
| `libraries/pydantic/info.py` | the `info: ValidationInfo` parameter of a `@field_validator`: `info.data["x"]`, `info.data.get("x")` and `"x" in info.data` as reads of the field `x` declared before the checked one, `info.field_name` as the checked field's name, and `info.context` as `None`, so the validator becomes a method of the model; the `values` of a `validator` is read the same way | pydantic `ValidationInfo` |
| `libraries/pydantic/specs.py` | the `include=` and `exclude=` literals of `model_dump` and `model_dump_json` read into a `DumpSpec` and replaced by its number | pydantic-core `filter.rs` |
| `libraries/pydantic/type_adapters.py` | `NAME = TypeAdapter(T)` at module level and each call of its `validate_json`, `validate_python`, `dump_json` and `dump_python` into a function of its own over `pydantic_loads` and `pydantic_dumps`, which take the title of an error from the type | pydantic `TypeAdapter` |
| `libraries/pydantic/tagged_items.py` | before decorators are applied: `Field(discriminator=...)` around a union that is an item of a list, dict or tuple, the type of a `TypeAdapter` or the body of a route, kept as a mark on the union, from which the reader of JSON and the schema take the key | pydantic `Discriminator` |
| `libraries/pydantic/source.py` | the checking `__init__` of a model, its validators, `model_copy` and JSON methods, written as source text and parsed, and the helpers that print `ValidationError` as pydantic does | pydantic-core `ValidationError` |
| `libraries/pydantic/raw.py` | `before` validators that take `Any`, and the error for one that takes another type than its field: the argument of a typed call as its JSON value or the error that writes one, `$native_model_read`, which reads what the validators return as the type of the field and notes each error, the methods that give a `before` `model_validator` its data, and the refusals of the forms that hold no JSON value | pydantic-core `validators/function.rs` |
| `libraries/pydantic/details.py` | in a program that reads `errors()`, `error_count()`, `json()` or `title` of a caught `ValidationError`, or whose validators may read another model: the class that holds them, the calls that record each failed check as JSON beside its line of text, and the errors of a `ValidationError` that a validator lets through, each under the place of the validated value, over `runtime/json/details.h` | pydantic-core `ValidationError.errors` |
| `libraries/pydantic/extra.py` | `extra="allow"`: the hidden field `model_extra` of a model, `__pydantic_extra__` read as it, and the keywords of a call that name no field gathered into it | pydantic `BaseModel.__pydantic_extra__` |
| `libraries/pydantic/given.py` | a model given whole to a class of another library's `ModelKind`, which reads its values again, refused where they do not hold all of it, with the edit that writes the values as a dict | pydantic-settings `InitSettingsSource` |
| `libraries/pydantic/checks.py` | the statements of that `__init__` that check one value: the limits of a number, a text or a container, a pattern, an email address and the whitespace around a text; and the loops that check each item of a container whose items have a limit, with the place of the item in the error | pydantic-core `validators/` |
| `libraries/pydantic/fields.py` | what `Field(...)`, `Annotated[...]` and `model_config` say about a model, read once into plain data, and `ModelKind`, a base class for models that another library adds | pydantic `FieldInfo`, `ConfigDict` |
| `libraries/pydantic/types.py` | `PositiveInt`, `NonNegativeInt` and the other limit aliases, `conint`, `confloat`, `constr`, `conlist` and `conset`, and an `Annotated[T, Field(...)]` beside `None`, read as the plain type and the `Field(...)` limits they stand for, on a model field and on a route parameter, a limit on an item of a container written as the name that `libraries/pydantic/limits.py` gives that type, and the same names as the plain type everywhere else | pydantic `types.py`, `annotated_types` |
| `libraries/pydantic/limits.py` | the limits that `Field(...)` may hold, read into plain numbers and texts; and the name of an `int`, `float` or `str` with limits inside a container, as in `list[PositiveInt]`, which holds the type and its limits, so the checker reads it as that type while the JSON reader, the schema and the checks of `__init__` find the limits | pydantic `annotated_types` |
| `libraries/pydantic/json_schema.py` | the JSON Schema of each type, field and model, in validation and serialization mode, with the `$ref` names, the `-Input`/`-Output` split of a model whose two schemas differ and the order of keys pydantic gives | pydantic `json_schema.py` |
| `libraries/pydantic/library.py` | what pydantic gives the compiler: its stages, what follows type checking, the tables the C of a model needs, and `tt_model_matches`, the check of a field's `pattern` by the same `tt_regex_search` the JSON reader calls, for a program that builds such a model | pydantic-core `validators/` |
| `libraries/pydantic/crossing.py` | how the models of a program cross JSON: the forms of `EmailStr`, `NameEmail`, `SecretStr` and the URL types, and the tables they and `include=` need | pydantic-core `validators/` |
| `libraries/pydantic/attributes.py` | the reader of an object as another model, made for each pair of result type and `response_model`: the tree of what the model's fields take from the attributes and properties of the object, which the JSON reader of the model then checks; an object that already is of the class, or of a subclass, is handed over whole | pydantic-core `input/input_python.rs` `from_attributes` |
| `libraries/pydantic/email_tables.py` | the character classes that `text/email.h` reads and the lower-case pairs that `server/weburl.h` maps a host with, from the running CPython, each placed before its header where a program needs it | `email-validator` `syntax.py`, `validate_email.py` |
| `libraries/pydantic/url_types.py` | the constraints of each URL type (schemes, length, default host, port and path, whether it takes several hosts) and the names of the classes that stand for them, read by the JSON stage, the OpenAPI schema and the parameter kinds | pydantic `UrlConstraints` |

### `libraries/pydantic_settings/`

`pydantic_settings`.

| module | stage | modeled on |
|---|---|---|
| `libraries/pydantic_settings/library.py` | `BaseSettings` as a `ModelKind`, which the record hands to pydantic in `extends`, and the function that reads a `.env` file with `dotenv` | |
| `libraries/pydantic_settings/forms.py` | a `BaseSettings` class and its `SettingsConfigDict`: the typethon source of the object that gathers a settings model's JSON from the environment variables and the files, the method each class gets that lists its variables, and `Settings(...)` as `Settings.model_validate` of that JSON with the keywords merged over it | pydantic-settings `EnvSettingsSource`, `DotEnvSettingsSource` |

### `libraries/functools/`

`functools`.

| module | stage | modeled on |
|---|---|---|
| `libraries/functools/library.py` | what `functools` gives the compiler: the definition `reduce` with a first value calls, the names that work in one form only, and `cached_property` refused | CPython `Lib/functools.py` |
| `libraries/functools/partials.py` | each `partial(f, ...)`, with the bound values that may change worked out where it stands: `name = partial(f, ...)` whose every use is seen as the call each use means; of a function of the program otherwise as a `def name` that calls it; given no more arguments, as a function without parameters, also where branches give `name` different ones; one passed where the number of arguments is known, as to `key=`, `map` or a `Callable[...]`, as a lambda; and the error that writes the `def` for the rest | Rust closures |
| `libraries/functools/uses.py` | where a name is read and what each place gives it: the scope that holds it, whether it may change, whether an assignment always runs before a read, and the number of arguments a place passes to a function | `rustc_hir_typeck::closure` |
| `libraries/functools/forms.py` | a `partial` of literals or variables that stands anywhere else as a lambda, and a `@cache` or `@lru_cache` function as a wrapper over a table of its results and the function itself | Rust `macro_rules!` expansion |
| `libraries/functools/ordering.py` | `@total_ordering` as the `__le__`, `__gt__` and `__ge__` that `functools` builds from `__lt__` and `==` | CPython `Lib/functools.py` |

### `libraries/getpass/`

`getpass`; its functions are typethon source in `libraries/getpass/definitions.py`, over the terminal calls of `runtime/system/fs.h`.

| module | stage | modeled on |
|---|---|---|
| `libraries/getpass/library.py` | what `getpass` gives the compiler: the definition a `getpass` with `stream=` calls, the file classes it shares with `io`, and `echo_char` refused | CPython `Lib/getpass.py` |

### `libraries/gzip/`

`gzip`.

| module | stage | modeled on |
|---|---|---|
| `libraries/gzip/library.py` | what `gzip` gives the compiler: what the running CPython writes into a header, what it shares with `zlib`, `struct` and `io`, and the definition `compress` without `mtime` calls | CPython `Lib/gzip.py` |
| `libraries/gzip/forms.py` | which definition a `gzip.open` or a `GzipFile` calls, for text, bytes or a buffer, and the modes and options refused | CPython `Lib/gzip.py` |

### `libraries/heapq/`

`heapq`.

| module | stage | modeled on |
|---|---|---|
| `libraries/heapq/library.py` | what `heapq` gives the compiler: the definition `nsmallest` and `nlargest` with a key call |  |

### `libraries/html/`

`html` and `html.parser`, whose functions and class are typethon source in the one file `libraries/html/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/html/library.py` | what `html` and `html.parser` give the compiler: one record for each module over the same definitions, with the entity table of the running CPython's `html.entities` and the texts of the references 128 to 159 | CPython `Lib/html/__init__.py`, `Lib/html/parser.py`, `Lib/html/entities.py` |

### `libraries/http_server/`

`http.server`; its classes are typethon source in `libraries/http_server/definitions.py`, over the blocking sockets of `runtime/server/blocking.h`.

| module | stage | modeled on |
|---|---|---|
| `libraries/http_server/library.py` | the record: the typed calls of `server/blocking.h`, the classes that are handles, the pages and names read from the running CPython, and `ThreadingHTTPServer` refused with the edit that writes `HTTPServer` | CPython `Lib/http/server.py`, `Lib/socketserver.py` |
| `libraries/http_server/forms.py` | for each class that extends a handler, the method that calls its `do_GET` and the others, its own and those of its mixins, by the name of the request; `*args, **kwargs` that a constructor, a function or a lambda only hands on to a handler written as the three parameters they stand for, and `partial(Handler, k=v)` as such a lambda; and a class that extends `HTTPServer` refused | CPython `Lib/http/server.py` `handle_one_request` |

### `libraries/importlib_metadata/`

`importlib.metadata` in an extension module; its class and function are typethon source in `libraries/importlib_metadata/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/importlib_metadata/library.py` | the call of `system/package_version.h` that asks `importlib.metadata` of the running Python; a program has its versions written in by `resolve/package_versions.py` before | CPython `Lib/importlib/metadata/__init__.py` |

### `libraries/inspect/`

`inspect`; `cleandoc` is typethon source in `libraries/inspect/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/inspect/library.py` | the names refused, each with its reason and what to write | CPython `Lib/inspect.py` |

### `libraries/io/`

`io`, and the files that a program passes on.

| module | stage | modeled on |
|---|---|---|
| `libraries/io/library.py` | what `io` gives the compiler: the names only its source writes for the runtime's files, and the generator that a `for` over a `TextIO` or `BinaryIO` calls | |
| `libraries/io/forms.py` | `TextIO`, `BinaryIO` and `IO[...]` of `typing` read as the classes of `io`; and `open(...)` and `sys.stdout` that are passed, returned or stored, written as `io.text_file(...)` or `io.byte_file(...)`, which put the file in an object. One whose methods alone are called in the function that opened it stays a file of the runtime | Rust `Box<dyn Write>` beside `File`, escape analysis |
| `libraries/io/definitions.py` | the bases `TextIO` and `BinaryIO`, `StringIO`, each of whose methods first takes the text that `redirect_stdout` left for it, `BytesIO`, and the two classes that hold a file of the runtime | CPython `Lib/_pyio.py` |

### `libraries/itertools/`

`itertools`.

| module | stage | modeled on |
|---|---|---|
| `libraries/itertools/library.py` | what `itertools` gives the compiler: the definition the arguments of `islice`, `accumulate`, `zip_longest`, `chain`, `groupby` and `product` pick, `tee` in its one form, the counts and bounds checked where the call stands, and the refusal of more inputs than those have | CPython `Modules/itertoolsmodule.c` |
| `libraries/itertools/iterators.py` | `islice` of an iterator (a generator call, a name that holds one, `iter(xs)`, `count()`, `zip`, `range`) where it is read, as a `zip` of the picks and the iterator, so the iterator goes on after it; `a, b = tee(xs)` as one iterator over `xs` for each name; and a `count()` that a field or a module value keeps as an object of the class `count_object` | CPython `Modules/itertoolsmodule.c`, `rustc_ast_lowering` |

### `libraries/json/`

`json` and the class behind `Any`.

| module | stage | modeled on |
|---|---|---|
| `libraries/json/library.py` | the typed C functions that read and change the tree behind an `Any`, and the headers of JSON; an `Any` crosses into Python as the values `json/python.h` reads and makes | CPython `Modules/_json.c` |
| `libraries/json/calls.py` | the types `json.dumps` writes, and `default=` called for one that it does not | CPython `Lib/json/encoder.py` |
| `libraries/json/forms.py` | `typing.Any` and the `json` module: the class `JsonValue` that holds the tree of a parsed JSON value (`runtime/json/any.h`: 16 bytes a value, its lists and objects counted and copied before a change), written in typethon and added once to a program that names `Any`, imports `json`, calls `model_dump`, `model_validate` or `Model(**x)`, or serves requests, and each `json.dumps` and `json.loads` call as a call of its functions; the checker converts a typed value to it and it to a typed value with `typeck/any_conversions.py`'s `json_conversion`, `libraries/json/any_values.py` writes the C of each conversion | pydantic `JsonValue`, CPython `json` |
| `libraries/json/hooks.py` | `json.loads` and `json.load` with `object_hook=`, `object_pairs_hook=`, `parse_float=`, `parse_int=` or `parse_constant=`: each hook as a function value over the text or the pairs it is given, and the reader in typethon that calls them while it reads, as CPython does; where the text is no JSON it has the C reader raise the error. A program without a hook keeps the C reader | CPython `Lib/json/scanner.py`, `decoder.py` |
| `libraries/json/codec.py` | for each type that crosses the web boundary, the C that reads it from a parsed JSON tree with pydantic's lax conversions, messages and error locations, reads it from text and writes it as JSON; a type of a library brings its own as the `JsonRules` of its rules | pydantic-core validators and serializers |
| `libraries/json/stages.py` | the C that runs the `before` validators of a field or a model that take `Any`, each over the JSON tree the one before it returned, around the C that reads the last tree | pydantic-core `validators/function.rs` |
| `libraries/json/names.py` | the name and the C signature of the functions that read, check and write each type as JSON, and the label pydantic gives a type in the location of an error | pydantic-core `Validator::get_name` |
| `libraries/json/support.py` | what a program that crosses JSON gets beside its functions, from the `JsonUse` each call left: the C of its classes' readers and writers, the functions that run their validators, the text of a `ValidationError`, and one function per type read from or written as a text | pydantic-core `SchemaValidator`, `SchemaSerializer` |
| `libraries/json/any_values.py` | the C of the conversions between a typed value and the tree of an `Any`, and of a model read from or written as a text | |
| `libraries/json/trees.py` | the C that makes the tree of an `Any` from a typed value, one function per type | |
| `libraries/json/typed_dicts.py` | the C that reads and writes a `TypedDict` as JSON, with its keys in the order they were set | CPython `Modules/_json.c` |
| `libraries/json/crossing.py` | how a class crosses JSON, as data: its fields with their keys, limits, defaults and functions, which `libraries/pydantic/finish.py` fills for a model and `support.py` for a plain class; `Form`, the C that reads, writes and counts a class of its own form such as a URL or a secret; and `JsonUse`, what a call asks to be read or written | pydantic-core `core_schema` |
| `libraries/json/dump_specs.py` | the C tables of each `DumpSpec` and the functions that pick the entry a field's name leads to while a model is written | pydantic-core `filter.rs` |

### `libraries/locale/`

`locale`; its functions are typethon source in `libraries/locale/definitions.py`, over `system/locale.h`.

| module | stage | modeled on |
|---|---|---|
| `libraries/locale/library.py` | the numbers of the categories from the running CPython, the two typed C functions, and the names refused with what to write | CPython `Lib/locale.py`, `Modules/_localemodule.c` |
| `libraries/locale/forms.py` | before the library is added: `setlocale` refused where CPython would then print another text than typethon, which is where the program writes or reads the name of a day or a month, and in an extension module | |

### `libraries/logging/`

`logging`.

| module | stage | modeled on |
|---|---|---|
| `libraries/logging/library.py` | what `logging` gives the compiler: its two stages, the check of each logger call, `Logger` and `Handler` as handles shared freely, and the C functions that keep the `sys.stdout` of a handler, name the running thread, write a line and format a time | CPython `Lib/logging/__init__.py` |
| `libraries/logging/forms.py` | `logging.handlers.RotatingFileHandler` read as a name of `logging`; then each handler class as the function that makes one, `sys.stdout` and `sys.stderr` as numbers, `logging.info(...)` as a call of the root logger, `getattr(logging, name, default)` as the level of that name, `__name__` as the name of the file's module; the check of a format written out, and the refusal of a traceback that would go anywhere but stderr | CPython `Lib/logging/__init__.py`, `rustc_ast_lowering` |
| `libraries/logging/loggers.py` | each call of a logger by its type: the level, and the message as the f-string that its template and values mean | CPython `Lib/logging/__init__.py` |
| `libraries/logging/definitions.py` | loggers, handlers, formatters and records in typethon: the tree of loggers and the handlers are module values, and a `Logger` or `Handler` holds its number in them | CPython `Lib/logging/__init__.py`, `Lib/logging/handlers.py` |

### `libraries/math/`

`math`.

| module | stage | modeled on |
|---|---|---|
| `libraries/math/library.py` | what `math` gives the compiler: its functions, its constants and the names it refuses with a reason |  |
| `libraries/math/table.py` | the C, result and argument kinds of each function of `math` that takes numbers | CPython `Modules/mathmodule.c` |
| `libraries/math/check.py` | the types a call of `math` takes, with the lists of `prod`, `fsum` and `dist` | `rustc_hir_typeck::callee` |
| `libraries/math/forms.py` | before decorators are applied: a generator, a set, a tuple, a `range` or a view of a dict that `fsum` or `prod` is given, as `list(...)` of it | `rustc_ast_lowering` |
| `libraries/math/emit.py` | the C of a call of `math` | CPython `Modules/mathmodule.c` |

### `libraries/operator/`

`operator`.

| module | stage | modeled on |
|---|---|---|
| `libraries/operator/library.py` | `itemgetter` and `attrgetter` of literals as lambdas | Rust `macro_rules!` expansion |

### `libraries/os/`

`os` and `os.path`.

| module | stage | modeled on |
|---|---|---|
| `libraries/os/library.py` | what `os` gives the compiler | |
| `libraries/os/table.py` | the table of the calls of `os` with their types and C, and its constants | CPython `Modules/posixmodule.c` |
| `libraries/os/environment.py` | in a program: `os.environ[k] = v`, `os.environ[k] += v`, `del os.environ[k]`, `setdefault`, `pop` and `update` as calls of typethon functions over `setenv` and `unsetenv` | CPython `Lib/os.py` `_Environ` |
| `libraries/os/rewrite.py` | `os.environ[k]` and `k in os.environ` as calls, and `os.path.join` of more parts as nested calls | `rustc_ast_lowering` |
| `libraries/os/forms.py` | `posixpath` read as `os.path`; `os.environ` where a copy of it is read, `os.walk`, `os.scandir`, `os.stat`, `os.lstat`, `os.DirEntry`, `os.stat_result`, `os.execv` and its kin, `os.get_terminal_size` and `os.terminal_size`: each written as the function or class of the typethon source that stands for it, added after the imports of a program that names it; a `for` over `os.walk` whose body reads the list of folders written as a `while` that hands the list back before the next step, so changing it prunes the walk; `onerror=` and a call whose items are not read on the spot refused | CPython `Lib/os.py` `walk`, `Modules/posixmodule.c` |

### `libraries/pathlib/`

`pathlib`; the methods of `Path` and `PurePath` are typethon source in `libraries/pathlib/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/pathlib/library.py` | `Path` and `PurePath` as distinct types over `str`: their properties, their `/`, what they refuse and why, and the calls that make one of a text already normal | CPython `Lib/pathlib.py` |
| `libraries/pathlib/forms.py` | before everything else: `p.open(...)` into `open(p, ...)`, a loop over `p.walk()` into one over `os.walk` whose folders are paths, and `PosixPath` and `PurePosixPath` read as `Path` and `PurePath` | `rustc_ast_lowering` |
| `libraries/pathlib/texts/definitions.py` | the text of a path taken apart, joined, compared with a base and matched, with the messages of the running CPython | CPython `Lib/pathlib.py`, `Lib/posixpath.py` |
| `libraries/pathlib/folders/definitions.py` | the names in a folder, which `glob` and `shutil` also read | CPython `Modules/posixmodule.c` `os.listdir` |
| `libraries/pathlib/patterns/definitions.py` | one name matched with a pattern of `*`, `?` and `[...]`, which `fnmatch`, `glob` and `ignore_patterns` of `shutil` also read | CPython `Lib/fnmatch.py` |

### `libraries/random/`

`random`.

| module | stage | modeled on |
|---|---|---|
| `libraries/random/library.py` | the table of the calls of `random` with their types and C | CPython `Lib/random.py` |
| `libraries/random/picks.py` | `random.choice`, `shuffle` and their kin over a list whose items cannot be shared, written as the index they pick and the item it reads | `rustc_ast_lowering` |
| `libraries/random/objects.py` | `random.Random` and `from random import Random`: the class that stands for it, written in typethon with CPython's Mersenne Twister, seeding, `randrange`, `shuffle`, `sample` and `gauss`, added after the imports of a program that names it; `random.SystemRandom` refused | CPython `Lib/random.py`, `Modules/_randommodule.c` |
| `libraries/random/era.py` | which of CPython's versions of `randrange` the running one has | CPython `Lib/random.py` |

### `libraries/sqlite3/`

`sqlite3`.

| module | stage | modeled on |
|---|---|---|
| `libraries/sqlite3/library.py` | what `sqlite3` gives the compiler | |
| `libraries/sqlite3/forms.py` | `import sqlite3` before the web stages: removes the import, writes each `sqlite3.NAME` as the class, function or exception the prelude holds, `with conn:` as `with SqliteScope(conn):`, and puts the prelude after the imports | PyO3's module registration |
| `libraries/sqlite3/calls.py` | the packing of SQL parameters into one `bytes` and a row read as the type it is assigned to, or as an `Any` without one: which types each takes and the error for the rest | `rustc_hir_typeck` expectation |
| `libraries/sqlite3/rows.py` | the C of a program that imports `sqlite3`: the `#define`s of its exception codes, the packing of each parameter type and the check and building of each row type | |
| `libraries/sqlite3/prelude.py` | `Connection`, `Cursor`, the exception hierarchy and `connect`, written in typethon over a few native handle calls; in a program that names `sqlite3.Row`, also that class, with a cursor whose rows are all of it, and in one that loops over a cursor its `__iter__` | CPython `Modules/_sqlite` |

### `libraries/struct/`

`struct`; its exception is typethon source in `libraries/struct/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/struct/library.py` | the stage that rewrites the calls of `struct` | |
| `libraries/struct/forms.py` | `struct.pack`, `pack_into`, `unpack`, `unpack_from`, `iter_unpack`, `calcsize` and `Struct` with a format written out: the layout worked out at compile time with CPython's `struct`, and one typed function per format that reads and writes the bytes | CPython `Modules/_struct.c` |

### `libraries/subprocess/`

`subprocess`.

| module | stage | modeled on |
|---|---|---|
| `libraries/subprocess/library.py` | what `subprocess` gives the compiler: the definition `run`, `check_output` and `Popen` with `text=True` call, and `stdin=`, `stdout=` and `stderr=` of an open file as its descriptor | CPython `Lib/subprocess.py` |

### `libraries/sys/`

`sys`.

| module | stage | modeled on |
|---|---|---|
| `libraries/sys/library.py` | the calls of `sys` with their types and C, and its constants | CPython `Python/sysmodule.c` |
| `libraries/sys/rewrite.py` | `sys.argv` as `sys.$argv()`, and the refusal to change it; `reconfigure` of a stream with its options checked, and `hasattr(sys.stdout, "reconfigure")` as True; `encoding` of a stream as `"utf-8"` | `rustc_ast_lowering` |

### `libraries/tarfile/`

`tarfile`; its classes are typethon source in `libraries/tarfile/definitions.py`, over the zlib and file calls of `libraries/filesystem/library.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/tarfile/library.py` | what `tarfile` gives the compiler: the files it shares with `io`, the definition a call picks when it is given a `TarInfo` in place of a name or a file beside one, and the filter functions refused with the text to write | CPython `Lib/tarfile.py` |
| `libraries/tarfile/definitions.py` | `TarFile`, which reads every member when it opens and writes the archive when it closes, the extraction filters, `open` and `is_tarfile` | CPython `Lib/tarfile.py` |
| `libraries/tarfile/parts/definitions.py` | the exceptions, `TarInfo`, and the headers of a member read and written as the bytes of an archive: ustar, GNU long names, pax and gzip | CPython `Lib/tarfile.py` `TarInfo`, `Lib/gzip.py` |
| `libraries/tarfile/forms.py` | before decorators are applied: `open(fileobj=...)` and `is_tarfile(buffer)` as the functions that read a buffer, `with open(fileobj=buffer, mode="w") as tar` as a `try` whose `finally` writes the archive into the buffer, `TarFile.open` as `open`, `filter=tarfile.data_filter` as its text, and the modes refused | CPython `Lib/tarfile.py`, `rustc_ast_lowering` |

### `libraries/tempfile/`

`tempfile`.

| module | stage | modeled on |
|---|---|---|
| `libraries/tempfile/library.py` | what `tempfile` gives the compiler: the definition `NamedTemporaryFile` and `TemporaryFile` call for the mode written out, text or bytes, and the options refused | CPython `Lib/tempfile.py` |

### `libraries/time/`

`time`.

| module | stage | modeled on |
|---|---|---|
| `libraries/time/library.py` | the calls of `time` with their types and C, and the typed C functions over one `struct tm` in `runtime/time/struct_time.h` | CPython `Modules/timemodule.c` |
| `libraries/time/forms.py` | `gmtime`, `localtime`, `mktime`, `strptime`, `asctime`, `ctime`, `struct_time` and `strftime` with a time, each named as the function of the typethon source that stands for it, added after the imports of a program that names one; a tuple of nine written as the time becomes a `struct_time` | CPython `Modules/timemodule.c` |
| `libraries/time/source.py` | that source: `struct_time`, the checks of `strftime` and `asctime`, and the matching and dates of `strptime`, with the messages of the running CPython | CPython `Modules/timemodule.c`, `Lib/_strptime.py` |

### `libraries/tomllib/`

`tomllib`.

| module | stage | modeled on |
|---|---|---|
| `libraries/tomllib/library.py` | `tomllib.loads(text)` as `json.loads` of the JSON text its definitions make, and `tomllib.load(f)` as `loads` of `f.read().decode()`; its definitions hold the error twice, the one from CPython 3.14 on with `msg`, `doc`, `pos`, `lineno` and `colno` | CPython `Lib/tomllib/` |

### `libraries/unicodedata/`

`unicodedata`; its functions are typethon source in `libraries/unicodedata/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/unicodedata/library.py` | the typed C functions of `text/ucd_properties.h`, `text/ucd_numbers.h`, `text/ucd_names.h` and `text/ucd_normal.h`, the parts of the Hangul syllable names, the definition a call with a default picks, and `lookup` of a literal name written as its character | CPython `Modules/unicodedata.c` |
| `libraries/unicodedata/tables.py` | the C tables those headers read, made from the `unicodedata` of the running CPython for a program that uses the header | CPython `Tools/unicode/makeunicodedata.py` |

### `libraries/urllib_parse/`

`urllib.parse`.

| module | stage | modeled on |
|---|---|---|
| `libraries/urllib_parse/library.py` | what `urllib.parse` gives the compiler: the definitions that `urlencode` with `doseq` or `quote_via` and `unquote` and `unquote_plus` with an encoding or `errors` call; the quoting of a `bytes` value of `urlencode`; and `from urllib import parse, robotparser` read as an `import` of each | CPython `Lib/urllib/parse.py` |

### `libraries/urllib_robotparser/`

`urllib.robotparser`; its class is typethon source in `libraries/urllib_robotparser/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/urllib_robotparser/library.py` | which of CPython's two readings of the rules the running one has, and whether it keeps an empty query, found by asking it; and the import of `urllib.request` that `read` needs, put before the HTTP library reads the program | CPython `Lib/urllib/robotparser.py` |

### `libraries/python_packages/`

Installed Python packages that an extension module calls, over `runtime/core/packages.h`.

| module | stage | modeled on |
|---|---|---|
| `libraries/python_packages/library.py` | the record: the type of an object of a package, the hidden calls below and the function that writes an import as one | PyO3 `Bound<PyAny>` |
| `libraries/python_packages/decorators.py` | before every form of a package: a function at the top level that a package decorates as the function itself under a hidden name and the object the decorator gives, kept as a module value under the written name; the other objects such a decorator starts from or is given, and those that the metadata of an `Annotated[...]` names in a signature or in an alias, kept the same way; a function that a later line defines, which raises `NameError` when it is called too early; and the places where such a decorator is refused | CPython `Python/compile.c` `compiler_decorators` |
| `libraries/python_packages/marked_defaults.py` | the edit for a parameter whose default is an object of a package: that object in the `Annotated[...]` of its type and the plain default after it | typer `utils.py` `get_params_from_function` |
| `libraries/python_packages/forms.py` | first of all: `with pkg.manager():` and `async with` as the `try` each means, `asyncio.run` of a package's coroutine as Python's own call, a builtin such as `len` or `list` given an object of a package as a call of Python's own, an assignment to an attribute or item of one as a hidden call, and a field or method of an exception caught by a package's class as one of Python's object | CPython `Python/compile.c` `compiler_with` |
| `libraries/python_packages/emit.py` | the C of each hidden call: the arguments made Python objects, the one call of the C API, and the result read as its type or kept as an object | PyO3 `call_method1` |
| `libraries/python_packages/calls.py` | what a call may be given, which arguments are handed over, and the type of its result | `rustc_hir_typeck::callee` |
| `libraries/python_packages/told.py` | the type that a package declares for an expression: names followed through its modules, classes, methods, properties and overloads, with no answer where a part of it is unknown; whether a written type can hold it, and the type to write | mypy `checkmember.py`, `checkexpr.py` |
| `libraries/python_packages/stubs.py` | where a package declares its types, as PEP 561 orders it: a `-stubs` package, a `.pyi` file, or the `.py` files of a package with `py.typed`; each read without importing it, with the tests of the Python version decided | mypy `modulefinder.py` |
| `libraries/python_packages/objects.py` | the type of an object of a package and its conversions | |

### `libraries/uuid/`

`uuid`.

| module | stage | modeled on |
|---|---|---|
| `libraries/uuid/library.py` | the type `UUID`, its comparisons, conversions and `hex`, `UUID(...)`, `uuid4` and `uuid5`, and each `NAMESPACE_...` read as a call that gives its value | CPython `Lib/uuid.py` |

### `libraries/anyio/`

`anyio`.

| module | stage | modeled on |
|---|---|---|
| `libraries/anyio/library.py` | the stage that rewrites `anyio.sleep` | |
| `libraries/anyio/forms.py` | before everything else: `import anyio` and each `anyio.sleep(...)` written as `asyncio.sleep(...)`, and a refusal that names every other `anyio` name | anyio `_core/_synchronization.py` `sleep` |

### `libraries/argparse/`

`argparse`.

| module | stage | modeled on |
|---|---|---|
| `libraries/argparse/library.py` | the stage that reads the parsers | |
| `libraries/argparse/lower.py` | `import argparse` before the library is added: the parsers read at compile time, each `parse_args`, `parse_known_args`, `error`, `print_help` and `format_help` call rewritten to the generated functions, `args.func(args)` as a choice between the functions that `set_defaults` names, `hasattr` and `getattr` of a namespace, also by the variable of a loop over literal names as a choice between the fields, a parser passed to a function as its number, a field that only some commands require read as given where the program tests the command, `argparse.Namespace` and `argparse.ArgumentTypeError` written as the classes that stand for them; and the error with its fix, `argparse.Namespace` or `list[str]`, for an untyped parameter that takes the namespace or the command line | CPython `Lib/argparse.py`, `rustc_ast_lowering` |
| `libraries/argparse/source.py` | the tables of actions and parsers as typethon source, the program name known at run time, one class of typed fields per command line and the function that fills it from what the run-time scan found, where a field with the default `SUPPRESS` may be absent | CPython `Lib/argparse.py` `Namespace` |
| `libraries/argparse/collect.py` | the builder statements of each parser (`ArgumentParser`, `add_argument`, groups, subparsers, `parents=`, `set_defaults`), in the function that makes it, in those it is passed to, nested ones too, in a function whose parameters each call fills with constants, and in loops over literals, tables of constants, parsers and `subparsers.choices` and in an `if` over constants, given to real `argparse` objects of the running CPython, so it checks them and fills in their defaults and destinations, and removed from the program | CPython `Lib/argparse.py` |
| `libraries/argparse/subclasses.py` | a class of the program that extends `ArgumentParser`: its `error` as a function of the number of the parser that failed, which every message of that parser goes through, and its constants as a class without a base | CPython `Lib/argparse.py` `ArgumentParser.error` |
| `libraries/argparse/texts.py` | the help, usage and version texts of each parser as parts that are laid out at run time: CPython's own formatter makes them, with a subclass that records each usage, text and option before it is wrapped; and the functions that give the texts and defaults only the running program knows | CPython `Lib/argparse.py` `HelpFormatter` |
| `libraries/argparse/values.py` | the value of each argument of a builder call: a literal, a constant of the module, a text worked out from them, a text or default that only the running program knows, kept as its source with a number that stands for it, and the function or type `type=` names | `rustc_const_eval` |
| `libraries/argparse/layout.py` | the layout of those parts as typethon source: usage, texts and options wrapped to the width of the terminal | CPython `Lib/argparse.py` `HelpFormatter` |
| `libraries/argparse/flow.py` | which parser made the namespace that each variable, parameter and result of the program holds, followed through calls, so a program with several parsers gives each its own class; which parameters are given a parser, by one call or by calls with different ones; which functions a dict of functions holds, and which parameters are only ever given a namespace or the arguments of a command line; and which fields stand where a `Literal[...]` is expected, so the field of an option with `choices` gets that type | `rustc_mir_dataflow` |
| `libraries/argparse/commands.py` | which commands the namespace of each parameter may come from, followed from `set_defaults`, from tests such as `if args.command == "add":` and through calls, so a field that only some commands have, or that has another type in another command, is read as the one of its command; and the literal names a loop variable may hold | `rustc_mir_dataflow` |
| `libraries/argparse/run.py` | the run-time scan of a command line as typethon source: prefix abbreviations, `--opt=value`, clusters, `--`, negative numbers, `nargs`, sub-commands, mutually exclusive groups, the messages and exit code 2 of `ArgumentParser.error` | CPython `argparse.py` `_parse_known_args`, `consume_optional`, `_get_values` |

### `libraries/auth/`

`hashlib`, `hmac`, `secrets`, `base64`, JWT and password libraries.

| module | stage | modeled on |
|---|---|---|
| `libraries/auth/library.py` | what `hashlib`, `hmac`, `secrets`, `base64`, the gzip layer, JWT and the password libraries give the compiler | |
| `libraries/auth/imports.py` | after `libraries/auth/hashing.py`: the `jwt`, `jose`, `pwdlib`, `passlib` and `bcrypt` imports of a program, in every spelling (`import jwt`, `from jwt.exceptions import InvalidTokenError`, `from jose import JWTError, jwt`, `import x as y`): each name used is replaced by the function or class of the typethon source that stands for it, that source is added after the imports, a literal `algorithm` that is not HS256, HS384 or HS512 and a `PasswordHash` or `CryptContext` of a kind typethon lacks are rejected, and each value stored under `exp`, `iat` or `nbf` is marked for `libraries/auth/claims.py`; returns whether `JsonValue` is needed | PyJWT `api_jwt.py`, python-jose `jwt.py`, pwdlib `PasswordHash`, passlib `CryptContext`, `rustc_ast_lowering` |
| `libraries/auth/hashing.py` | the `hashlib`, `hmac`, `secrets` and `base64` imports of a program: each module written as typethon source that calls the typed C functions of `crypto/digest.h`, and each `hashlib.sha256` or `hmac.new` name in the program replaced by the function that stands for it; `blake2b` and `blake2s` with their size, key, salt and person over `crypto/blake2_hash.h` | CPython `Lib/hashlib.py`, `Lib/hmac.py`, `Lib/base64.py` |
| `libraries/auth/claims.py` | the value stored under `exp`, `iat` or `nbf` in a program with tokens: a `datetime` that goes into an `Any` is kept there with its text, as `asdict` keeps one, and any other value, or one in a typed dict, is itself | PyJWT `api_jwt.py` |
| `libraries/auth/jwt_prelude.py` | the typethon source of PyJWT and python-jose over the natives of `crypto/digest.h`: the compact signed token with PyJWT's separators and key order, `decode` with the order of PyJWT's checks (segments, header, signature, payload, `require`, `iat`, `nbf`, `exp`, `iss`, `aud`, `sub`, `jti`), its messages and its exception classes, and `encode`, which writes a `datetime` under `exp`, `iat` or `nbf` as whole seconds in its own copy of the payload | PyJWT `api_jws.py`, `api_jwt.py`, `exceptions.py`, python-jose `jwt.py` |
| `libraries/auth/password_prelude.py` | the typethon source of `bcrypt`, `pwdlib` (`PasswordHash`, `Argon2Hasher`, `BcryptHasher`) and `passlib.context.CryptContext`: the `$2b$` and `$argon2id$` strings, their parsing and the constant-time comparison, over the natives of `crypto/bcrypt.h` and `crypto/argon2.h` | bcrypt, pwdlib `password_hash.py`, passlib `context.py`, argon2-cffi |
| `libraries/auth/password_tables.py` | the tables `crypto/bcrypt.h` and `crypto/argon2.h` read, computed when a program needs them: the 1042 words of the Blowfish P-array and S-boxes, which are the hexadecimal digits of pi by Machin's formula, and BLAKE2b's initial words from the square roots of the first primes; `libraries/auth/library.py` lists each header with its table before it | OpenBSD `bcrypt.c`, `blowfish.c`, RFC 9106, RFC 7693 |
| `libraries/auth/digest_tables.py` | the tables `crypto/digest.h` reads, the SHA and MD5 constants computed from the first primes and from sines and how the running CPython's `a2b_base64` treats padding, found by calling it, which `libraries/auth/library.py` places before the header; it also lists `system/gzip_stream.h`, the deflater of a live answer behind the function pointers of `tt_deflate` | CPython `Modules/_hashopenssl.c`, `Modules/zlibmodule.c` |

### `libraries/http/`

`httpx`, `httpx2`, `requests` and `urllib.request`.

| module | stage | modeled on |
|---|---|---|
| `libraries/http/library.py` | the headers of the HTTP client (`client/http_tls.h`, which `runtime/client/connection.h` also needs, `client/http_decode.h`, `client/http_cookies.h` (the cookie store), `client/http_url.h` (an address and its parts), `client/http_client.h`, `client/http_calls.h`, and `client/http_async.h` for a send that is awaited), each with the headers it needs and its link flags | CPython `Modules/_ssl.c`, `Lib/http/client.py`, `Lib/http/cookiejar.py` |
| `libraries/http/logins.py` | the C that keeps the login object of a `requests` session in its client, of whatever class it is, lends it to one request at a time and takes it back | `requests/sessions.py` `Session.auth` |
| `libraries/http/names.py` | `http` and `http.client`, two records: the first over `libraries/http/definitions.py`, the second over that and the connections; the phrases and descriptions of `HTTPStatus` from the running CPython; and an `except` of `HTTPException` or `BadStatusLine` widened by `RemoteDisconnected`, which CPython derives from two classes | CPython `Lib/http/__init__.py`, `Lib/http/client.py` |
| `libraries/http/connections/definitions.py` | `HTTPConnection` and `HTTPSConnection` over a `socket.socket`: the lines of a request with CPython's checks, and the answer read as it comes, by its length, in chunks or to the end | CPython `Lib/http/client.py` |
| `libraries/http/definitions.py` | `HTTPStatus`, `responses`, the exceptions of `http.client`, and `HTTPMessage` and `HTTPResponse`, which `urllib.request`, `http.server` and the connections share | CPython `Lib/http/__init__.py`, `Lib/http/client.py` |
| `libraries/http/client.py` | `import httpx`, `import httpx2`, `import requests` and `import urllib.request`, before the library: refuses a program that imports both `httpx` and `httpx2`, removes the imports, writes each `httpx.NAME`, `requests.NAME` and `urlopen` as the class or function its prelude holds and `requests.codes.NAME` as its number, widens an `except ValueError` by the exceptions of `requests` that are also `ValueError`, gives `build_opener` its handlers as a list, refuses a method of a handler that no opener calls and a `verify=` that names a file, gives `httpx` the checks of a `verify=` context, refuses a name it does not have, and puts the preludes of the libraries the program uses after the imports | PyO3's module registration |
| `libraries/http/options/definitions.py` | the options after the `;` of a header such as `Content-Type`, with quotes and percent signs read, and its charset, which `email` also uses | CPython `Lib/email/message.py` |
| `libraries/http/requests_prelude.py` | `requests.get`, `Session` with its headers, cookies, login, parameters and proxies, `Response` and the exceptions, written in typethon over the same send; each verb is written twice, for `data` as a value and as `bytes`, from one table of its options | `requests/api.py`, `sessions.py`, `models.py` |
| `libraries/http/urllib_prelude.py` | `urllib.request`: `urlopen`, `Request`, `build_opener` and `install_opener`, the handlers of redirects, proxies, TLS and cookies, each a class whose few methods the opener asks, with `URLError` and `HTTPError` | CPython `Lib/urllib/request.py`, `Lib/urllib/error.py` |
| `libraries/http/sessions_prelude.py` | what the clients of `requests` and `httpx` hold between requests: the headers of a session and its cookies, each a view of the client's C state | `requests/cookies.py`, `httpx/_models.py` `Cookies` |
| `libraries/http/digest_prelude.py` | the logins of `auth=`: `HTTPBasicAuth`, `HTTPProxyAuth`, `HTTPDigestAuth` and `AuthBase` of `requests`, which is given the request before it is connected and each answer before a redirect is followed, `httpx.DigestAuth`, and what a server asked for, kept in the notes of a client of its own | `requests/auth.py`, `httpx/_auth.py` |
| `libraries/http/uploads.py` | `files=` of `requests` and `httpx`: before the types are known, each display of files written as name, content and type, with an open file read where it stands; the function that turns any other value into a list of parts, picked by its type; and the source that writes those parts as `multipart/form-data` | `urllib3/filepost.py`, `httpx/_multipart.py` |
| `libraries/http/httpx_prelude.py` | `httpx.Client`, `AsyncClient`, `Response`, `Headers`, `Cookies`, `Timeout`, `BasicAuth`, `stream`, `get` and the other verbs, and the exception tree, written in typethon with httpx's messages | `httpx/_client.py`, `_models.py`, `_exceptions.py` |
| `libraries/http/editions.py` | `httpx` and `httpx2` as two editions of one source: the text each puts into `httpx_prelude.py` and `digest_prelude.py` where they differ, as the `User-Agent`, and the functions that only `httpx2` needs, for `NO_PROXY`, long lines and the logins of another host | `httpx2/_utils.py`, `httpx2/_decoders.py`, `httpx2/_auth.py` |
| `libraries/http/prelude.py` | the typed calls of the client's C (`natives`), and the typethon source every HTTP module shares: the raw result, the encoding of parameters, forms, JSON and cookies, and the blocking and the `async` send | `httpx/_client.py`, `httpx/_urlparse.py` |

### `libraries/re/`

`re`.

| module | stage | modeled on |
|---|---|---|
| `libraries/re/library.py` | the C of a program that imports `re`: `text/regex.h`, the table of its patterns, `text/re_module.h`, which reads it, and `text/re_scan.h`, which runs a scan of a string for the prelude; for a program with patterns built at run time also `text/re_run_time.h`, `text/re_scan_made.h`, the case tables of the running CPython, `text/regex_parse.h` and `text/regex_build.h` | CPython `Modules/_sre` |
| `libraries/re/module.py` | `import re`: each call of `re` or of a pattern rewritten to the prelude function of its group count, the prelude added after the imports; a call whose pattern or flags only the running program knows goes to `libraries/re/run_time.py`; a pattern written as `bytes` goes to the prelude for `bytes` | CPython `Lib/re/__init__.py`, `rustc_ast_lowering` |
| `libraries/re/matches.py` | `m.group(1)`, `m["name"]`, `m.groups()` and `m.groupdict()` of a match whose pattern is known, written as the calls that give a `str` for a group every match has, and `a, b = m.groups()` as a tuple of known length | |
| `libraries/re/flow.py` | which patterns the match in each variable may come from, and which of its groups a test found: a walk in the order of execution that joins the branches of `if`, loops, `try` and `match` | `rustc_mir_dataflow` |
| `libraries/re/patterns.py` | each pattern, given as a literal or a module constant, compiled once with its flags, and the pattern and arguments a call of `re` names; a pattern is a `str` or a `bytes` | CPython `Lib/re/__init__.py` |
| `libraries/re/groups.py` | the groups that take part in every match of a pattern: not under a repeat that may run zero times, an alternation, a conditional group or a negative look-around | CPython `Lib/re/_parser.py` |
| `libraries/re/run_time.py` | calls of `re` whose pattern, flags or template is known only when the program runs, as calls of `$re_compiled(pattern, flags)`; which of the two preludes a program gets; and the larger one, whose `Pattern` holds a pattern number or a `bytes` of the words that `text/regex_build.h` made, whose `re.error` has `msg`, `pattern`, `pos`, `lineno` and `colno`, and which reads templates | CPython `Lib/re/__init__.py`, `_parser.py` `parse_template` |
| `libraries/re/prelude.py` | `Match`, `Pattern` and the functions that find, split and replace, written in typethon over the functions of `text/re_module.h` and `text/re_scan.h`, and the typed C functions of both preludes; `Pattern[bytes]` and `Match[bytes]` come from the same templates over `tt_rx_scan_bytes` | CPython `Lib/re/__init__.py`, `Modules/_sre` |
| `libraries/re/matcher.py` | the C text of a compiled pattern: its words as a table and the Unicode category tables its matcher reads | Rust `regex` as pydantic-core uses it |
| `libraries/re/regex_compile.py` | a pattern parsed with CPython's own parser and compiled to the words `text/regex.h` runs: groups, back references, counted and lazy repeats, atomic groups, look-around, flags, and the template of a replacement; a pattern without back references, conditional groups, look-around or atomic parts also gets a second program whose `SEEN` words name what the rest of a match depends on (the loop counts, and whether an iteration is still empty), so the matcher tries each state at each position once; a `bytes` pattern is compiled with the ASCII classes | CPython `Lib/re/_compiler.py`, `_parser.py` |

### `libraries/shutil/`

`shutil`; its functions are typethon source in `libraries/shutil/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/shutil/library.py` | `shutil.copyfileobj(a, b)` as `b.write(a.read())`, the refusals of an archive that is not a zip and of the handlers of `rmtree`, and the names its archives share with `zipfile` | CPython `Lib/shutil.py` |

### `libraries/signal/`

`signal`.

| module | stage | modeled on |
|---|---|---|
| `libraries/signal/library.py` | what `signal` gives the compiler | |
| `libraries/signal/forms.py` | `import signal`: each signal as a member of the `IntEnum` `Signals`, `raise_signal` and `signal.signal` with `SIG_IGN` or `SIG_DFL` as calls of `runtime/system/signals.h`, which in a module calls `signal.signal` of Python, and a function as the handler refused | CPython `Lib/signal.py`, `Modules/signalmodule.c` |

### `libraries/smtplib/`

`smtplib`.

| module | stage | modeled on |
|---|---|---|
| `libraries/smtplib/library.py` | the names it shares with `socket`, `ssl` and `email`, over whose calls its definitions connect, read lines and start TLS; the maker that `SMTP` and `SMTP_SSL` call; and `sendmail` of one address | CPython `Lib/smtplib.py` |
| `libraries/smtplib/definitions.py` | the commands of SMTP, the logins, `sendmail`, `send_message` and the exceptions | CPython `Lib/smtplib.py` |

### `libraries/socket/`

`socket`: blocking sockets and the names and addresses of hosts, which are typethon source in `libraries/socket/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/socket/library.py` | the typed calls of `runtime/client/connection.h`, one blocking socket that `smtplib`, `ssl` and `http.client` also use, with its deadline, its TLS and, for each reader of it, a buffer of its own; the constants of the running CPython's system; and the definition that an address of a path or of four parts picks, and `getaddrinfo` by the family written in the call | CPython `Modules/socketmodule.c` |
| `libraries/socket/forms.py` | before the library is added: `socket.error` and `socket.timeout` as `OSError` and `TimeoutError`, and the default timeout refused in an extension module; in a program `runtime/system/sockets.h` holds it, and new sockets, `urlopen`, `smtplib` and `runtime/server/blocking.h` read it | CPython `Lib/socket.py` |

### `libraries/ssl/`

`ssl`: the context that `smtplib`, `urllib.request`, `http.client` and `httpx` take, with its `wrap_socket`, which is typethon source in `libraries/ssl/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/ssl/library.py` | `_create_unverified_context()` as its definition, and the names of `ssl` refused with what to write | CPython `Lib/ssl.py` |

### `libraries/sqlmodel/`

`sqlmodel`.

| module | stage | modeled on |
|---|---|---|
| `libraries/sqlmodel/library.py` | the stage that rewrites tables and sessions, and `Field` as a call whose constants are written out | |
| `libraries/sqlmodel/lower.py` | `from sqlmodel import ...` before `collect_sqlite`: each `SQLModel` class becomes a `BaseModel` without its `table=True` and SQL-only `Field` keywords, the columns of each table are read from its merged fields, and the generated code is put in the module | SQLModel `main.py` `SQLModelMetaclass` |
| `libraries/sqlmodel/sites.py` | each call that reaches a session, `session.get`, `session.exec`, `session.add`, `session.delete`, `session.refresh`, `create_engine` and `SQLModel.metadata.create_all`, written as a call of the generated functions; a query kept in a variable is an object of the class `SqlQuery`, which each step copies and extends | SQLAlchemy `orm/session.py` |
| `libraries/sqlmodel/changes.py` | the error for an object of the session that is changed and not given to `session.add` before the change is needed: a walk over each function in the order it runs, which keeps the objects that a query gave or that were added, with the last change of each, also by a method or a function that takes it as `inout`; a change made in a loop over a list belongs to the list, until a later loop over the whole list adds its objects | `rustc_mir_dataflow`, SQLAlchemy `orm/session.py` `dirty` |
| `libraries/sqlmodel/query.py` | a `select(Hero).where(...).order_by(...).offset(...).limit(...)` chain as SQL text with `?` marks and the expressions bound to them, worked out at compile time; and a query kept in a variable, or a chain that starts at one, as the calls of `SqlQuery` that hold the text of each step | SQLAlchemy `sql/elements.py` operators, `sql/compiler.py` |
| `libraries/sqlmodel/source.py` | the typethon source of `Session`, `SqlQuery` and `create_engine`'s engine, and for each table the methods `sql_add`, `sql_refresh`, `sql_delete` and the functions that run a query and read its rows into the class | SQLAlchemy `orm/session.py`, `orm/loading.py` |
| `libraries/sqlmodel/tables.py` | a table's columns, their SQL types, primary key, index, unique and foreign key, the order tables are created in, and the `CREATE TABLE` and `CREATE INDEX` text | SQLAlchemy `schema.py`, `sqltypes.py` |

### `libraries/warnings/`

`warnings`.

| module | stage | modeled on |
|---|---|---|
| `libraries/warnings/library.py` | the stage, and the classes of its source that are shared freely | |
| `libraries/warnings/forms.py` | before the library is added: each `warnings.warn` with its category made and its file, line, source line and module written out, each filter as a function that tests a warning, `catch_warnings(action=...)` as its filter, and `w.category` of a record read from its message | CPython `Lib/warnings.py`, `Python/_warnings.c` |
| `libraries/warnings/callers.py` | the functions that warn with `stacklevel=2`: each takes the place of its call as a hidden keyword that every call of it passes, and one whose callers cannot all be found is refused | Rust `#[track_caller]` |

### `libraries/xml/`

`xml.etree.ElementTree` and `xml.sax.saxutils`, whose functions and classes are typethon source in the one file `libraries/xml/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/xml/library.py` | what the two modules give the compiler: one record for each over the same definitions, the HTML tags and white space of the running CPython, and the definition a call picks for `bytes`, a tree or a default | CPython `Lib/xml/etree/ElementTree.py`, `Lib/xml/sax/saxutils.py` |
| `libraries/xml/forms.py` | before decorators are applied: each `iter`, `iterfind`, `findall` and `list(element)` as a list of positions and `at_spot`, which lends the element at one of them, so a loop may change the tree; `remove` by the number of the element; `parse` and `write` of an open file as its `read` and `write` | `rustc_ast_lowering` |
| `libraries/xml/holders.py` | which names, fields and results of a program hold an element, a list of them or an open file, read from annotations and assignments | `rustc_mir_dataflow` |
| `libraries/xml/definitions.py` | `Element`, `ElementTree`, the search along a path, the builder of a tree and the writers of XML, HTML and text | CPython `Lib/xml/etree/ElementTree.py`, `ElementPath.py` |
| `libraries/xml/parts/definitions.py` | the grammar: tags, references, comments, the XML declaration and the document type, with the errors and positions of expat | expat `xmlparse.c`, `xmltok_impl.c` |
| `libraries/xml/names/definitions.py` | the characters that may start a name and stand in one | expat `nametab.h` |
| `libraries/xml/paths/definitions.py` | the steps of a path, and `Spots`, the elements found: each as its parent and its place there, so a deep tree takes memory by its size | CPython `Lib/xml/etree/ElementPath.py` |

### `libraries/zipfile/`

`zipfile`; its classes are typethon source in `libraries/zipfile/definitions.py`, over the zlib and file calls of `libraries/filesystem/library.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/zipfile/library.py` | what `zipfile` gives the compiler: the letters of code page 437 read from the running CPython, the error it shares with `zlib`, and the definition a call picks when it is given a `ZipInfo` in place of a name | CPython `Lib/zipfile/__init__.py` |
| `libraries/zipfile/definitions.py` | `ZipInfo`, `ZipExtFile`, `ZipFile` and the forms of them that a call picks | CPython `Lib/zipfile/__init__.py` |
| `libraries/zipfile/parts/definitions.py` | the exceptions, the numbers and names as the bytes of an archive, its dates and compression | CPython `Lib/zipfile/__init__.py` |
| `libraries/zipfile/forms.py` | before decorators are applied: `z.open(...)` of an archive as a function that makes a `ZipExtFile`, `ZipFile(buffer)` and `is_zipfile(buffer)` as the functions that read a buffer, and `with ZipFile(buffer, "w") as z` as a `try` whose `finally` writes the archive into the buffer | CPython `Lib/zipfile/__init__.py`, `rustc_ast_lowering` |

### `typeck/`

Types and use modes of every expression, as side tables (`rustc_hir_typeck`, Clang `lib/Sema`). The checker is one state, `FnCtxt`,
and functions over it, `infer_BinOp(cx, e, ...)` in the file of its job; the rows stand highest first, and a module imports only
the modules below it.

| module | stage | modeled on |
|---|---|---|
| `typeck/check.py` | the checker: collects classes, constants and signatures, checks each function body once, fills `Entries`, and gives the typed program, with the generic functions and classes beside those that are compiled; a method a subclass inherits is checked only when something calls it | `rustc_hir_typeck` |
| `typeck/statements.py` | the table from each kind of statement to its function, and `if`, `while`, `assert`, `break`, an annotated assignment and an expression that stands alone | `rustc_hir_typeck::fn_ctxt::checks` `check_stmt` |
| `typeck/stores.py` | assignments to a tuple, field, element, slice or property, swaps, where two places that may be one and hold values that never change are stored one after the other, a tuple target with a property or a checked field of a model as one store after the other, `x += v` and `del`, with the objects and keys a statement names twice worked out once, and `x += v` as a call of the `__iadd__` of its class | `rustc_hir_typeck::expr` `check_expr_assign` |
| `typeck/raising.py` | `try` and its handlers, `raise` and its cause | CPython `Python/compile.c` `compiler_try` |
| `typeck/patterns.py` | which values each `case` of a `match` covers: a pattern's type, a value no case covers, a case earlier cases cover and the union members that reach the last case, by the usefulness algorithm; a case stands from its word `case` to the end of its body in the written source, for the edit that takes it out or adds one after it | `rustc_pattern_analysis` |
| `typeck/loops.py` | `for` loops: how the loop variables bind to what the iterable gives, through `zip`, `enumerate` and tuples | |
| `typeck/expressions.py` | the table from each kind of expression to its function, the conversion of a value to the type its place expects, what a condition may test, and constants, names, `:=`, `and`, `or` and `if` expressions | `rustc_hir_typeck::expr` |
| `typeck/fstrings.py` | each field of an f-string: its conversion, whether its type can be shown, and its format spec: one written out is read here, one with fields of its own or held in a variable becomes a call of `runtime/objects/format_spec.h`, and an object with `__format__` is given the text | `rustc_builtin_macros::format` |
| `typeck/joined_lists.py` | `xs + ys`, `xs[:i] + xs[i + 1:]` and `[*xs, y]` that are only read, as `for x in xs + ys`: a list that borrows the items of both and copies none | Rust `Iterator::chain` |
| `typeck/displays.py` | list, set, dict and tuple displays and comprehensions, a display with `*` or `**` as steps that add each part to the new value; tuples of differing lengths in one display as `tuple[T, ...]`, one fix that makes each whole number a float where the others are; and a list filtered into its own name, `xs = [x for x in xs if x.ok]`, as the numbers of the items to keep, by which `mir/build_displays.py` moves them into a new list | `rustc_hir_typeck::expr` `check_expr_array` |
| `typeck/operators.py` | operators, comparisons and `in` | `rustc_hir_typeck::op` |
| `typeck/blocks.py` | a block of statements: each one checked on its own, so an error poisons the names it would have bound and the next is checked, as is the body of an `if` or `while` whose test failed, and what is known of a variable after a branch or a loop | `rustc_hir_typeck::fn_ctxt::checks` `check_block_with_expected` |
| `typeck/attributes.py` | a field, property, element, slice or enum member that an expression reads, and the borrow or copy it gives | `rustc_hir_typeck::expr` `check_expr_field`, `check_expr_index` |
| `typeck/first_uses.py` | the type of a local list, dict, set or library container made empty, found from every later use of its name, also below its keys, as `groups[k] = []` and `groups[k].append(v)`, `groups.setdefault(k, []).append(v)`, `defaultdict(list)` and the other parts of a display it is spread into, `{**d, "a": 1}`, show, through a second name such as `row = groups[k]`, for a display of empties such as `{"even": [], "odd": []}`, and inside a nested function that fills the table before the function around it does; the same for a field and a module table that a function fills through `self.x` or its name, looked at before the function is checked | rustc inference variables, mypy `partial types` |
| `typeck/any_copies.py` | which lists, dicts and objects move into an `Any` and which `Any` moves into a typed list or dict, and the error for a typed copy of an item of an `Any` that is changed in place, or whose source is | `rustc_hir_typeck::expr_use_visitor` |
| `typeck/lasting_copies.py` | the same for the copies that the checker proposes before MIR exists: at the end of the check, a copy of values of one type stays an edit only when no function of the program changes such a value where another name may still show it | clippy `redundant_clone`, the other way round |
| `typeck/callee.py` | a call expression: what stands before the parentheses, and the table from each builtin to its function | `rustc_hir_typeck::callee` |
| `typeck/other_defaults.py` | `d.get(k, other)` whose default has another type than the values, read as the union of both, and `d.get(k, [None])[0]` as the first item or `None` | mypy `join.py` |
| `typeck/union_members.py` | a method called on a union, or a field read from one, that every member has: the call written once for each member behind an `isinstance` test | mypy `checkmember.py` `analyze_union_member_access` |
| `typeck/attribute_calls.py` | a call through an attribute, `x.f(...)`: a function of a module, a static method, a method of a class, a method of a library's type or of a builtin type, with the table from each builtin type to its methods; and `append`, `update` or `add` on a list, dict or set made empty, which gives it its item type | `rustc_hir_typeck::method` |
| `typeck/generic_constructors.py` | a call of a generic class that leaves out the type arguments: each is read from the type the place expects or from the arguments, and the object is made from the copy of the class for them; and the same for a static or class method called on the bare class, where the method names a type variable | `rustc_hir_typeck::callee`, `rustc_infer` unification |
| `typeck/filled_objects.py` | the edit for an object of a generic class made without its type, as `self.pending = deque()` or `queue = asyncio.Queue()`: the type variable from what the methods of the variable, or of the field wherever the program reads it, are given, `T | None` where one is given None | rustc inference variables |
| `typeck/named_calls.py` | a call of a function, class, enum, exception or `NewType` by its name: its parameters, the arguments bound to them and checked, and the object a class without `__init__` makes; `invoke`, which binds and checks the arguments, also serves the calls of methods | `rustc_hir_typeck::callee` `confirm_builtin_call` |
| `typeck/inferred_params.py` | the error for each type a program leaves out and the fix that writes it: a parameter from what its calls pass, its default and what `typeck/param_uses.py` finds, a result from the body, or beside another error of the body `None` where it gives no value and the type of the literals where every `return` gives one, a field of `__init__` from what is stored, there or in another method; a parameter of an override from the method it overrides, and one of a function passed as a value from the `Callable[...]` that takes it; an `int | float` where the calls pass both and the body tests for one of them or only shows the value; `Any` for a `**kwargs` handed on whose values are of several types, `int` and `float` among them, so no call is rewritten; where none of these tells it, a guess for every such parameter of the program at once, from its callers and its body, repeated while a guess leads to another, so one run writes them all as unsafe fixes; a guess fits every call whose type is known, as `tuple[int, ...]` fits tuples of two lengths and `list[Base]` lists of two subclasses, is `Any` where the calls of a program with JSON pass JSON values of several kinds, and is not made where no one type fits; a function with an untyped parameter is not checked until the type is written | TypeScript `--noImplicitAny` and its quick fix "infer from usage" |
| `typeck/generics.py` | calls of generic functions and methods: the type each argument, function value and packed `*args` or `**kwargs` gives each type variable, and the copy of the function lowered, resolved and checked for those types, so later stages see only plain functions | rustc monomorphization, `rustc_infer` unification |
| `typeck/methods.py` | the methods of `list`, `dict` and `set`, `set`, `frozenset` and `tuple` of an iterable, and the change each method makes to its receiver | `rustc_hir_typeck::method` |
| `typeck/reductions.py` | `sorted`, `list.sort`, `sum`, `any`, `all`, `min` and `max`, with a `key=` as the list of keys it was lowered to | CPython `Python/bltinmodule.c` |
| `typeck/record_methods.py` | `_replace`, `_asdict` and `_fields` of a named tuple, written as the constructor call, the dict display and the tuple of names they mean | CPython `Lib/collections/__init__.py` `namedtuple` |
| `typeck/templates.py` | `fmt % values`, `fmt.format(...)` and `fmt.format_map(d)` of a template that only the running program knows: a call of functions written for the types of the values, one per type and one that walks the template with the calls of `runtime/objects/template.h`; and the values such a template does not take, with the edit for each | CPython `Objects/stringlib/unicode_format.h`, `PyUnicode_Format` |
| `typeck/range_lengths.py` | `len(range(a, b, c))`: a call of a function that counts the numbers | CPython `Objects/rangeobject.c` `compute_range_length` |
| `typeck/turned_rows.py` | `zip(*rows)` and `a, b = zip(*pairs)`: a call of a function written for the type of the rows, which makes the columns | CPython `Python/bltinmodule.c` `zip_next` |
| `typeck/tuple_items.py` | `DAYS[n % 3]` of a tuple whose items have one type that never changes: a call of a function that picks the item by its position, with CPython's `IndexError` | CPython `Objects/tupleobject.c` `tuple_subscript` |
| `typeck/overridden_generators.py` | a generator method called on a base whose subclasses override it: a call of a generator that loops over the method of the object's own class | mypy `checkmember.py`, Rust `Box<dyn Iterator>` |
| `typeck/assignments.py` | what an assignment to a variable does: binds, moves or borrows the value, which parameters a function changes, and which changes through `inout` reach the caller | `rustc_hir_typeck::expr_use_visitor` |
| `typeck/returns.py` | what a function gives back: the type a `return` or `yield` has, a result inferred from the body, where `return []` takes its type from the other returns and an item is `T | None` once one `yield` gives None, and a part of a parameter lent or refused | `rustc_hir_typeck::expr` `check_expr_return` |
| `typeck/variants.py` | a call of a library function that has another definition for an argument that is a text, that is not `None`, that is left out or that has one of the types the library names: the definition the argument picks by its type; and the maker around an argument that is not yet the object its parameter takes, as the pair of `auth=` | `rustc_hir_typeck::method` |
| `typeck/method_values.py` | a class, an enum, a builtin, `Class.method`, `str.upper` or `obj.method` where a `Callable[...]` is expected: a function of its own that calls it, made when the expression is checked, with the object a bound method belongs to as its first captured variable | `rustc_hir_typeck::closure`, Python bound methods |
| `typeck/instance_tests.py` | `isinstance`, `callable` and `type(x)`: the subclass or union member each test tells, without the classes a value of that type can never be | mypy `checkexpr.py` |
| `typeck/exception_values.py` | an exception as a value: one made without raising it, `isinstance` of one, its `args`, `__cause__`, `__context__`, `__suppress_context__` and `__notes__`, the `code` of a `SystemExit`, `add_note` on the name of a handler, a user exception object kept as an `Exception`, and the refusal to compare two | CPython `Objects/exceptions.c` |
| `typeck/exception_groups.py` | `ExceptionGroup(message, exceptions)`, its `split`, `subgroup` and `derive`, the hidden calls an `except*` was lowered to, and the exception classes they name | CPython `Objects/exceptions.c` |
| `typeck/conditions.py` | what a condition tells about each optional, union and literal variable where it is true and where it is false | mypy `checker.py` `find_isinstance_check` |
| `typeck/any_values.py` | an `Any` once a test tells its kind: `isinstance(x, dict)`, a tuple or union of kinds and `type(x) is int` as a call of `JsonValue.is_kind`, a type of a library or an enum by the class that `asdict` kept, the mark of a name tested to be a number, which `typeck/operators.py` compares as an `int` or a `float`, the type a name holds where the test is true, kept in the same `narrowed` table as a union member, the read of that name as the type, and the reads that stay on the JSON text (`x["k"]`, `len(x)`, `x is None`, `print(x)`, a change in place) | mypy `binder.py` |
| `typeck/function_values.py` | nested functions, lambdas and `Callable[...]` parameters: the signature of each lifted function, a function passed as a value, one whose other parameters have defaults as a function of its own that calls it, and a call of a parameter | `rustc_hir_typeck::closure` |
| `typeck/collect.py` | class fields, function signatures and parameters, before any body is checked | `rustc_hir_analysis::collect` |
| `typeck/instances.py` | copies of generic classes: the class made for each set of type arguments an annotation or a call names, its base linked, its fields and methods declared, and the protocols a type argument must fit | rustc monomorphization |
| `typeck/refinements.py` | the type of a type variable that several arguments give, where one is a `Literal` or a `NewType` and another its base: the wider of the two, unless the other is written in the call, as `"a"` or `(cost, "a")`, and each constant in it is one of the values | `rustc_infer` lattice joins |
| `typeck/broken_bodies.py` | the `inout` and `own` that a function with another error still lacks, from the changes and moves the checker saw, because the borrow checker reads only bodies without an error | `rustc_borrowck` `tainted_by_errors` |
| `typeck/native_calls.py` | `LibrarySite`, the object behind the `Site` protocol: what a library's check may ask the checker; the `$native_...` calls, the calls of a module's functions (`math.sqrt`) and the methods a library types: the C function of `Libraries` whose argument types fit, or the library's own check of a call whose C depends on its types | `rustc_hir_typeck::callee` |
| `typeck/coroutine_values.py` | a lambda that gives a coroutine, as `lambda: fetch(url)`, made a coroutine that awaits that call, and the refusal of one whose arguments CPython would work out before the coroutine is awaited | `rustc_hir_typeck::closure` |
| `typeck/awaits.py` | `await`, `anext` and `aclose` of an async generator, and the methods of a task: a coroutine is only awaited or handed to a task, and a task takes owned or copied parameters only, also where the call goes through a function value | `rustc_hir_typeck` `check_expr_await` |
| `typeck/builtin_calls.py` | the other builtins that take values (`print`, `pow`, `len`, `str`, `int` and the conversions of `middle/conversions.py`), and an object given to one that its class answers with `__len__`, `__str__` or the like | CPython `Python/bltinmodule.c` |
| `typeck/enum_calls.py` | a method, property or field of an enum member as a call of the function `expand/enum_lower.py` lifted out of the class, and the same for the methods of a named tuple; and which of these functions is the `__str__` of its class, which the C that shows a value of that type calls | `rustc_hir_typeck::method` |
| `typeck/shown.py` | whether a value can be printed and compared: a class without a `repr` or with another `__eq__` in a subclass is refused | CPython `Objects/object.c` `PyObject_Repr` |
| `typeck/written_reprs.py` | the edit for a class without a `repr` that is printed: a `__repr__` that shows its fields | clippy, `#[derive(Debug)]` |
| `typeck/files.py` | `open` of a path or a descriptor, `input` and the methods of a file: the modes, the types each method takes and gives, and a file kept in its variable | `rustc_hir_typeck::method`, Rust's `std::fs::File` |
| `typeck/byte_methods.py` | the `bytes` type's methods, `bytes.fromhex` and `bytes.maketrans` | `rustc_hir_typeck::method` |
| `typeck/text_methods.py` | the methods of `str`, those `bytes` shares with it, and `str.encode` and `bytes.decode` with the codec and error handler as literals the checker turns into constants | `rustc_hir_typeck::method` |
| `typeck/translations.py` | `str.maketrans` as a function that makes the `dict` of numbers CPython's makes, and `translate` with a table held in a variable, each written in typethon for the types of the table; the two written as one call stay the C of `runtime/objects/str_methods.h` | CPython `Objects/unicodeobject.c` `PyUnicode_Translate` |
| `typeck/number_methods.py` | the methods of `int` and `float` (`bit_length`, `to_bytes`, `as_integer_ratio`, `hex` and the rest), `int.from_bytes`, `float.fromhex` and the reads of `real`, `imag`, `numerator` and `denominator` | `rustc_hir_typeck::method` |
| `typeck/any_paths.py` | an `Any` changed or read below its first key: `x["a"]["b"].append(1)`, `x["a"]["b"] = v` and `del x["a"]["b"]` as one call that takes the inner value out, changes it and puts it back, the methods of a list or dict on an `Any`, an `Any` unpacked into names, an item of an `Any` table copied where it is kept, and an `Any | None` read as an `Any` | |
| `typeck/iteration.py` | what a `for`, a comprehension or `next` reads from each iterable: a list, range, dict view, text, iterator, object with `__iter__` or tuple whose items have one type, or as their union when the items never change | |
| `typeck/library_objects.py` | an object of a library class that names the field holding its items, or whose `__iter__` reads one, where the program iterates it or looks up a key its loop just gave: the list or dict it holds, read in its place | |
| `typeck/copying.py` | `copy.deepcopy(x)` and `x.copy()`: which values may be copied, and the edit for a copy that is not needed, that CPython lacks or that would share items | `rustc_hir_typeck::method`, Rust `Clone` |
| `typeck/method_calls.py` | the call of a method of a class by its name, for `obj.m()`, an operator or a builtin, the other method a library gives for the type of an operator's second operand, and the receiver it is given: read, changed or moved | `rustc_hir_typeck::method::confirm` |
| `typeck/dispatch.py` | which subclass objects stand in for a base: where an object is boxed or lent as its base, the fields each needs and the methods each call on a base reaches; which classes fit each protocol, matched by their members once every signature is known, the check of an object given where a protocol is stored, and the checks a library asks for each class that a base is found to hold | `rustc_hir_typeck::coercion` unsizing to `dyn Trait` |
| `typeck/open_fields.py` | a field that `__init__` leaves as `None`, `[]`, `{}` or `set()` without a type: what the other methods store in it, for the error that writes its type; a statement that reads it is not checked further until the type is written | TypeScript's `--noImplicitAny` fix "infer from usage" |
| `typeck/any_lending.py` | a list or dict of `Any` items copied one level deep, as `dict(d)`, `{**d}`, `xs[:3]`, `sorted(xs)` or `xs + ys`: the copy whose items raise when they are changed in place, as CPython shares them | |
| `typeck/places.py` | the type of each variable, field, element and slice an expression names, and which calls lend a part of a stored value | `rustc_hir_typeck::expr` `check_expr_field`, `check_expr_index` |
| `typeck/any_conversions.py` | where a typed value becomes an `Any` and an `Any` a typed value, which displays hold `Any`, and what a library's check may ask about a type | `rustc_hir_typeck::coercion` |
| `typeck/distinct.py` | a distinct type a library declares over a builtin type, as `pathlib.Path` over `str`: its constructor, attributes, methods and operators as calls of the functions `TYPE__NAME` of the library's own source, and the refusal of what `Distinct` says it lacks, of a comparison with its base type and of a `repr` | `rustc_hir_typeck::method` |
| `typeck/open_types.py` | a list, dict or set made empty: its item type taken from the first value stored in it or from `typeck/first_uses.py`, the base in place of a class that has subclasses, and the error for one that never gets a value | rustc inference variables, mypy `partial types` |
| `typeck/none_arguments.py` | an argument of a builtin that may be None where CPython takes None: the value a None stands for, as 0 for the start of `find`, or the optional itself, as the separator of `split` | |
| `typeck/arguments.py` | the arguments of a call bound to parameters and checked against their types, with `*args`, `**kwargs` and defaults | `rustc_hir_typeck::fn_ctxt::checks` `check_argument_types` |
| `typeck/packed_keywords.py` | a `**kwargs` handed on to a function that takes a type no `Any` becomes: the error, and the fix of `syntax/handed_keywords.py` that writes the keywords its calls pass, with the types of that function; and the fix that takes out an untyped `*args` or `**kwargs` that no call fills | TypeScript's quick fix "remove unused declaration" |
| `typeck/open_steps.py` | an attribute, item, call, operator, comparison or `await` of an object that only its own library knows, as one of a Python package: each written as a hidden call of that library, whose result is such an object again or has the type its place expects; the left operand of an `or` or `and` kept as that object while its truth is asked, and given its type where it is the result; the errors for a written type that its package contradicts and for an object that is kept, with the type the package declares as the edit; and the classes of a package in an `except` | PyO3 `Bound<PyAny>` |
| `typeck/variables.py` | what a name refers to where it is read: a local, a module value, a function, an enum or an exception; the names a program may not define, and the type of a function that is not known yet | `rustc_hir_typeck` `check_expr_path` |
| `typeck/typed_dict_calls.py` | each `m["key"]`, `m.get("key")`, `del m["key"]`, dict display and `"key" in m` test of a `TypedDict`, read where the checker sees the type: the key is checked against the class, the site is recorded in `Modes.keyed` and the front end runs again, so `models/typed_dicts.py` rewrites it | mypy `typeddict.py` |
| `typeck/given_nones.py` | the error for a test of None that has one answer, and the edit for a test of None on a parameter, a result or a field whose type leaves None out while the program gives it None: `| None` in its annotation, at the test and at the call, in place of taking the test out or of an `assert` that would stop the program | mypy `--strict-optional` notes |
| `typeck/bare_types.py` | the edit for a bare `list` or `dict`, which a program with JSON reads as holding `Any`, where that `Any` causes an error: what every call passes, also through functions that hand it on, or what the function returns, before it was converted to `Any` | TypeScript's quick fix "infer from usage" |
| `typeck/lambda_tables.py` | the type of a dict of lambdas that a variable is given or a function returns, `dict[str, Callable[...]]`: the parameters from what is passed to any of its lambdas and what their bodies do with them, the result from what they give | TypeScript's quick fix "infer from usage" |
| `typeck/called_params.py` | the `Callable[...]` of a parameter that its function calls, or keeps in a field that a method calls, and that a call of the program gives a lambda: what the body passes to it, and what each lambda gives for that | TypeScript's quick fix "infer from usage" |
| `typeck/caller_evidence.py` | the type each call passes for a parameter, also one through a dict, list or tuple of functions, and a call in a function that is not checked because it lacks a type or has another error: every call of the program by the name it calls, with the receiver typed by `typeck/param_evidence.py`, and what goes to `*args` and `**kwargs` | TypeScript's quick fix "infer from usage" |
| `typeck/json_evidence.py` | the type of a parameter that its body puts only where an `Any` is taken, as a value of a dict of mixed values that `json.dumps` writes, or tests with `isinstance` for a `dict`, a `list` or a `str`: `Any`; and `dict[str, Any]` for one whose items are read by a text key, or a list of them | TypeScript's quick fix "infer from usage" |
| `typeck/field_evidence.py` | the type of a field that starts as `None` or from a parameter without a type, from what the methods of the class do with the field, by `typeck/param_uses.py` and `typeck/param_evidence.py`, and which `int` fields a float is added to | TypeScript's quick fix "infer from usage" |
| `typeck/built_fields.py` | the type of a field written as `list`, `dict` or `set` alone in a dataclass or a named tuple: what every call that builds the class gives it | TypeScript's quick fix "infer from usage" |
| `typeck/filled_fields.py` | the type of a field that starts as `[]`, `{}` or `set()` and that functions outside its class fill, as `tree.nodes[i].children[name] = j`: what is stored, added or looked up in it anywhere in the program; and of a field whose parts all start empty, as `[[] for _ in range(n)]` | TypeScript's quick fix "infer from usage" |
| `typeck/named_attributes.py` | the edit for `getattr(x, "name", default)` and `hasattr(x, "name")`, whose answer the type of `x` gives: the field, the default, the test taken out, or an `isinstance` test of the one subclass or exception that has the field; a help and no edit where the program sets the name later, where the class is one of CPython, which may have the name, or where the value is an `Any` | clippy `redundant_pattern_matching` |
| `typeck/constant_tests.py` | the edit that takes out a test of `None`, an `isinstance` or the truth of an object whose answer the type already gives: the operand of an `or` or `and`, the branch of an `if` expression, or the `if` or `assert` statement; where the variable is given an `Any` too, whose test may have the other answer, the edit gives that value a name of its own, and a test of a field that is given one is an unsafe edit | clippy `redundant_pattern_matching` |
| `typeck/none_asserts.py` | the edit for a `T | None` read as a `T`: `assert x is not None` on the line before, by `syntax/unconditional.py`; and for a call, an item or a property, which a test does not narrow, a variable that is asserted and read in its place | |
| `typeck/typed_reads.py` | the edit for an `Any` that the program computes with: a typed variable that checks it first, by `syntax/typed_before.py` where the operation tells the type, as `.lower()` tells `str`, and for the item of a comprehension over an `Any`, the whole list as a typed variable; and where no line can stand before the read, `float(...)`, `int(...)` or `str(...)` around it | |
| `typeck/item_evidence.py` | the type an item of a dict of `Any` shows in the function that made the dict: its value in the display and every value the function gives it, as `total` in `{"total": 0}` and `d["total"] += len(xs)`; the same for the dicts the function appends to the list that a loop, a comprehension or a sort key reads; for a name, what it was given; and where that function shows nothing, the answer of `typeck/key_evidence.py` | |
| `typeck/key_evidence.py` | the type that every function of the program shows for an item under one text key, as `"n"`: the values stored under it, in displays, assignments and `dict(n=...)`, and where their types are not all known, the reads of it that need one type, as `f"{x['n']:,}"`; no answer where two types are shown | TypeScript's quick fix "infer from usage" |
| `typeck/param_evidence.py` | the type that the operations of a body show for a parameter, a local or a result, read from the source without checking the function: arithmetic, comparisons and `or` with a value of known type, an index, a loop over it whose variable has such a type, a format spec, a call whose parameter has a type, the result of a library call, an item of an `Any`, the name of a handler as its exception, the methods of a text, a file, a `pathlib.Path` or the one class that has every member it reads; the uses of a parameter end where a statement of the body gives it a new value; no type where the body also tests for another kind with `isinstance` | TypeScript's quick fix "infer from usage" |
| `typeck/param_uses.py` | what the body of a function tells about a parameter without a type: the typed parameters of functions, methods, builtins and library calls it is handed on to, the typed field it is stored in and the type of its default; where none tells it, the first operation of the body that uses it, for the help | TypeScript's quick fix "infer from usage" |
| `typeck/mixed_displays.py` | the edit for a dict or list display, or a `dict(name=...)`, whose values have different types: `x: dict[str, Any]` at the assignment that keeps it | |
| `typeck/late_fields.py` | the edit for a field that a method such as `reset` sets first: the same assignment in `__init__`, where the value names nothing of that method, or an empty value of its type where the value is a parameter and `__init__` itself calls the method; none where the program asks for the field by `hasattr`, `getattr` or a `try`, as `__init__` then has to start it as `None` | |
| `typeck/missing_members.py` | the error for a field or method that a class lacks: the fix of `typeck/mixins.py`, or the help that names the subclass that sets or defines it and what to write in the base, the `__init__` a class needs, or that the name is a method; and the error for an attribute of a builtin type, which has only methods, as `push = self.rows.append` | rustc's "found in the following traits" notes |
| `typeck/mixins.py` | the edit for a method or property that a mixin reads and only the classes that extend it define: the `@abstractmethod` with their one signature, `ABC` and the imports it needs; none where a later base would hide the real method, where the mixin itself is built, by its name, by another name of it or through a class method, or where two signatures differ; and the same mark on a method whose body is only `...` | Rust required trait methods |
| `typeck/narrowing.py` | the names and paths narrowed to one type where the program stands, the values an `Any` was tested to hold, and which assignments and calls end that: the values left of a `Literal[...]` that a function changes with `global`, or that a closure changes with `nonlocal`, are all possible again after a call of the program's code, also one that no call in the source shows, as a property, an operator, a `__str__` or a step of a generator makes, an `await` or a `yield`; a name handed over whole to an `inout` parameter or to an inner function that changes it, also on one side of an `and`; a loop whose body turns out to change a tested value is checked again without what was known of it at its start | mypy `binder.py` |
| `typeck/never_returns.py` | functions that never return: a call that ends its path, an unannotated function inferred as one, the refusal of a `return` in one and of a function that may return where a parameter takes `Callable[..., NoReturn]`, the result of an unannotated method that only raises, which is the one that all its overrides give, and the fix `-> NoReturn` for a `-> None` function whose every path raises or exits | mypy `NoReturn`, pyright `isAfterNodeReachable`, Rust `!` |
| `typeck/renames.py` | the edit for a variable given a value of another type and for a read-only parameter given a new value: a name of its own from there on, or a copy at the start of the function where the value comes back around a loop or a branch; for `if x is None: x = V` of a parameter with the default `None`, `own[...]` where the function changes or keeps it, and otherwise one line that picks `V` or `x`; and the edit that renames a parameter or local named like a builtin, a module or a definition; and `size_new = float(size)` at the start of the function for an `int` parameter that is given a float; and for `n /= 4` of an `int` that is read before it, `n_float = n / 4` from there on | TypeScript's rename refactoring |
| `typeck/whole_arguments.py` | the edit that writes a whole number given to a `float` parameter as a float, turned into help where the program prints that value: the function prints the parameter, or the program prints the field, the object or a list that holds it | clippy `lossy_float_literal`, the other way round |
| `typeck/float_starts.py` | the edit for an `int` where the program computes with a `float`: `total = 0` or `self.total: int = 0` started as `0.0` when a float is added later, `total = count = 0` as `total, count = 0.0, 0`, a field given a parameter as `self.total: float = float(start)`, and each whole number of a display, of a tuple in one, `min` or `max` as a float; only the help where the program prints the value as it is and it may still be the whole number, as `max(3, x)` or a start that only an `if` adds to | clippy `lossy_float_literal`, the other way round |
| `typeck/tables.py` | the edit for a tuple of items of one type that is indexed by a variable, looped over or searched: the annotation `tuple[T, ...]` where the name is given its value | clippy's `useless_vec`, the other way round |
| `typeck/joins.py` | the one type for values of different types that a function puts together, as the branches of an `if` expression or the items of a display: `T | None`, the common base of two classes, the `Callable[...]` with `inout` or `own` where only one of two functions has it, or the union of types whose values never change | `rustc_hir_typeck::coercion` `CoerceMany` |
| `typeck/operand_fixes.py` | the edits for two operands or two sides of a comparison that do not fit: `int(...)` around a bool that is counted, `str(...)` around a number joined to a text, and the `.value` of an enum member | rustc's operator suggestions |
| `typeck/annotations.py` | the type a written annotation names, one function per generic form, the type of a module constant, and the error for a value of another type | `rustc_hir_analysis::hir_ty_lowering` |
| `typeck/open_objects.py` | the refusal of a variable, field, parameter, item or loop that would hold such an object | |
| `typeck/lineage.py` | the bases, protocols and subclasses of a class, the method a class has by a name, the class an instance was made from, and which classes a library made | `rustc_middle::ty::adt` |
| `typeck/state.py` | `FnCtxt`, the one state of the checker: every table and every fact of the path being checked, declared once, with the current function and what `aside` puts back after another function is checked; and `Entries`, the eight calls that lead from a low module back up (an expression, a conversion, a condition, a statement, a call, an invocation, a generic class and the check of another function) | `rustc_hir_typeck::FnCtxt` |
| `typeck/choices.py` | what the checker learns about the locals of one function while it checks it: which borrow, own or may be `None`, and which displays hold `Any`; when it learns one, what the function's check recorded is undone and that function alone is checked again | `rustc_hir_typeck` fallback, mypy `partial types` |

### `codegen/`

MIR to C (`rustc_codegen_ssa`, `mypyc/codegen`).

| module | stage | modeled on |
|---|---|---|
| `codegen/stub.py` | the `.pyi` stub of a module: the types Python callers see, without `inout` and `own`, and a docstring that names each `own` argument the module takes a copy of | mypy `stubgen` |
| `codegen/bundle_stubs.py` | the stub of each module of a bundle: what its own file defines, and an import of what it takes from the others | mypy `stubgen` |
| `codegen/extension.py` | an extension module: the Python type of each class, the constructors, the module's tables and its `PyInit`, with `core/extension.h` and, for exceptions, `core/extension_errors.h` | mypyc, PyO3 |
| `codegen/bundle_extension.py` | listed modules that import one another as one extension: a Python module object per file, the C function that runs a file, with the files it imports where their `import` stands, and the small extension of each module that asks the bundle for its part; `runtime/core/bundle.h` runs each file once and lets one thread load at a time | mypyc `emitmodule.py` groups and shims |
| `codegen/shelves.py` | which Python module object holds each class, exception, constant and function, and which file it is written in: the one module, or in a bundle the listed file that defines it | |
| `codegen/unlisted.py` | the error for a file that a listed module imports, that is not listed itself and that holds a class, an exception or a value that a function or the top level of another file changes, of which Python would have another copy | |
| `codegen/python_errors.py` | which Python class each exception has when it leaves the module: the class of its library in the running CPython, or a new one of the module, and the Python object of a missing key | PyO3 `import_exception!` |
| `codegen/outside_objects.py` | an object of a library class that only stands in a field of an exception, as the `response` of `requests.HTTPError`, made as Python's own object when the exception leaves the module, by the few lines of Python that the library gives in `ClassRules.outside` | PyO3 `IntoPyObject` |
| `codegen/raised_classes.py` | an exception class with fields as Python sees it: the object made when one leaves the module, its fields set as attributes, `args` from the text the raise kept, the typethon value read back for each method, and `__init__` | PyO3 `create_exception!`, CPython `BaseException` |
| `codegen/special_slots.py` | the special methods of a class as the slots of its Python type, the ones a dataclass writes and the ones the program writes alike, `NotImplemented` for an operand a method does not take, and the iterator type `__iter__` returns, which borrows the object while it lives | PyO3 `#[pymethods]` protocols, CPython `Objects/typeobject.c` |
| `codegen/python_shells.py` | a function of the module that Python is given, as a callback or by the module itself: a Python `def` with the signature, defaults, annotations and docstring that the program wrote, which only calls the compiled function, so a package that reads the signature sees what it sees under CPython; it runs in a namespace of its own that `codegen/shell_names.py` fills; one that reads variables of the function around it holds them, and Python gets the same object each time | PyO3 `PyCFunction::new_closure`, CPython `Objects/funcobject.c` |
| `codegen/shell_names.py` | the namespace that the functions of `codegen/python_shells.py` from one file run in: each name of their signatures, public or not, as the class, record, exception or function the module has already made, or by the statement of the file that binds it, when that statement only imports, names a type or writes a value that nothing changes; a name of another project file is read from that file; an object of a package that the module keeps, as `KEY` in `Annotated[str, KEY]`, is put there once the module has made it, and an alias that names it is made right after; and the name that none of these gives, for which the program is refused | CPython `LOAD_GLOBAL` |
| `codegen/python_calls.py` | the C function Python calls for each function and method: its arguments bound and converted, the borrows it takes, the call, what it writes back and its result, and the row of the method table | mypyc `emitwrapper`, PyO3 |
| `codegen/python_visits.py` | which Python objects a value of each type keeps, as the callable behind a `Callable[...]`, an exception that Python raised and the locals of a waiting generator: one C function per type that visits them for Python's cycle collector, and that empties them when a cycle is taken apart | PyO3 `__traverse__` and `__clear__`, CPython `Objects/genobject.c` `gen_traverse` |
| `codegen/python_coroutines.py` | the coroutine Python gets from an `async def`: an object with `send`, `throw` and `close` that keeps the converted arguments and the frame, and each step of it, which `runtime/aio/hosted.h` takes on Python's event loop; and which module values are taken while such a step runs | CPython `Objects/genobject.c`, pyo3-async-runtimes |
| `codegen/python_iterators.py` | the iterator Python gets from a generator: an object that keeps the converted arguments, the borrows of the call and the generator's struct, steps it, closes it and gives its result as the value of `StopIteration` | CPython `Objects/genobject.c` |
| `codegen/module_uses.py` | the run-time borrow flag of each module value a function changes, and which of them each call from Python takes, from `mir/summaries.py`; a value of a library is taken by the functions of the library that touch it, not for the whole call; a value that holds an object of an event loop is taken as one that is changed; a call that reaches none takes none | Rust `RefCell`, PyO3 `PyRefMut` |
| `codegen/emit_program.py` | the whole C program in the order C needs it: runtime headers, types, helpers, functions and `main` | `rustc_codegen_ssa::base` |
| `codegen/codec_tables.py` | the names of the encodings of the running CPython, grouped by the codec of `objects/bytes.h` each means, which `objects/codecs.h` looks a name up in, for a program that gives `encode`, `decode` or `open` one the program works out | CPython `Lib/encodings/aliases.py` |
| `codegen/dicts.py` | each dict type's entries in insertion order and an index into them probed linearly, as CPython's compact dict keeps entries apart from its index | CPython `Objects/dictobject.c` |
| `codegen/emit_frames.py` | the emitters of generators, coroutines and async generators: a local that is still read after a `yield` or an `await`, that owns a value, that is borrowed or that tells whether a drop runs lives in the frame, and every other one is a C local of the step function | `rustc_mir_transform::coroutine` |
| `codegen/async_generators.py` | each async generator's frame: a heap-allocated struct of its locals and the item it last yielded, one step function that resumes it at the `yield` or `await` it stopped at (yields numbered first), the `anext` and `aclose` futures that step it from the awaiting task, and the drop that closes it at once or, when a `try` around a `yield` has cleanup, in a task of its own as `loop.call_soon_threadsafe(create_task, aclose())` does | CPython `asyncgen`, `rustc_mir_transform::coroutine` |
| `codegen/emit_func.py` | MIR → C for one function, one label per basic block; where a part of a module value is replaced, the old value ends after the new one is stored, as its `__del__` may read the module value | `rustc_codegen_ssa::mir` |
| `codegen/unions.py` | the functions of each union type, which drop, copy and show the member it holds, and the C that hands a union to a wider one and reads the number a union holds, one function per pair of types | `rustc_codegen_ssa::mir::rvalue` |
| `codegen/python_functions.py` | the C function behind each `Callable[...]` that Python gives the module: its arguments made Python objects, the call, the result read back and checked, and the exception Python raised taken into the runtime; and the release of a callable the module kept | PyO3 `Py<PyAny>::call1` |
| `codegen/callables.py` | each function value's C: a struct per `Callable[...]` type that holds the call, a struct per function passed as a value that adds the variables it reads, and a thunk that calls the function with them; for an owned function value (`BoxFnT`) a counted heap block that holds those variables with its release function and, for a callable of Python, that object, the one that makes it, and the drop, copy and equality of its pointer; a thunk of an `async def` puts its frame in a handle of `runtime/aio/coroutines.h`, which keeps an owned block until the frame is gone | `rustc_codegen_ssa::meth` closure vtables, C++ lambda closure types |
| `codegen/python_annotations.py` | the annotations Python reads from a `NamedTuple` and a dataclass of a module, as `__annotations__` and `typing.get_type_hints` give them: each type written as the object CPython has there, with the imports and the classes of the module it names, or as a text where CPython has one | PyO3 `Py<PyType>` |
| `codegen/python_values.py` | the conversion of each type to a Python object and back | PyO3 `FromPyObject`, `IntoPyObject` |
| `codegen/exports.py` | which functions, classes and exception classes Python reaches, and the errors for a signature, a special method or a field that cannot cross into Python | PyO3 |
| `codegen/generators.py` | each generator's state: a struct of its locals, the function that makes it, one that resumes it at the `yield` it stopped at, and one that closes it by unwinding from that `yield`; a generator that makes its own iterator, directly or through another, keeps its locals in a heap block its iterator points to, freed when it ends, unwinds or is closed; the value a generator returned stays in its struct until it is read, the next step or the drop | `rustc_mir_transform::coroutine`, CPython `gen_close`, `Box<dyn Iterator>` |
| `codegen/sets.py` | each set type's open-addressing table, probed, grown and copied as CPython's `setobject.c` does, so a set prints in CPython's order; a display the source writes with constants alone is made as CPython makes the frozenset it keeps for it, which a loop over the display reads as it is and any other place copies; a `frozenset[T]` has the C struct of `set[T]` and its own functions, as `tuple[T, ...]` has the struct of `list[T]`, and is copied as an exact clone of the table, as CPython shares the object; `copy.deepcopy` adds the items one by one to a new set of either kind | CPython `Objects/setobject.c` |
| `codegen/vtables.py` | one vtable per class whose objects stand in for a base: its number, field offsets and one slot per method, nested so it starts with its base's and is cast up or down as C++ single inheritance does, and the boxes, thunks and helpers each object needs; a protocol has a vtable type of its own, each class one table per base or protocol it is held as, and `tt_dyn_as_T` finds the table of another one by the class number, as Rust upcasts a `dyn Trait` | `rustc_codegen_ssa::meth`, the Itanium C++ ABI vtable |
| `codegen/class_numbers.py` | for a library class that is a number, as `Fraction`: the C over its methods by which a dict, a set, `sum`, `min`, `max` and a union hash, add and compare it; and for one that is only a key, as `IPv4Address`, the hash | CPython `Objects/longobject.c` |
| `codegen/enums.py` | each enum's tables of names, texts and values, and the functions that print, look up, compare and hash its members; a `StrEnum` or `IntEnum` prints its value, and `mir/build.py` reads a member of an enum that is also a `str` or `int` through its value where one is expected | CPython `Lib/enum.py` |
| `codegen/traces.py` | the table of the places a traceback may name, each a file, a function and a line with a number that `tt_passed` keeps while an exception leaves the calls, and the name of each exception class with its module; `runtime/core/trace.h` prints them, and `runtime/core/extension_traces.h` gives them to Python as frames | CPython `Python/traceback.c`, Rust `#[track_caller]` |
| `codegen/intrinsics.py` | the C each intrinsic call becomes, as a template or a function of its argument types, which of them may wait for the system and which hand it a path, and C literals | `rustc_codegen_ssa::mir::intrinsic` |
| `codegen/coroutines.py` | each coroutine's frame: a struct of its locals that embeds the frames it awaits, the function that polls it and resumes at the `await` it stopped at, the one that cancels it by unwinding from that `await`, and the glue that spawns, boxes and runs it, as the C of `asyncio.sleep`, `gather` and `create_task` | `rustc_mir_transform::coroutine`, Rust `Future::poll`, `Box::pin` |
| `codegen/exceptions.py` | the C of an exception value: its `repr`, `args`, notes, the exceptions a `__cause__` and `__context__` give, the exceptions made without a raise, and the name of each exception class, with `runtime/core/exceptions.h` holding the struct and its chain | CPython `Objects/exceptions.c` |
| `codegen/containers.py` | the list, dict, set, optional, tuple and union types a program uses, found through its variables, fields and calls | `rustc_monomorphize::collector` |
| `codegen/classes.py` | the functions of each class: the drop, which runs `__del__`, the copy, `repr` and `str`, by its own methods or from its fields, and for an exception class with fields the raise that carries its object | `rustc_codegen_ssa::mir::block` drop glue, CPython `Lib/dataclasses.py` |
| `codegen/structs.py` | the C struct of each class, dict, set, optional, tuple and union, the order C needs them in, and which optionals hold their value behind a pointer | `rustc_middle::ty::layout` |
| `codegen/lists.py` | the functions of each list type and `tuple[T, ...]`: the sections of `objects/list.h` its item type can have, filled in for it | CPython `Objects/listobject.c` |
| `codegen/optionals.py` | the functions of each optional type: made from a value, read, taken, dropped, copied and shown | Rust `core::option` |
| `codegen/tuples.py` | the functions of each tuple type: dropped, copied and shown, a named tuple with its field names | CPython `Objects/tupleobject.c`, `Objects/structseq.c` |
| `codegen/sorting.py` | the sort of each list type that has an order, filled into the sections of `objects/sort.h`: in place, as a sorted copy or as the ranks a `key=` gives, where each item is ordered by a number read from it first, as the first eight bytes of a text, byte by byte in a radix sort where that takes fewer steps than a merge, and compared whole only where two are equal; the position of its smallest and largest item, and the error for a sort key that is nan | CPython `Objects/listobject.c` `list_sort_impl` |
| `codegen/keys.py` | what a type needs to be a dict key or a set item: CPython's hash of its value, and the `KeyError` that shows it | CPython `Objects/tupleobject.c`, `Objects/setobject.c` hashes |
| `codegen/comparisons.py` | when two values of a type are equal and which one comes first: item by item, two members of a union that CPython counts as equal, as a number with a number of another type, a `StrEnum` member with its text and two named tuples, and a class by its own `__eq__` and `__lt__` | CPython `Objects/object.c` `PyObject_RichCompare` |
| `codegen/text_parts.py` | the methods of `str`, `bytes` and files that give a list or a tuple of parts: `split`, `rsplit`, `splitlines`, `partition`, `rpartition` and `readlines` | CPython `Objects/stringlib/split.h`, `partition.h` |
| `codegen/folds.py` | `sum`, `min` and `max` of values taken one at a time, as from a generator, and the error text for no values | CPython `Python/bltinmodule.c` |
| `codegen/shown.py` | the C that prints a value as `str` and as `repr`, the same text as a `str` value or as the text of an error, and the fields of an object between parentheses | CPython `Objects/object.c` `PyObject_Str`, `PyObject_Repr` |
| `codegen/values.py` | the C that handles a value by its type: empty, declared, passed, copied and dropped, and the parts it holds, as the member a union has now and the entries still in a dict | `rustc_codegen_ssa::mir::operand` |
| `codegen/error_codes.py` | the number each exception class has in C, and the test that a raised exception is one of some classes | CPython `Python/errors.c` `PyErr_GivenExceptionMatches` |
| `codegen/c_definitions.py` | C definitions read as text: the prototype of one, and which ones the rest of the program reaches, so a helper nothing calls is left out | `rustc_monomorphize::collector` |
| `codegen/c_names.py` | the C name of each type, class and function of the program | `rustc_symbol_mangling` |
| `codegen/unicode.py` | Unicode property tables read from the running CPython, emitted before the C of `objects/unicode.h` that reads them | |
| `codegen/headers.py` | the C headers of `runtime/`, one per concern, read by name in the order they are emitted, those of a library named by the library itself; `Included`, which puts each `Header` a program needs in the C once, after the tables it reads, and gathers its link flags; `CProgram`, the C with those flags; and the `objects/list.h`, `objects/set.h` and `objects/sort.h` templates whose `//// name` sections are instantiated per element type with `$name` values; `server/url.h` (percent decoding, query strings, cookies, route patterns) and `server/http_request.h`, `server/proxy.h`, `server/http.h` and `server/stream.h` (the parser of a request, the scheme and client a trusted proxy forwards, as uvicorn's `ProxyHeadersMiddleware` reads them, the host a request names, as starlette's `parse_host_header` reads it, the HTTP/1.1 server on the event loop, and the head, chunks and end of an answer sent while its coroutine runs, with the watch for the client that leaves) are emitted, in that order after the loop, for a program that serves requests, before `server/form.h`, `server/web.h`, `server/web_forms.h` (the files of a form with their limits) and `server/webstream.h` (the futures that send the head, a chunk and the end); `text/regex.h` (the backtracking matcher of a pattern's words for `re`, which moves to the second program of a pattern when it has taken more steps than the text has states, and a matcher that follows every path at once for pydantic's `pattern`), `text/re_module.h` and `text/re_scan.h` (what the table of patterns says, and the scan of a string that the `re` prelude calls), `text/re_run_time.h` and `text/re_scan_made.h` (the same for a pattern compiled at run time), and `text/regex_parse.h` and `text/regex_build.h` (the parser and the compiler of a pattern text at run time, which make the words `libraries/re/regex_compile.py` makes and give CPython's messages and positions, within limits on nesting, length and size); `server/weburl.h` parses pydantic's URL types as the `url` crate and pydantic-core do (normalization, punycode hosts, IPv4 and IPv6, pydantic-core's messages) and is emitted after `json/models.h`, only for a program that names a URL type | CPython `Include/`, `Objects/`; Cython `Utility/` |

### `lowering/`

Desugaring of the syntax tree before names are resolved (`rustc_ast_lowering`).

| module | stage | modeled on |
|---|---|---|
| `lowering/keywords.py` | the arguments of a call bound to a function's parameters by `syntax/arguments.py`, with the checker's error for each mismatch, and calls of a function with `**kwargs: T`: the keywords no parameter takes as one `dict[str, T]` argument, a `**d` argument merged into it with CPython's `TypeError` for a name given twice, `f(*pair)` of a tuple of known length as its parts and `f(*xs)` of a list as `tuple(xs)` | CPython `PyEval_EvalCode` argument binding |
| `lowering/lower.py` | desugaring before names are resolved: the order the rewrites of this package run in, over a module, a class or a function, with the small ones: `d.setdefault(k, v)` into the entry `d[k]` that adds `v` first, `a = b = v` into one temporary stored into each target, `pow(a, b)` into `a ** b`, and `@classmethod` into `@staticmethod` | `rustc_ast_lowering` |
| `lowering/generator_values.py` | `name = (f(x) for x in xs)` as a nested generator and a call of it, with the first iterable worked out where the assignment stands | `rustc_ast_lowering` |
| `lowering/constructors.py` | the `__init__` of a class as a function that builds the object: each `self.x = v` a local of its own, the object made from them at each end, after the `finally` blocks that a `return` runs, or before the first statement that uses it whole, and the fields that have no written type | `rustc_ast_lowering` |
| `lowering/lowered.py` | what the rewrites of a program share: `Scope`, the names and rewriters each function is lowered with, and `Lowered`, the tables they leave for the checker | `rustc_ast_lowering` `LoweringContext` |
| `lowering/iterator_classes.py` | a class with `__next__`: an `__iter__` that returns `self` written as the generator that calls `__next__` until `StopIteration`, and the same generator as `__items__`, which `next(obj, default)` reads | `rustc_ast_lowering`, CPython `Objects/typeobject.c` `slot_tp_iternext` |
| `lowering/iter_calls.py` | `it = iter(xs)` as a nested generator over `xs`, `iter` taken off where a loop or `list` reads it, and `for x in iter(f, last)` as a `while` that calls `f` | `rustc_ast_lowering`, CPython `Objects/iterobject.c` |
| `lowering/map_calls.py` | a `map(f, xs)` or `filter(f, xs)` that a `for`, a comprehension or `list`, `sum` or `join` reads into the generator, loop or comprehension it means, over a generator expression with the loop of that one written out | `rustc_ast_lowering` |
| `lowering/generator_loops.py` | a `for` or a comprehension over a generator expression: its one loop written around the body, and a generator expression of several loops as a nested generator, which `lowering/generator_values.py` also makes, where a `:=` still gives the variable of the function around it its value; an `enumerate` or `zip` of one reads what it reads, with its item worked out in the body, or, where that would change the order, a nested generator that `lowering/generator_values.py` writes before the loop; one that awaits is left, as CPython makes an async generator of it | `rustc_ast_lowering` |
| `lowering/iterables.py` | `list(x)`, `dict(x)`, `dict.fromkeys(xs, v)`, `yield from xs` and `yield from` of a generator expression into comprehensions and loops whose variables each record the code they stand for and whether it copies, hands out or reads the items, so the checker states a broken rule in the program's words, `(*xs, y)` into `tuple([*xs, y])` `print(*xs)` into a `join`, `x = yield from g()` into a loop and a read of what the generator returned, and `stop.value` into that read of the one iterator its `try` steps | `rustc_ast_lowering` |
| `lowering/async_loops.py` | each `async for` into a `while` that awaits `anext` and ends at `StopAsyncIteration`, dropping the iterator it made after the loop, and an async comprehension that an assignment, `return` or statement evaluates first into that loop adding to a collection, with a property, a field or a module value that stands before it, and that the program gives another value, read before the loop | `rustc_ast_lowering` |
| `lowering/builtin_lowering.py` | `format(x, spec)` into the f-string it means, the typed C functions that read a spec while the program runs, `ascii(x)` into a native call over `repr(x)`, `min` and `max` of three or more values into calls of two, and a set operation or comparison of `d.keys()` views into the same operation on `set(d)`, where an operator goes through the keys of each dict in the order CPython does | `rustc_ast_lowering` |
| `lowering/choices.py` | an `if` expression, `and` or `or` that stands alone as a statement into an `if`, and `a or b` outside a condition into `a if a else b`, and `a and b or c` into `b if a and b else c`, with an operand that is read twice kept in a temporary unless that second read is free and runs no code of the program | `rustc_ast_lowering` |
| `lowering/class_attributes.py` | each constant of a class body written as a `@property` that returns its value, before subclasses copy their base's methods, and each `Cls.NAME` read and each `self.NAME` read in `__init__` replaced by that value; one that holds None returns the module value `validate/shared_attributes.py` made; one that gives an abstract property its value takes the type of the property | `rustc_ast_lowering`, mypy `ClassVar` |
| `lowering/base_parts.py` | what the `__init__` of a base reads of the object that `super().__init__()` makes as a part of another: a method, a property, a constant or `type(self).__name__`, also through the methods it calls, refused where the class that calls `super().__init__()` has another one | CPython attribute lookup on the object being built |
| `lowering/closures.py` | each nested `def` and lambda lifted into a function of its own that takes the variables it reads from the functions around it as its first parameters, its calls passing them and its other uses made into function values, as lambda lifting does, with the scopes of `syntax/scopes.py` | `rustc_ast_lowering` closures, Johnsson's lambda lifting |
| `lowering/except_groups.py` | first of the package: each `try` with `except*` into a `try` whose one handler splits the caught exception, runs each clause as an ordinary handler of the part that matches, keeps what a clause raises and raises that with what is left, over `runtime/core/exception_groups.h`; and the refusal of `return`, `break` and `continue` that leave a clause | CPython `Python/compile.c` `compiler_try_star_except`, `Objects/exceptions.c` `_PyExc_PrepReraiseStar` |
| `lowering/noted_raises.py` | `e = ParseError(...)`, `e.add_note(text)` and `raise e` of one block: the texts kept in variables where they stand, and the raise in a `try` whose handler adds them and raises again | `rustc_ast_lowering` |
| `lowering/contexts.py` | each `with` into the entry, a `try` that runs the exit on the exception path and a copy of the exit on every `return`, `break` and `continue` out of the body, also for a variable or parameter that holds a file or a manager, for a call of a `Callable[...]` parameter whose result is a manager, and for the name of a handler whose exception is one; the `__enter__` and `__exit__` of a class and each `@contextmanager` generator as plain functions; each `@asynccontextmanager` function written into the `async with` that enters it, around its body, with a copy of what follows its `yield` for each `return`, `break` and `continue` out of the body, and `aclosing(x)` as an `aclose` on exit | `rustc_mir_build::builder::scope` exit scopes, CPython `with` |
| `lowering/exits.py` | `__exit__` and `__aexit__` as a method that takes whether the block failed or, where it reads the exception or returns True, the exception itself | CPython `Objects/typeobject.c` |
| `lowering/declared.py` | `x: T` without a value: the annotation moves to the first assignment of `x` that follows, so the borrow checker finds the paths that leave `x` unassigned | `rustc_ast_lowering` |
| `lowering/file_lowering.py` | `sys.stdin`, `sys.stdout`, `sys.stderr` and the `buffer` of each as hidden locals, `print(..., file=f)` and `f.writelines(xs)` as calls of `write` (one of the whole text, or one for each value, separator and end where a class of the program defines `write`, each value made a text right before its own), and `for line in f` as a loop of `readline` | `rustc_ast_lowering` |
| `lowering/inherit.py` | each subclass given copies of its base's fields and methods, with the type arguments of a generic base in place of its type variables, each method compiled again for the subclass, `super().m()` turned into a hidden copy of the base's `m` and `super().__init__(...)` into the base's object unpacked into the subclass's fields; of several bases the one that builds fields comes first, whose object the subclass stands in for | Rust's default trait methods, compiled for each implementing type; C++ class templates, whose member functions are instantiated only when used |
| `lowering/dataclass_init.py` | the `__init__` of a `@dataclass` that has a keyword-only field, a `default_factory` or a `__post_init__`, written from the fields, as the generated `__init__` of CPython's `dataclasses` | CPython `Lib/dataclasses.py` `_init_fn` |
| `lowering/key_arguments.py` | the `key=` of `sorted`, `min`, `max` and `list.sort` as a list comprehension of keys, a method such as `key=self.size` or `key=str.lower` as its call, and `key=d.get` over `d` as `d[k]` | `rustc_ast_lowering` |
| `lowering/patterns.py` | each `match` into an `if`/`elif` chain whose tests compare the subject or call `isinstance` and whose captures are assignments, also where the guard fails for one that is read after the `match` | `rustc_mir_build::builder::matches` |
| `lowering/stores.py` | `d[item.id] = item` with its key read first, and each statement that stores a name, `d[k] = item`, `self.last = item` or `xs.append(item)`, recorded with the place it stores into, so the error for a later use of the name writes the line that reads it back | `rustc_ast_lowering` |
| `lowering/templates.py` | each `str.format` and `str.format_map` call and `%` with a literal template rewritten into the f-string it means, its fields, and those inside a format spec, matched to its arguments or to the keys of one dict with CPython's messages, and a `*` width or precision as a field of the spec | CPython `Objects/stringlib/unicode_format.h`, `PyUnicode_Format` |
| `lowering/unpacking.py` | `a, *rest = xs` into one assignment per target, after a test that `xs` holds enough items, and `Reads`, which tells the rewrites here, in `lowering/choices.py`, `lowering/iterables.py`, `lowering/map_calls.py` and `lowering/stores.py` whether an expression may be written twice: not when it calls, reads a property or uses an operator that a class of the program defines as a method; and `JoinedLoops`, which reads `enumerate(zip(a, b))`, `for i, (k, v) in enumerate(d.items())` and a `zip` of a `zip` as one loop over all their parts; and `d["a"], d["b"] = x, y` as one store after the other; and `for p in d.items()` as a loop over keys and values, where `p[0]` and `p[1]` are read in place, or the pair is made when `p` is used whole; and `f(*g(x))` of two functions of the program with the result of `g` kept in a temporary first | `rustc_ast_lowering` destructuring assignment |
| `lowering/updates.py` | before inheritance: `__iadd__` and the other in-place operators of a class checked to return `self` at every end and written as methods that return nothing, with the mark that gives Python the object back | `rustc_ast_lowering`, Rust `AddAssign` |
| `lowering/walks.py` | a parameter that a function rebinds to a field or element of itself, as `node = node.after` while walking a structure, read through a local that borrows it, as `cur = node` first would, or for an `Any` through a copy that raises when it is changed in place | `rustc_ast_lowering` |

### `mir/`

MIR, its construction, the borrow checker and the passes over it (`rustc_mir_build`, `rustc_borrowck`, `rustc_mir_dataflow`, `rustc_mir_transform`).

| module | stage | modeled on |
|---|---|---|
| `mir/borrowck.py` | the borrow checker: walks each body with what `mir/moves.py` and `mir/reaching_loans.py` found at each point, and reports a use of a value that is moved or not assigned, a move out of a borrow, a change through a read-only borrow and an access that conflicts with a loan; the drop of an iterator whose generator has a `finally` or a `with` to run counts as a use of what it borrows, and a call that can enter an owned closure again is refused while a variable the closure captured and changes is borrowed; a copy is offered for a moved value only where nothing it was given to changes it | `rustc_borrowck/src/lib.rs`, its drop-liveness |
| `mir/reaching_loans.py` | which loans reach each point and which locals keep each of them: a forward dataflow where a local that takes a reference, an iterator or a lent result also keeps the loans behind it, and a loan ends when no live local keeps it | `rustc_borrowck/src/dataflow.rs` `Borrows` |
| `mir/moves.py` | which locals may be unassigned, moved or deleted at each point and which of their parts may be moved out: a forward dataflow that keeps the reason of each, with its note and fix, for the error at a later use | `rustc_mir_dataflow::impls` `MaybeUninitializedPlaces` |
| `mir/lost_changes.py` | whether a copy in place of a move would lose a change: the value is followed from the statement that hands it over through assignments, borrows, fields, module values, calls and callers, on the side that keeps it and on the side that gave it; a change on one side that the other still reads is named in the help, and no copy is written; a call of a function whose body has an error counts as a change | `rustc_mir_dataflow`, Facebook Infer summaries |
| `mir/stoppers.py` | the borrow checker's errors that disappear when the calls of a `-> None` function that never returns end their path: the body is checked again with those calls cut, and the error gets the fix that annotates the function `-> NoReturn`; and the error for a function that can reach its end without a value | `rustc_borrowck` calls with `target: None` |
| `mir/unassigned.py` | the edit for a variable that not every path has assigned: `x: T | None = None` before the first statement that names it, and `assert x is not None` before the read, by `syntax/unconditional.py`; none for a value that may be None itself, a loop variable, a `with` name, a part of another value or a name that a nested function also reads | |
| `mir/module_changes.py` | the functions that change a module value, in place or through a local that borrows a part of it, without `global` in the function the program wrote, and the edit that declares every one a function leaves out in one line, `global A, B`; a value the program does not name itself, as a library's table, needs none; and in a function whose lines a library put at the top level (`Program.unfolded`) the same, with the parameters it changes without `own` | `rustc_borrowck` `static mut` checks |
| `mir/load_order.py` | a call that CPython runs as the module loads and that reaches a function which reads a module value defined further down, found by the functions each call names once the class of every receiver is known and by the functions and methods lent to it as a value, with the calls that lead there as notes | CPython module execution |
| `mir/variants.py` | which optional, union, subclass and `Any` places may have changed since the program tested them: a forward dataflow that a test or an assignment of a known value clears and that a call, a drop, an `await` or a `yield` that may store another value sets, also by entering the same kept closure again, and the error for a use of the tested value after that, or of a None or a ruled out member that a test showed before it | `rustc_borrowck` match guards |
| `mir/late_reads.py` | a variable that a nested generator or coroutine captured by value and that is given another value while the iterator, the coroutine or its task is still used, where CPython would read the new one: a forward dataflow over the iterators and tasks that keep such a value | `rustc_borrowck` loans |
| `mir/build.py` | typed AST → MIR: the locals a function starts with, its body from the first check to the last drop, `if`, `assert`, `return`, `yield` and expression statements, the two tables from each kind of statement and expression to its function, and the `Entries` that the modules below reach them by | `rustc_mir_build` |
| `mir/module_starts.py` | the function that builds the module values of a bundle split into one per file and per import it stands behind, where a value of another file is borrowed as in any function | |
| `mir/build_exprs.py` | the value of each kind of expression written into a place: constants, names, attributes, subscripts and slices, operators, comparisons, `and`, `or` and `if` expressions, and the name of a type | `rustc_mir_build::builder::expr::into` |
| `mir/build_assign.py` | assignments, swaps, where a name that owns its value hands it over and takes the other, `old, x.f = x.f, new`, which moves the old value out, tuple targets, `del` and augmented assignments | `rustc_mir_build::builder::expr::stmt` |
| `mir/build_calls.py` | a call: its receiver and arguments, `isinstance` tests, `next`, `sorted` of a generator and an exception made without raising it | `rustc_mir_build::builder::expr::into` |
| `mir/build_raises.py` | `try` as a landing block with one catch per handler, the exception a handler holds and the name it gives, `raise` as a terminator that carries the exception, and the cause of `raise X from err` as its last operand | `rustc_mir_build` |
| `mir/build_await.py` | `await` as a terminator that polls a future in its own block, the future of `sleep`, `gather`, a task and `wait_for`, and the boxed frame of a recursive coroutine | `rustc_mir_build` `Await` lowering |
| `mir/build_displays.py` | list, set, dict and tuple displays, comprehensions and f-strings into MIR | `rustc_mir_build::builder::expr::into` |
| `mir/build_cursors.py` | `zip` and `enumerate` loops: one cursor per source that reports whether it has another item and binds it, tried in order as CPython's `zip` calls `next`, with the number `enumerate` gives beside them and the `strict=True` length check when the loop ends | CPython `zip_next`, `rustc_mir_build::builder` |
| `mir/build_loops.py` | `for` and `while` as counted loops over ranges, sequences, texts, dicts and iterators, `break` and `continue` | `rustc_mir_build::builder` |
| `mir/build_order.py` | the arguments of a call, display or operator in CPython's order, where a variable or field that a later one changes is borrowed after it, copied or taken last | CPython evaluation order, `rustc_mir_build::builder::expr::as_operand` |
| `mir/build_places.py` | the place each expression that names one stands for, a borrow of it, an expression as an operand, a value or a truth test, the value a lending function returns by reference, and the objects and keys of a statement that names them twice, worked out once | `rustc_mir_build::builder::expr::as_place`, `as_operand` |
| `mir/build_checks.py` | the `assert` before an `int` operation that can fail, and before each statement that reaches into a list, its bounds check | `rustc_mir_build::builder::expr::as_rvalue` `build_binary_op` |
| `mir/build_scopes.py` | what ends when: the temporaries of a statement, a temporary whose drop runs a `__del__` dropped once the value made from it is ready, and what `break`, `continue` and `return` leave | `rustc_mir_build::builder::scope` |
| `mir/build_state.py` | `BodyBuilder`, the blocks, locals, scope and loops of the body being built with the operations that add to them, and `Entries`, the three calls that lead from a low module back up to a statement, an expression or an assignment | `rustc_mir_build::builder::Builder` |
| `mir/check_bodies.py` | runs the borrow checker and the variant checker on each body, once over the program, first on the generic functions as they are written, with `T` as a type whose values can only move, and then on the copies of those that passed: `mir/changing.py` finds before it which lent values are changed, and the summaries are the same after it; where a borrow of an immutable value is in the way of a change, `mir/sharing.py` makes that variable a copy, where a hidden value of a statement, as the subject of a `match` or the manager of a `with`, is still borrowed at the end of that statement, it stays to the end of the function, and where a name must stand for a stored value or one still in use, `mir/pointers.py` makes it a pointer, and the body is checked with it | `rustc_borrowck::do_mir_borrowck` |
| `mir/held_values.py` | for each call of a Python package, the module values that must stay taken while it runs, because a borrow of them lives on or the body tested what they hold, in the function itself or in one that called it | Rust two-phase borrows, the other way round |
| `mir/snapshots.py` | for an extension module, a text, a number or a tuple of them of a module value that is read before a call of a Python package and used after it: read as a copy where the program reads it, so the package may call a function that gives the value another one; `TEXT += pkg.f()` adds to the text that was read before the call | CPython, whose stack holds the object a name had when it was read |
| `mir/changing.py` | a value a function lends that its caller changes: the arguments it may come from, and what those borrow from, borrowed to change it too, so the error for one that is read-only names it at the call | `rustc_hir_typeck` `convert_place_derefs_to_mutable` |
| `mir/rewrite.py` | a statement or terminator with some of its places or moves replaced: a local read through a pointer, renamed, or a move of another owner | `rustc_middle::mir::visit::MutVisitor` |
| `mir/pointers.py` | a local that is given a stored place, or a value whose first name is used again, as a pointer to that place; a new value it is also given lives in a hidden owner, and a move out of the name takes the value from its owner where a forward dataflow knows which one that is; the hidden owners of one name and type that a move may take from, as when two branches or loops give the name its values, become one; two names that exchange their values, one of them such a pointer, exchange the pointers | rustc `ReferencePropagation` |
| `mir/sharing.py` | a local that only takes copies of stored immutable values, as `name = person.name` or a loop over texts does, reads them in place through a reference, so no text is copied while nothing changes it | rustc `ReferencePropagation` |
| `mir/copies.py` | a move of an immutable value that is borrowed, a field or element, or used again becomes a copy | Mojo implicit copies, moved on last use |
| `mir/drops.py` | each drop elaborated by what is initialized there: kept, removed, opened into fields or guarded by a flag; each edge into a cleanup block, an unwind or the end of a named handler that raised, pointed into a shared drop chain | `rustc_mir_transform::elaborate_drops`, `rustc_mir_build::builder::scope::DropTree` |
| `mir/stack_checks.py` | in a program, the check of the stack at the start of a function kept only where the function may call itself again, directly or through others; an extension module keeps every one, as Python may call it with little stack left | CPython `Python/ceval.c` `_Py_EnterRecursiveCall` |
| `mir/summaries.py` | one summary of each function, for the facts that no signature states: which module values it reads and changes and which fields and module values it gives another value, through every call it makes, the functions its function values carry or that a stored function value may be, with the variables given to them, the `__del__` its drops run, also that of the results and exceptions of tasks that end with their last handle or later, and the `__str__` its f-strings run; which functions run as tasks, which generators run code when closed, which parameters are variables an owned closure captured, and whether another task can change a borrowed place while an `await` waits. The borrow checker only rejects with it, and `mir/ranges.py` only keeps checks with it | the summaries of Facebook Infer |
| `mir/endings.py` | the order in which the module values end after `main()`: from the last to the first, but one that a `__del__` reads after each value whose end runs that `__del__`; where no such order exists, which list, dict, set or optional is emptied before its items end, and the error where only objects are left to choose from; a start that raises leaves the values where that differs from the plain order | Rust drop check |
| `mir/chains.py` | the calls that lead from a statement to the function that changes a value, as notes of the error that a summary caused | `rustc_borrowck::diagnostics::explain_borrow` |
| `mir/lending.py` | where a lent result may come from: by the signature, every parameter and module value that can hold its type; by the body, the module value it is a part of, which needs `global` when a caller changes the result; and which locals of a body lead to its result | `rustc_borrowck` `universal_regions`, Rust lifetime elision |
| `mir/ranges.py` | deletes each `assert` of the MIR that a forward dataflow analysis proves: an `int` operation that cannot overflow, a divisor that is not zero, a list index that is in range because of a loop bound, a condition or an earlier check of the same index; a fact about `len(xs)` ends at anything that may change the list, as a call that may enter the same kept closure again, and no fact is kept about a list that is a module value | rustc `ConstProp`, LLVM `CorrelatedValuePropagation` |
| `mir/bounds.py` | the facts `mir/ranges.py` keeps: sparse difference constraints `x - y <= c` over `int` locals, the `len` of a list and zero, searched for the tightest bound, eliminated when a variable changes, joined and widened at loop headers | Miné's octagon and difference-bound domains |
| `mir/dataflow.py` | forward and backward worklist solver, and liveness | `rustc_mir_dataflow` |
| `mir/looped_copies.py` | the edit for a loop whose body changes the object that holds the items: a copy of the container, or a list of the keys of a dict, unless a call of the loop may change the container itself, whose new items CPython would loop over | `rustc_borrowck::diagnostics::conflict_errors` |
| `mir/conflicts.py` | the kinds of access the borrow checker tells apart, the message of each conflict with a borrow that is still used, and the edit for each: a key kept in a variable before its container is borrowed, a copy of an argument, a name read again after the statement in its way, unless a call there is handed the container and may move its items, or a field given its new value as its old one is taken out | `rustc_borrowck::diagnostics::conflict_errors` |
| `mir/origins.py` | whether a function that returns a part of a stored value may also return a new one: a walk back from its `return`s over the assignments that reach them, which picks between the fix `borrow[...]` and a copy | `rustc_mir_dataflow` reaching definitions |
| `mir/loans.py` | a loan and which places overlap it, which places each reference, iterator and closure may borrow from, which hidden values a name of the program holds a part of, and the order that drops an iterator before what it borrows | `rustc_borrowck::borrow_set`, `rustc_borrowck::places_conflict` |
| `mir/body.py` | places, operands, rvalues, statements, terminators, and what each reads, writes and moves | `rustc_middle::mir` |

### `resolve/`

Names, constants and the files of a program (`rustc_resolve`, `rustc_const_eval`, `ty_module_resolver`).

| module | stage | modeled on |
|---|---|---|
| `resolve/constant_arguments.py` | before the stages of the libraries that read a call at compile time: a module constant named in a call that a library's `literal_calls` picks, as `Field`, `Query` or `conint`, or as the default of a parameter or a class field, and operators over such constants, written as its value by `resolve/consteval.py`, so those stages read literals only; only for a program that imports a library with `literal_calls` | `rustc_const_eval` |
| `resolve/consteval.py` | module constants and default values, evaluated once at compile time | `rustc_const_eval` |
| `resolve/project.py` | the files of a program joined into one module before the front end reads it: each import of a project file read in CPython's import order, each file once, with the imports of other modules hoisted to the top, and a missing file, an import cycle that CPython breaks with `ImportError`, a name used in a file that does not define it and a type-only import used at run time rejected; two files may import different things under one name; `Project` holds the source and gives each run of the front end its joined tree | CPython `importlib` `_find_and_load`, rustc's module tree before name resolution |
| `resolve/repeated_imports.py` | two imports at the top of a file that give one name to different things, as each file is read after `resolve/decided.py`: the later one keeps the name, and the earlier one is taken out, or gets a name nothing uses where it is a project file, which still loads, or a module typethon lacks, which is still refused; the later one is refused where a line between the two reads the name; two imports that reach one definition, as through the `__init__.py` of a package, both stay | CPython `IMPORT_NAME`, `STORE_NAME` |
| `resolve/loads.py` | what a file does as it loads, asked before the files are joined: which files a file has loaded before it, whether an import inside a function may be read early, and whether a file raises `ImportError` itself; and the reading of a file | CPython `importlib` |
| `resolve/refused.py` | what CPython's compiler refuses after its parser took the text, as a `nonlocal` after the first use of its name or a late `from __future__` import: each file of a program that has no other error compiled by the running CPython | CPython `Python/symtable.c`, `Python/future.c` |
| `resolve/nested_imports.py` | an import inside a function, as each file is read after `resolve/decided.py`: moved to the top of the file, with a name of its own where the file gives that name to something else; one of a project file is read after every other file, so it may close an import cycle, and only when that file does nothing visible as it loads, as `resolve/quiet_files.py` finds; any other stays and is refused with the edit that moves it | CPython `Python/compile.c` `compiler_import` |
| `resolve/package_reads.py` | in an extension module, the packages above it that Python has run already: only one whose `__init__.py` a file takes a name from is joined into the module | |
| `resolve/rebound.py` | names that a function of a file gives another value by `global`, the reads of a variable that the program gives another value (of a module value only a number, a text or the like), which a library keeps where its call stands, and the errors for a `from` import of one and for `label += "x"` of an imported name, which CPython reads as a value of its own | CPython `IMPORT_FROM` |
| `resolve/quiet_files.py` | whether a file does nothing visible as it loads, so that loading it early shows no difference: each statement of its top level, and the body of each function and class of the file that these call, makes only calls of the builtins listed here, of `Library.pure`, of methods of texts, lists, sets and dicts, and of the quiet functions of the file and of the project files it imports, reads nothing of `Library.outside`, as `os.environ`, and stores into nothing that another file holds | LLVM `FunctionAttrs` |
| `resolve/nested_definitions.py` | a class defined in a function, as each file is read after `resolve/nested_imports.py`: moved before the function, or after the last definition its body names, when it reads no local, is no dataclass and makes no value; any other stays, with the reason in a mark that the checker's error states | Rust items inside a function |
| `resolve/packages.py` | in an extension module, each import of an installed package that typethon does not have, as a module value that a library loads where the import stands; in a program, a mark on the import, which `validate/imports.py` refuses with the command that builds a module | CPython `Python/ceval.c` `import_name` |
| `resolve/decided.py` | the branches whose answer is known when a file is compiled, as each file is read: an `if` over `sys.version_info`, `sys.platform`, `sys.implementation.name`, `os.name`, `hasattr` of an imported standard module or a constant set from the first four keeps the branch that runs, a `try` that only imports keeps the imports typethon has or the body of its `except ImportError`, and is refused where the import is installed and typethon lacks it, and the `else` of `if TYPE_CHECKING:` stands in its place, and a slice or an item of `sys.version_info` | mypy `reachability.py` |
| `resolve/declared_names.py` | as each file is read, `version: str` alone at the top level: its annotation moves to the next assignment of the name, and `a = b = 1` of a value that never changes becomes one assignment per name | `rustc_ast_lowering` |
| `resolve/file_names.py` | `__doc__` read as the docstring of its file, `NAME.__doc__` as that of a function or class of the file, and, in a program, `__file__` as its path and `__name__` as its module name, before the files are joined | CPython `Python/compile.c`, Rust `file!` |
| `resolve/package_versions.py` | in a program, `importlib.metadata.version(NAME)` read as the version installed beside the Python that compiles it, and a `try` around it as the branch that runs; in an extension module, a `try` of the top level that reads one as a function whose result the name is given | Rust `env!("CARGO_PKG_VERSION")` |
| `resolve/package_files.py` | `importlib.resources.files(PACKAGE)` read as the `Path` of the folder the package stands in when the program is compiled, and the other names of `importlib.resources` refused | Rust `include_str!` with `env!("CARGO_MANIFEST_DIR")` |
| `resolve/entry.py` | a guard that holds more than `main()`, as `sys.exit(main())`, or whose `main` has parameters or a result: its statements become the `main` of the compiler, which the later stages know, and the `main` of the program gets another name | `rustc_builtin_macros` test harness `main` |
| `resolve/project_rename.py` | the walk over each file's statements that replaces a name imported from another file, and `mod.name` of an imported module, with the name of the definition, and gives a definition whose name another file also uses a name no source text uses, with the names each function, class and comprehension binds read from `syntax/scopes.py`; a local variable named like an import of another file gets such a name; in the entry file, or a program of one file, a function, class or value named like a builtin gets such a name too, unless the name is a type or an exception, or the module reads it before the definition; two files may import different things under one name, and `import datetime as dt` may stand beside the class of that name | `rustc_resolve` |
| `resolve/resolve.py` | which variable each name refers to: one walk over a stack of comprehension, handler, loop and branch scopes; a name used only inside one `if`, assigned first in each branch, is a variable of its own in each; a name of a tuple target that nothing reads, or that the same target stores again and does not read, as `_` in `for _, _, x in rows`, is one of its own at each place | `rustc_resolve` |

### `expand/`

Decorators and library forms expanded before validation (`rustc_expand`), and the libraries written in typethon added to the program (`rustc_builtin_macros`).

| module | stage | modeled on |
|---|---|---|
| `expand/library_definitions.py` | the libraries written in typethon added to the program: each `from itertools import chain` or `import itertools` is replaced by copies of the definitions the program names and those they use, renamed so none meets the program's names, with every position before line one so no message points into them; and which module a class of a library is imported from in an edit, or that no module offers it | rustc's `std` crate, whose items a program reaches by `use` and which compiles with it |
| `expand/library_uses.py` | each use of a library name in the program written as the name of its definition: a call picks the definition for its arguments by the `overloads` of the library's record, and what the library's `Forms` make of a call, an annotation or a decorated function is written in its place; and `Names`, the name each definition gets | `rustc_builtin_macros` |
| `expand/library_imports.py` | which names of the program an import of a library written in typethon binds, and the errors for a name the library lacks and for one the program defines again | `rustc_resolve::imports` |
| `expand/library_source.py` | the `definitions.py` of a library read once, of an `if sys.version_info >= (3, N):` only the branch of the running CPython: its imports, its definitions by name, the names a program may import, and the values it takes from the running CPython | `rustc_metadata::creader` |
| `expand/decorators.py` | before everything else: each decorator written in the program applied at compile time, the wrapper copied once per decorated function with `*args: P.args, **kwargs: P.kwargs` written as the function's own parameters and `func(*args, **kwargs)` as a direct call of the original, which is kept under a name of its own; a decorator's arguments, `nonlocal` variables and `func.__name__` become values written in place, a parameter named like a module name that the wrapper reads gets another name in a copy that the decorated name hands its arguments to, `@functools.wraps(func)` and `ParamSpec` leave no trace, and a decorator that is only used this way is removed | C++ template instantiation, Rust `macro_rules!` expansion |
| `expand/chosen_callees.py` | after `expand/decorators.py`, before the stages that rewrite a call by the name it calls: `cls = A if test else B` of a name that a function only calls in the statements after it: the number of the chosen function or class kept in a variable, and each `cls(x)` written as `A(x)` or `B(x)` by that number, a `raise cls(x)` as an `if` | `rustc_ast_lowering` |
| `expand/enum_lower.py` | before the web stages: each method, `@property`, `@staticmethod` and `@classmethod` of an enum lifted into a function `Enum__name` after the class, `Enum.NAME = OTHER` aliases, the values of an enum with tuple, float or `__init__` values as one function per field that picks the member's constant, `len(Enum)`, `Enum["NAME"]` and `m in Enum` as constants and calls; a member stays a small integer | CPython `Lib/enum.py`, `rustc_ast_lowering` |
| `expand/record_lower.py` | after `expand/enum_lower.py`, with its `lift`: each method, `@property`, `@staticmethod`, `@classmethod` and `__str__` of a `NamedTuple` lifted into a function after the class, so the value stays a plain struct | CPython `Lib/collections/__init__.py` `namedtuple` |
| `expand/flag_lower.py` | before the web stages: each `class P(Flag)` into a plain class that holds the int `value`, checks it as `Flag`'s default `STRICT` boundary does, has `|`, `&`, `^`, `~`, `in`, truth, `==`, iteration, `name`, `str` and `repr` as methods, each `P.NAME` read as `P(value)` and a loop over `P` as a list; the class is given the rules of one that is shared freely and is a key, and in an extension module a class constant per member | CPython `Lib/enum.py` `Flag` |
| `expand/quoted_annotations.py` | first of all: a quoted annotation that names a module or an imported name, as `"datetime.date"`, or a type variable inside another type, as `list["Tree[T]"]`, written without its quotes, with a mark that keeps the check of CPython's order of evaluation off it | CPython `Lib/typing.py` `ForwardRef` |
| `expand/shadowed_imports.py` | after `expand/quoted_annotations.py`: an import whose name a function, a class or a comprehension also gives to a value of its own, as the parameter `html` beside `import html`, or whose name is that of another module, as `import json as os`, imported under a name nothing uses, which each read of the import takes, so a name that a library stage writes for a module meets no import of the program; done again before the libraries are added, for the names that the code of a stage, as that of `argparse`, binds | `rustc_resolve` ribs |
| `expand/tracebacks.py` | after `expand/shadowed_imports.py`: the `TracebackType` of the third parameter of `__exit__` and `__aexit__` read as `object`, its import taken out, and the type refused anywhere else | |
| `expand/open_modes.py` | after `expand/tracebacks.py`: a variable that a function gives only modes such as `"a"` and `"w"`, written at each `open` it is passed to as the choice between those texts, so every later stage reads the mode there | `rustc_const_eval` |
| `expand/module_names.py` | before everything else: `import uuid`, `import typing as t` and `from datetime import datetime as dt` read as the names later stages know: each `uuid.uuid4` and `dt` in the program becomes the name `uuid4` or `datetime`, imported by `from`, and a name the program also defines is refused; `from time import sleep` of a library called through its module becomes `time.sleep`, and `import a, b` one import each | CPython `Python/compile.c` `compiler_from_import` |
| `expand/type_aliases.py` | after `expand/module_names.py`: a type alias of the module, `Kind = Literal["a", "b"]` or `Ids: TypeAlias = list[int]`, written out in each annotation that names it, so the library stages read the type itself, with the metadata of an `Annotated`; an alias of a whole JSON value that names itself is read as `Any`, and any other that does is refused; then a second name of a class, an exception, a builtin type, a tuple of them or a function, `error = ParseError`, `NUMBERS = (int, float)` or `_strip = strip`, read as what it names wherever it is used, and where the name it stands for is taken there, the function defined a second time | `rustc_hir_analysis` type alias expansion |
| `expand/unreached.py` | after `expand/type_aliases.py`: a last `case _:` that only calls `assert_never` of `typing` taken out, so the check of a `match` finds the value that no case covers, and the call refused anywhere else | mypy `assert_never` |
| `expand/body_defaults.py` | after `expand/unreached.py`: the default of a `@dataclass` field that names a constant of the class body above it, written as that constant's value, because a value of the module may have the same name; one that the class body works out is refused | CPython class namespaces |
| `expand/typed_dicts.py` | before `collect_web`: each `class M(TypedDict)` into a `@dataclass(kw_only=True)` class with one field per key, a `NotRequired` key as `T | None`, a hidden `ttd_order` that holds which keys are present in the order they were set, and the methods that print, compare, count, iterate, read, set and remove them as a dict does; each site `Modes.keyed` names rewritten into a field, a call of one of those methods or a call of the class, and an `update` whose values are not free to work out late into a call of a method made for its keys | mypy `typeddict.py`, CPython `dict` |
| `expand/unused.py` | last of the stages before validation: the functions, classes and methods that a library added and nothing names, found by following names from the program's code, taken out, so no later stage works on them; `Expansion.called` holds the names that only the checker or the C of a library uses, and `Library.variants` the ones an argument picks | rustc's collection of mono items, `gcc -ffunction-sections` with `--gc-sections` |

### `validate/`

The shape of modules, classes and signatures (`rustc_ast_passes`).

| module | stage | modeled on |
|---|---|---|
| `validate/function_rules.py` | after `syntax.validate`: which functions may leave out the return annotation (`main` and `__init__` are given `-> None`, an extension module, a generator, a decorated, abstract or generic function keep the demand), and the `global NAME` statements of a function: checked, taken out and recorded for `resolve/resolve.py` | TypeScript return type inference, CPython `symtable` |
| `validate/global_targets.py` | in `validate/function_rules.py`: a `global` name that a tuple, a `for` or a `with` assigns, given its value by a statement of its own after it, as is each part behind it, so the parts are stored from left to right | CPython `STORE_GLOBAL` |
| `validate/syntax.py` | the order a module is validated in, which statements may stand at the top level and what each declares | CPython `Python/ast.c` |
| `validate/class_kinds.py` | what a top-level class is: an enum, an exception, a named tuple, a plain or a generic class, and the base it may have | CPython `Python/ast.c` |
| `validate/type_names.py` | the names a module gives to types: aliases, `NewType` and `TypeVar`, which functions are generic, and the protocols bound to type variables | `rustc_hir_analysis::collect` |
| `validate/constant_shape.py` | the values a constant of a module or a class may have, which assignment builds a value when the module loads, and `float("inf")` in a default or a module or class assignment written as its value | `rustc_const_eval` |
| `validate/annotation_names.py` | the annotations of a module: the names of `typing` and `contextlib` that need an import; and, read from the text of each file without `from __future__ import annotations`, a name that CPython does not have yet where it evaluates an annotation, or that is a function there; and, for a CPython before 3.14, which evaluates them as the class loads, `date: date | None = None`, whose annotation reads the value just stored in the field, reported where no library has refused the same class | CPython `Python/future.c`, `Python/symtable.c` |
| `validate/raised_names.py` | the exception classes an `except` and a `raise` name | CPython `Python/ast.c` |
| `validate/library_constants.py` | the value of a literal and of an item or a slice of one, which `resolve/decided.py` reads too; and each constant of a library's module, as `math.pi` or `sys.maxsize`, and an item or a slice of one, as `sys.version_info[:2]`, written as its value | `rustc_const_eval` |
| `validate/builtin_names.py` | the builtin names a program may use, and the error for a name that is not defined | CPython `Python/bltinmodule.c` |
| `validate/module.py` | `Module`, what validation read from the tree: its classes, functions, constants and values by name, and `settle`, which takes the failed items and the items that use them out of each of those tables | `rustc_resolve` module data, `rustc_errors` poisoned types (`ty::Error`) |
| `validate/shown_results.py` | the result that the source of a function shows without checking it, for the edit of one that must be written: the one type of its literals, plain parameters and fields, simple operations and new objects, `Iterator[T]` from what a generator yields, and for an abstract method the result all its overrides have | TypeScript's quick fix "infer from usage" |
| `validate/generator_types.py` | the return annotation of a generator: `Generator[T]` and `AsyncGenerator[T]` read as `Iterator[T]` and `AsyncIterator[T]`, the result `R` of `Generator[T, None, R]`, a body that is one `return iter(xs)` or `return (f(x) for x in xs)` read as `yield from` of it, also without a result type, and the error with its fix for one annotated otherwise | CPython `Python/symtable.c` `ste_generator` |
| `validate/entry_guard.py` | the `if __name__ == "__main__"` guard: once, at the end | |
| `validate/exception_classes.py` | an exception class with fields into a class whose objects a `raise` throws, with the text CPython keeps in `args` computed where the object is made, and in an extension module also the `repr` of `args`, from which Python gets the tuple; and `super().__str__()` in a method of one as that text | CPython `BaseException_new` |
| `validate/imports.py` | the modules and names a program may import, what to write for one typethon lacks, and the edit that moves an import out of a function to the top of the file | |
| `validate/markers.py` | the markers a class and its methods carry that only the checker of the source reads: `ABC`, `Protocol`, `@abstractmethod`, `@override` and `@name.setter` are erased, the abstract methods each class leaves, by a method or a constant of its body or its bases, are counted for the error at a call that builds it, a protocol becomes a type variable bound to it on each parameter that names it directly, and stays a type of its own everywhere else, and a setter becomes a method of its own | `abc`, `typing.Protocol`, mypy's protocol check |
| `validate/module_values.py` | module-level lists, dicts, sets and objects: which top-level assignments build a value when the module loads, `A, B = 1, 2` and `A = B = 0` as one assignment per name, the order they and what they call must be defined in, where a method is followed only for a receiver whose class the source names, as `cache = Cache()` or `cache: Cache`, and `mir/load_order.py` answers for the rest, and the function that builds them all once before `main()`, whose locals become the static values every other function borrows read-only | CPython module execution; Rust `static` with a `LazyLock` |
| `validate/shared_attributes.py` | before `validate/syntax.py`: a class constant that code assigns through its class, `Counter.count += 1` or `cls.count += 1`, and one of a plain class whose value is computed, as `token = re.compile(...)` or `names = {}`, and one of any class that holds None, into a module value `Counter__count` the assigning function declares `global`, which the constant's property returns, or lends where the value is computed | CPython class attribute lookup |
| `validate/exception_bases.py` | in `validate/exception_classes.py`: an exception class with several bases, `class NotFound(AppError, KeyError)`: whether CPython can build it, tried with empty classes of the same bases, and which of the bases holds the fields | CPython `Objects/typeobject.c` `best_base`, `mro_implementation` |
| `validate/exception_dataclasses.py` | before `validate/exception_classes.py`: a `@dataclass` that extends an exception given the `__init__` and `__repr__` its fields and those of its dataclass base mean, read past a plain class between two dataclasses; a `__post_init__` that names a variable like a field stays a method, which that `__init__` calls | CPython `Lib/dataclasses.py` |
| `validate/class_defaults.py` | in `validate/shared_attributes.py`, before those: a value in a class body that a method sets on `self`, refused with the edit that sets it in `__init__`, unless a class below or a read of the class needs the value where it is, and `NAME: T = value` of a plain class that no method sets read as `ClassVar[T]`, as is a `name = None` whose base wrote the type | rustc's error for a field given a value in a `struct` |
| `validate/default_values.py` | in `validate/syntax.py`: a default that is worked out, as `names: list[str] = ["a"]`, `root: Path = Path("x")` or `warn: Callable[[str], None] = lambda _: None`, as a module value before the function, which CPython also makes once; the same for a field of a `@dataclass`; and a `default_factory=lambda: ...` that holds a comprehension or a lambda as a function of its own | CPython `Objects/funcobject.c` `func_defaults` |
| `validate/method_aliases.py` | in `validate/shared_attributes.py`: a second name of a method in its class body, `__repr__ = __str__`, as a copy of the method under that name, so a subclass that overrides one keeps the other | CPython class namespaces |
| `validate/exports.py` | `__all__`: its names read once, each checked to be bound by the file itself, as an imported module is, in a program that runs and to be one Python can take from an extension module, and the edit that takes a name out | CPython `import *` |
| `validate/class_shape.py` | class, enum, named tuple and exception shape: the fields, methods and decorators a class body may hold | CPython `Python/ast.c` |
| `validate/dataclass_shape.py` | the options of `@dataclass(...)`, each `field(...)` and the expression a `default_factory` makes | CPython `Lib/dataclasses.py` |
| `validate/own_class.py` | `__eq__(self, other: object)` and `__ne__`: each `isinstance(other, C)` worked out as true, because typethon compares objects of one class, and the branches that never run taken out; and a `__ne__` that only negates `==`, which is left out | CPython `Objects/typeobject.c` |
| `validate/special_methods.py` | what to write in place of each special method typethon does not have, and the three parameters of `__exit__`, also written `*args` | CPython data model |
| `validate/spellings.py` | first of the package: forms with the same meaning written one way, so the later stages know one of them: `x.__class__` as `type(x)`, `super(C, self)` and, in a program without multiple inheritance, `Base.m(self)` as `super().m()`, `-1` as one constant, the keywords of a builtin such as `int(t, base=2)` by position, `str(b, encoding)` as `b.decode(encoding)`, `IOError` as `OSError`, and a target `[a, b]` as `(a, b)`, and before that `super()` in a function, lambda or generator inside a method refused with `super(C, self)` | `rustc_ast_lowering` |
| `validate/nested_classes.py` | before `validate/syntax.py`: each class or enum written in a class body moved before its outer class under its own name, and `Outer.Inner`, or `self.Inner` in a method of `Outer` or a subclass, read as `Inner`; an enum, a `Flag` and a `NamedTuple`, with the classes around them, before `expand/flag_lower.py`, which reads only the classes of the top level | CPython class namespaces |

### `middle/`

The typed program and the types and tables every later stage reads (`rustc_middle`).

| module | stage | modeled on |
|---|---|---|
| `middle/callables.py` | the signature of a function value, and the future that a call of one with the result `Awaitable[T]` gives | Rust `Box<dyn Future>` |
| `middle/conversions.py` | builtin conversions such as `int`, `round` and `divmod`: the types each takes, the type it gives and the C that computes it, and `str` methods by name, read by the checker and the emitter | |
| `middle/contracts.py` | the fix that writes a contract into a signature: `inout[...]` or `own[...]` on a parameter its function changes or keeps, in every class that has the method, `borrow[...]` around a result that is a part of a parameter, and the type of a parameter, a result or a module table written without one | `rustc_borrowck::diagnostics::mutability_errors`, `rustc_hir_analysis` placeholder types |
| `middle/library.py` | what a library gives the compiler, as data: its typed C functions, the calls whose C it writes from their types, the functions, methods and types it adds, the type of a result that its place decides where none does (`unplaced`), as the rows of a query, the distinct types it declares over a builtin type (`Distinct`), the names a program imports from it and how the program's uses of them are written alike, the constants, the rewrite of a function that uses it, the C headers it brings, in the order they are emitted, each a `Header` with the headers it needs, its link flags and the C that comes before it, the ones each of its types needs (`type_headers`), and the C its programs start with, the exceptions it adds and where they stand in the table (`Errors`), which classes of its source are handles shared freely, lend what they were given, hold a `bytes` that is read in their place or give each copy a number of its own (`ClassRules`) and the types only its own source names; the `Stage`s it runs before validation, each in a `Phase`, over the `Expansion` they share, what it does after type checking, whether a program is one it serves, the modules whose imports its stages take out, the calls whose constants are written out (`LiteralCalls` of `middle/literal_calls.py`), the properties whose value stays (`steady`), what it adds to another library, the function a program runs last (`runs_last`), the names its stages write into the program (`writes`), for which `resolve/project.py` gives a definition of the program another name; for a module written in typethon, the file that holds its definitions, which definition a call picks for its arguments, the forms of a name that a program may import (`offers`), the names that work in one form only and its `Forms`, which rewrite the program's calls, annotations and decorated functions through `Rewriting`; `Site`, what such a check may ask the checker; and `Libraries`, the table the driver hands to the checker and the emitter | mypy `plugin.py`, mypyc `irbuild/specialize.py` |
| `middle/limits.py` | what the declaration of a C function says of an argument or its result beside the type: the range of an integer that the C takes as a type narrower than 64 bits, with the C type, the least and the largest value, and the exception and texts CPython has for one outside; `Passed`, a text the C hands on to the system, which refuses a NUL in it; `Kept`, a counted handle the C holds after it returns, where anything else is copied; and `Waits`, a call that may wait for the system. `codegen/emit_func.py` writes the check and the cast before the call, and `tests/repo/test_entrances.py` reads the same facts from the C and compares | CPython Argument Clinic `int` and `unsigned_int` converters |
| `middle/natives.py` | typed C functions the compiler's own typethon source calls by name, with the types each takes and gives, what `middle/limits.py` says of each argument and the headers it needs, the indenting of its lines, and the parsing of that source into nodes placed at the code it stands for | `rustc_codegen_ssa::mir::intrinsic` |
| `middle/special.py` | the special methods a class may define, their parameter counts and result types, and which classes show, compare and order by a method of their own, read by the checker, the builder and the emitter | CPython data model |
| `middle/bundle.py` | the files of a joined program: where each definition stands, what each file imports and before which statement, which ones are listed, and what a listed one gives Python | |
| `middle/held_classes.py` | which classes the fields of a class hold, and the classes that hold themselves, whose optional fields stand behind a pointer | `rustc_middle::ty::layout` |
| `middle/key_calls.py` | the set operators whose operands are the keys of a dict, read in place where the checker made a set of them, and `d.get(k, other)` | |
| `middle/intrinsic.py` | the name of each builtin operation that the checker picks and the emitter writes as C | `rustc_middle::ty::IntrinsicDef` |
| `middle/program.py` | the typed program: functions, classes and side tables, with the bindings `resolve/resolve.py` and the keys `lowering/lower.py` fill | `rustc_middle::ty` |
| `middle/encoding_names.py` | every spelling of an encoding that the running CPython knows, and the codec it means | CPython `Lib/encodings/` |
| `middle/format_spec.py` | f-string format specs written out in the code, parsed once for checking and emitting; `runtime/objects/format_spec.h` parses the others while the program runs | CPython `Python/formatter_unicode.c` |
| `middle/near_names.py` | the name of the program that is spelled almost as one nothing defines, as `append` for `apend`, for the help and the edit of an unknown name, type, field, method, enum member or keyword | `rustc_span::edit_distance` |
| `middle/version.py` | the version of the running CPython as one number | |
| `middle/function_names.py` | the names the compiler gives to nested functions, lambdas, copies of an inherited method and the function that builds the module values, and which names a module shows Python | `rustc_middle::ty::print` |
| `middle/exceptions.py` | the classes of exceptions that the language and its libraries have, with the bases of each, and the ancestors of one | CPython `Objects/exceptions.c` |
| `middle/typed_keys.py` | the keys of a TypedDict and the names of the methods `expand/typed_dicts.py` writes for them | |
| `middle/shared_copies.py` | the error for an operation that puts the same objects in two containers in CPython, and its edit, `copy.deepcopy` around each stored value the operation takes | |
| `middle/literal_calls.py` | which calls of a library take constants that are written out before its stages, and which of their keywords take a value that a constructor makes, as `Field(gt=Decimal("0.5"))` | `rustc_const_eval` |
| `middle/json_keys.py` | which types are a key of a JSON object, and which types an `Any` is made from | CPython `Modules/_json.c` `encoder_encode_key_value` |
| `middle/types.py` | type model; `LitT` and `NewT` are `Prim`s that compare equal to their base, so every stage below the checker sees `str` or `int`, `NeverT`, the result of a function that never returns, compares equal to `None` in the same way, and `refined_slot` is where the checker keeps the values and the distinct type; an `OpaqueT` is a type a library declares, whose `OpaqueRules` give its operators, comparisons, conversions, attributes, format spec, JSON, the base types a value stands for and the class of Python it crosses as (`PythonTwin`) as data; a `ClassT` carries the `ClassRules` its library gave it and a `CoroT` the C future it is, and `Exceptions` joins the exceptions of the language and the libraries with those of the program | TypeScript literal types, mypy `NewType` |

### `syntax/`

Helpers over the syntax tree (`rustc_ast`).

| module | stage | modeled on |
|---|---|---|
| `syntax/walk.py` | `walk`, `children`, `copied`, `Visitor` and `Transformer`: `ast.walk`, `ast.iter_child_nodes`, `copy.deepcopy`, `ast.NodeVisitor` and `ast.NodeTransformer` with the fields that hold nodes and the method of each node class looked up once per class; the nodes of a function without those of the functions inside it, and the parent of each node; `Written`, the mark of a node that stands for code of the program, which a copy shares | CPython `Lib/ast.py` |
| `syntax/scope_renames.py` | every use of a parameter or local in the written source, with the nested functions and comprehensions that read it and the calls that pass it by keyword, under a new name; it tells whether each such call was found | `rustc_resolve` ribs |
| `syntax/free_methods.py` | the edit for a method that `__init__` calls before every field is set: `@staticmethod`, when neither it nor the methods it calls read a field, or the fields it reads as its parameters, when they are set before the call; and the help where neither is possible | clippy `unused_self` |
| `syntax/handed_keywords.py` | the keywords that every call of a function passes into its `**kwargs`, followed through the functions that hand theirs on, also from another file or through an object whose class is known, no answer where one call cannot be read; and the edit that writes them, or nothing, in place of the parameter and of the `**kwargs` in the call it is handed to | `rustc_resolve` ribs |
| `syntax/keyword_reads.py` | the keys a function takes out of its `**kwargs` or puts in before it hands them on, as `kwargs.pop("headers", {})`, `kwargs.setdefault("timeout", 3)` and `kwargs["json"] = body`: which keywords are left at the call, the default each parameter gets, and the edits that read the parameter in place of each | `rustc_mir_dataflow` |
| `syntax/claimed_types.py` | the edit for `cast` of `typing`: `return cast(T, v)` as `return v` where the result has a type, and `x = cast(T, v)` as `x: T = v`; any other as `v`, which is an unsafe edit because no written type then checks the value | clippy `useless_conversion` |
| `syntax/overloads.py` | the edit for `overload` of `typing`: each `@overload` whose body is `...` taken out, where the function that Python keeps stands below it | pyupgrade |
| `syntax/typed_before.py` | the line `name: str = x["name"]` to put before the statement that reads `x["name"]`, with a name nothing uses, or the annotation of the one assignment that gives a variable its value; the same line above is used again | clippy, the other way round of `redundant_locals` |
| `syntax/method_names.py` | the edit for a method kept in a variable that is only called, as `push = out.append` or `find = re.compile(p).match`: the method written at each call; and for a part of an `Any` kept in a variable that is then changed, as `rules = node["rules"]`: the part written at each use; none where a use would read another object by the same words, as one in a nested function with a parameter of that name, or one that a loop reaches with its next item | clippy `redundant_closure`, the other way round |
| `syntax/unconditional.py` | whether a statement of the written source always reads a name or a field, not only on one side of an `and` or in a lambda, the parts of the statement that run before the read, the line `assert x is not None` to put before it, unless one of those parts may change `x`, or the read stands where an exception that a None raises is caught, and the line that gives a name to the new value whose part a method lends; and the statement before which a variable that some paths leave unassigned starts as None | clippy `option_unwrap_used`, the other way round |
| `syntax/needless_locks.py` | the edits that take the locks of `threading` out of a file that uses the module for nothing else: each `with` over one is replaced by its body, or loses the lock where it also holds something else, and the lock, a line that hands it to another object and the import go; the errors of each such `with` are held back, as the one fix answers them | Rust, where a type that is not shared needs no `Mutex` |
| `syntax/needless_tracebacks.py` | the edits that take `traceback` out of a file that only calls `print_exc()` and `format_exc()` inside handlers: each call becomes the class and the text of the exception the handler caught, which gets a name where it has none, and the imports go, also those in a function; no edit where one use of the module is another | Rust, where an error is printed by its `Display` |
| `syntax/shown.py` | the values that a function prints as they are, without a format, so an edit that makes a whole number a float is not written where it would print `3.0` for `3` | clippy `lossy_float_literal`, the other way round |
| `syntax/branches.py` | an `if` or `elif` of the written source whose test has one answer, replaced by the branch that runs, a statement taken out of its block, and whether the program goes on after a `match` that no case answers | clippy `needless_bool` |
| `syntax/call_effects.py` | whether statements or calls of the written source may change what an expression reads, by the functions of the file they reach, so an edit does not move the read before them | LLVM `FunctionAttrs` |
| `syntax/field_order.py` | the edit for a field that `__init__` sets after a statement that uses the whole object: the assignment moved before that statement, or copied there when a method sets the field too; an unsafe edit that names each value that runs code or may raise, as it then runs earlier; none where a statement between may change what the value reads | clippy `field_reassign_with_default` |
| `syntax/rebinding.py` | which uses of a name in the written source read the value one assignment, `for` or `with` gives it, found in the source text because lowering has changed the tree, with the f-strings that hold it rewritten and compared as trees; after a `try` whose handlers all leave and after a `while True` that only that value leaves, the statements that follow read it too; no answer where a loop, a branch, a nested function or `global` reads both values; and a new name that neither the function, the module nor `builtins` has | `rustc_resolve` ribs |
| `syntax/scopes.py` | which names a function, lambda, class or comprehension binds and how (parameter, assignment, `:=` in a comprehension, `del`, handler, `match` capture, definition, loop target), as a table of scopes built in one walk; which scope a name read in one refers to; the visitors that rename or hide names by scope; and the second copy of a body, whose functions get names of their own | CPython `Python/symtable.c` |
| `syntax/contracts.py` | the contract written in an annotation, `inout[T]` or `own[T]` of a parameter and `borrow[T]` of a result, and the type inside it; the only reader of a written contract, which takes `borrow` off each result before the other stages read it | `rustc_ast::ast::BindingMode` |
| `syntax/loose_types.py` | an annotation that names a container without what it holds, as `list` or `list[dict]`: taken off its parameter, result, variable or field and kept beside it, so the checker infers that type as one left out and the fix writes it in its place, if it is that kind of container | TypeScript's quick fix "infer from usage" |
| `syntax/annotation_parts.py` | the parts of a written annotation: the name a subscript is of, the type and the metadata inside `Annotated[...]`, which only this module unwraps, and all the metadata in a tree, the members of a union and their source text in the order written, the type inside a quoted annotation, and the type arguments and type variables of a generic one | `rustc_ast::util` |
| `syntax/import_forms.py` | `from re import compile as rx` and `import re as regex` written as `re.compile` and `re` in every scope that does not define the name again, with a mark on each `re` it writes that keeps it apart from a variable of that name, and before that a mark on each name of the program that is spelled as a module it did not import whole, so `reads_module` tells a library which `random` is the module; `from email import encoders` written as an import of the module for the packages a library names; over the table of `syntax/imports.py` | CPython `Python/compile.c` `compiler_from_import` |
| `syntax/imports.py` | the import table: each imported name with the name it binds, the module and member it stands for and its statement, the removal of names from their statements, and whether a module or a name is imported | `rustc_resolve::imports` |
| `syntax/substitution.py` | names replaced by the expressions they stand for, as the parameter of a `map` lambda, a decorator's variables, the `cls` of a class method, a capture in a `match` guard and a name of a nested comprehension target are, except where a comprehension, lambda or nested function binds the name again | `rustc_resolve` ribs |
| `syntax/compile_time.py` | an expression of literals, `str` methods and builtins evaluated when the program is compiled, for `generate_unique_id_function` and the default a `PlainSerializer` writes in a schema | `rustc_const_eval` |
| `syntax/arguments.py` | the parameters a function declares, with their defaults, and the one binder of a call: `bind` gives each parameter its argument, with what is left for `*args` and `**kwargs`, or says what does not fit (too many, missing, unknown name, given twice, a `**` nothing takes), and each caller words its own error; and a default written in place of each argument left out | CPython `Python/ceval.c` `initialize_locals` |
| `syntax/comprehensions.py` | the parts of a comprehension a stage writes: a loop that binds one name to each item, a pair of names to bind, and the list that one only filters | `rustc_ast::util` |
| `syntax/made_names.py` | the names that no program can spell: a name that starts with `ttw__` in the source of a library or in source text the compiler writes becomes one that starts with `$`, so a hidden field, method, parameter or class of a library is out of reach of the program and meets none of its names; `tests/repo/test_hidden_members.py` compares each library class with the one of CPython it stands for | rustc macro hygiene |
| `syntax/new_nodes.py` | the nodes the compiler writes, each placed at the code it stands for: a name read or stored, a call, an attribute, an assignment, a display of constants, an f-string and an import; the call of a builtin carries the mark of `syntax/scopes.py` that keeps its name apart from a variable of that name | `rustc_expand::build` |
| `syntax/flow.py` | whether control passes the end of a block, the loops that never end, the first `return` of a function, and the `yield`s that stand in a `try` with handlers | `rustc_passes::liveness` |
| `syntax/statements.py` | what a statement is and does: the names, places and value of an assignment, the call it makes, the item it yields, the classes a handler catches and the docstring of a body; the line of a module where new statements go; and a rewrite applied to each statement of a block | `rustc_ast::util` |
| `syntax/names.py` | the names a tree reads and stores, the attributes it names, the words in a text, and a name that is not taken yet | `rustc_ast::util` |
| `syntax/declarations.py` | the functions and classes a tree declares, by name and by decorator, and the annotated fields of a class | `rustc_ast::util` |
| `syntax/calls.py` | what a call calls, by name or by method, and the arguments it is given, by position and by keyword | `rustc_ast::util` |
| `syntax/expressions.py` | what one expression is, read from its shape alone: a literal and its value, a display and its items, a dotted name, an access path, a test, the branches of an `if` expression, and whether two expressions are the same | `rustc_ast::util` |
| `syntax/astutil.py` | where a node stands and the code it stands for: `placed` puts a node the compiler made at the code it replaces, `source_text` prints that code, `operand_text` the same as a part of a larger expression, with the parentheses it needs, and `tree_text` the node itself; the order of nodes in the source; and the marks a node carries, as that of a coroutine. It is the only module that calls `ast.copy_location` and `ast.unparse` | `rustc_span` |

### `diagnostics/`

Errors, their codes and the explanation of each (`rustc_errors`, `rustc_error_codes`).

| module | stage | modeled on |
|---|---|---|
| `diagnostics/printed.py` | the diagnostics of a program as text, with the lines they point at, and as JSON | `rustc_errors::emitter`, `rustc_errors::json` |
| `diagnostics/errors.py` | `CompileError` and its diagnostics: code, span, notes and fix; and the names and generic forms that the compiler's own names stand for, so an annotation in a fix is written as the program would, and `copy.deepcopy` under another import where a name `copy` of the program stands in the way; and `Fit`, how an edit stands among the lines of its file, or among the tokens of a call for an argument added after its last one: a line before or after a statement, or a statement taken out, with the indentation of that statement and `; ` where two share a line, and help alone where neither can be written; and the fix whose edits leave a file Python cannot read, which becomes a help without an edit | `rustc_errors` |
| `diagnostics/call_tokens.py` | where an edit goes among the tokens of a definition or a call: after the parameters, and after the last argument with the `, ` it needs, which a comment, a trailing comma or parentheses around the argument do not move | `rustc_errors` suggestions |
| `diagnostics/load_order.py` | which files a file has loaded once it is imported, so an edit that needs a name of a file that loads the edited one writes the import under `if TYPE_CHECKING:` | CPython `importlib` |
| `diagnostics/private_names.py` | each `__name` in a class body written as `_Class__name` where a file is parsed, which is all that the stages know of private names, and written as in the source again in a message or an edit that stands inside that class | CPython `Python/compile.c` `_Py_Mangle` |
| `diagnostics/codes.py` | the error codes, one kebab-case name per rule, each explained in `diagnostics/explain/CODE.md` with a rejected and an accepted program that `tests/compiler/test_codes.py` compiles | ty and mypy error codes, `rustc_error_codes` |

A new language feature touches the stages in this order: a function of `typeck/` types it, listed in the table of `typeck/expressions.py` or `typeck/statements.py` when it is a new kind of node, `mir/build.py` lowers it to existing MIR
constructs, `mir/borrowck.py` learns a rule only if the feature adds a new kind of access, and `codegen/emit_program.py` prints it.
A new module goes into the package of its stage, at its place in that package's `layers` list.

## How it is built

1. `ast.parse` reads the file; `inout[T]` and `own[T]` are ordinary annotations. A file that imports `pydantic` goes through `libraries/pydantic/rewrite.py` first, which
   rewrites each model class into a `@dataclass` class with the `__init__` that checks its fields, so every later stage sees plain classes. `driver.py` runs the stages below
   and calls the C compiler; `cli.py` is the command line. A stage that every later stage reads
   records the error of an item (a class or signature, a constant, a model) and goes on with the next; at its end `errors.settle(tree)`, or
   `Module.settle` after validation, takes out what failed: a statement, a body or a class member where the signature stands, which
   `cuts.py` replaces by an unknown value, and otherwise the item with the items whose signatures name what it defined, which `items.py`
   finds, so each stage runs once and one run shows the errors of everything that does not depend on a failed part, as rustc keeps
   going past an item with `ty::Error`. A program with a web app is the exception: `libraries/fastapi/` writes the code of many items into
   shared functions, from which one item cannot be taken out, so the driver starts again without the failed items.
2. `driver.py` runs the front end in turn, each stage taking the output of the one before. First `resolve/project.py` reads
   every project file the entry imports (`import pkg.mod`, `import mod as m`, `from pkg.mod import name` and the
   relative forms) where CPython would find it: the entry's folder when it is a script, the folder above its package
   when the entry is a module of one, a package with or without `__init__.py`, each file once, as CPython executes
   imports one statement at a time. It joins the files into one module in that order, before `libraries/fastapi/collect.py` and `libraries/pydantic/rewrite.py`
   read it, so they see the routers, models and dependencies of every file as one program. A definition whose name
   no other file, builtin or import uses keeps its name; a definition whose name is also used gets a name no source
   text uses, and `resolve/project_rename.py` replaces each `mod.name` and imported name with the name of the definition.
   Messages, fixes, the text literals of the generated C, the stub and the names a web route shows are written
   with the names the program has, and each diagnostic carries the file it is in (`Span.file`), which the text and
   JSON output and `--fix` use. An entry that imports no project file skips this stage. `expand/library_definitions.py` then takes
   each import of a library module out of the program and puts in its place the definitions the `definitions.py` of the
   library's folder holds for the names the program uses, with what they call. Each gets a name that starts
   with `_` and the module's name, so an extension module exports none and no name of the program meets it. Their
   positions lie before line one, so `Diagnostics` finds an error inside them, drops its notes and fixes there, and
   reports it at the call that made the copy, naming `chain` where the error text names the internal name. A generic
   definition is compiled only for the types a call passes, as any generic function is. `validate/syntax.py` and `validate/class_shape.py` reject
   top-level statements, classes and signatures outside the subset. `lowering/lower.py` rewrites each
   `key=` of `sorted`, `min`, `max` and `list.sort` into a list comprehension of keys, as rustc_ast_lowering desugars
   `for` before type checking; a key becomes a call, so the rewrite needs no types. `lowering/templates.py` turns each `"...".format(...)` and `"..." % values` with a literal template into
   the f-string it means. `lowering/patterns.py` turns each `match`
   into an `if`/`elif` chain whose tests compare the subject or call `isinstance` and whose captures are assignments, so narrowing, moves
   and borrows of captures need no rule of their own. Last, `lowering/closures.py` lifts each nested `def` and lambda into a
   function of its own whose first parameters are the variables it reads from the functions around it, found by
   Python's own scoping rules, and passes them at each call, as lambda lifting does; any other use of a function's
   name becomes a function value that carries those variables. Before that, `lowering/inherit.py`
   copies each base's fields and methods into its subclass, so every later stage sees classes without bases and
   `self.area()` in an inherited method calls the subclass's `area`, as CPython's lookup does. After it, `lowering/dataclass_init.py` writes the `__init__` of each `@dataclass` that has a keyword-only field,
   a `default_factory` or a `__post_init__`, from its merged fields, so those options need no rule of their own
   below the front end; the factory's expression is the default of its parameter, evaluated at each call. `resolve/resolve.py` then walks each
   function once with a stack of scopes, as rustc_resolve keeps a stack of ribs: each generator of a comprehension,
   each handler's `as` name and each loop whose variable is used only inside it binds its own variable, and it
   replaces each module constant with its value. `resolve/consteval.py`
   evaluates module constants and default values once, at compile time, as CPython does when it loads the module
   or runs the `def`: a division by zero, a result outside 64 bits or a text or tuple of more than 2**20 items is
   a compile error. A module-level assignment that `resolve/consteval.py` cannot fold, such as a list, dict, set, comprehension
   or call, is a module value: `validate/module_values.py` rejects one that CPython would build before a name it reads or calls
   exists, and gathers all of them, in the module's order, into the body of one function, `__module_values__`, that
   `main()` follows, as CPython runs a module before its entry point.
3. `typeck/check.py` runs the checker, whose functions share one state, `FnCtxt` of `typeck/state.py`; it types every expression and records how each one is used: read, inout or owned. A statement that fails is
   recorded and the next one is checked; the variables it would have bound are unknown, and a statement that reads an
   unknown variable is skipped without an error, as rustc treats `ty::Error`. `typeck/collect.py` reads
   class fields and signatures before any body, `typeck/assignments.py` records what each assignment binds, moves or borrows, `typeck/conditions.py` narrows an optional after an `is None` test and a union after an `isinstance` test and `typeck/narrowing.py` ends that where the value may change, `typeck/loops.py`
   types `for` loops, `typeck/generics.py` binds each type variable of a generic function from a call's argument types and
   checks a copy of the function for them, lowered and resolved from the source as it was before lowering, so a
   generic function or method compiles once per set of types as Rust monomorphizes one, and `typeck/instances.py` makes a copy of a generic class the
   same way for each set of type arguments an annotation or a call names, `typeck/function_values.py` gives each lifted function its signature, typing the variables it reads by
   the variables they are and a lambda's parameters by the `Callable[...]` it is passed to, `typeck/operators.py`, `typeck/callee.py` and `typeck/methods.py` type operators, calls and the methods of builtin types, `typeck/statements.py` types statements, `typeck/stores.py` records in `Program.once` the objects and keys that an augmented assignment written as `x = x + v` names twice, so the MIR works each out once, `typeck/patterns.py` checks each `match`'s patterns against its subject and finds a value no case covers or a case that can never run, `typeck/displays.py` types list, set, dict
   and tuple displays and comprehensions, `middle/conversions.py` lists each builtin
   conversion with its types and its C, and `middle/format_spec.py` parses f-string format specs. The result is the typed program in `middle/program.py`, over the type model and
   exception hierarchy in `middle/exceptions.py`; `syntax/` holds the helpers over the syntax tree every stage reads. Rejections are
   `CompileError`s from `diagnostics/errors.py`, each diagnostic named by a code from `diagnostics/codes.py`.
4. `mir/build.py` lowers each function to MIR (`mir/body.py`): basic blocks of places, operands, explicit borrows and drops,
   in the shape of Rust's MIR. `mir/build_state.py` holds the blocks, locals and temporaries of the body, and every other `mir/build_*.py`
   is functions over that state, one per kind of statement (`stmt_If`) and expression (`into_BinOp`), which `mir/build.py` lists in two tables. An `int`
   operation that can fail is preceded by an `assert` that its divisor is not zero, its shift count is not negative
   and its result fits in 64 bits, as rustc's MIR asserts before an overflowing operation, so the operation itself
   is plain C arithmetic. A subscript turns a negative index into a position once, and after lowering a pass puts an
   `assert` that the position is below the list's length right before every statement that reaches into a list, as
   rustc's MIR checks bounds next to the access; nothing runs between the check and the access, so a list that
   changed length in between cannot be read out of bounds. A loop's own element access and a dict lookup's slot are
   in range by construction and carry no check, as Rust's slice iterators carry none.
   `mir/copies.py` turns a move of a `str`, or of a tuple or optional of scalars and strings, into a copy where the
   moved place is borrowed, a field or an element, or is used again later by a liveness analysis; a move the borrow
   checker accepts stays a move, so no program that compiled before gains a copy.
   `mir/borrowck.py` runs dataflow analyses over it (`mir/moves.py` and `mir/reaching_loans.py`, solved by
   `mir/dataflow.py`) on every function and on every generic one as it is written, whose bodies the driver then leaves out,
   and rejects use after a move, changes through a
   read-only borrow, aliasing inout arguments and changes to a list during a loop over it. `mir/ranges.py` then deletes
   each `assert` it proves: a forward dataflow over the `int` locals keeps differences `x - y <= c` between locals, the
   `len` of a list and zero, learns them from each comparison a `switchInt` branches on, from an earlier `assert` that
   passed and from `len`, forgets those about a local when it is assigned and those about a list's `len` when the
   list, or a reference that reaches it, is assigned, moved, borrowed mutably or passed on, and at every `await` and
   `yield`, and widens them at loop headers, so a counted loop reads `xs[i]` and steps its counter without a check, as
   LLVM's range analysis removes the checks rustc emits. A list that is a module value is never assumed unchanged,
   because any call may change it. `mir/drops.py` then keeps,
   removes or opens each drop by what is initialized there, and guards a drop with a flag where a value is moved on
   one path only, as rustc's drop elaboration does. Every call and `assert` has an unwind edge to a cleanup block
   that drops every owned local and ends in `resume`, as rustc's MIR does; dataflow treats a call's result as
   assigned only on its return edge, and the emitted C checks a raised flag after each call. `mir/drops.py` points each
   unwind edge into a drop tree instead: a chain of one drop per local initialized at that edge, ordered by when each
   local first holds a value, so edges that leave the same locals initialized share their chain, as rustc's
   `DropTree` shares unwind paths and no drop on an unwind path needs a flag that only joining paths would add.
   Inside `try`, the unwind edges land in that `try`'s own block instead, which drops the temporaries made inside
   it and runs one catch per handler: a catch tests the raised class against every class the handler covers,
   takes the exception into the handler's local and clears the raised flag, or keeps unwinding to the next handler
   and then outward, as CPython's handler tests `CHECK_EXC_MATCH` and ends in `RERAISE`.
   A generator's body is MIR like any other, with a `yield` terminator that moves its value out and, like a call,
   has an unwind edge. A call of a generator gives an iterator that keeps every loan its arguments hold, and a
   reference to the iterator keeps them too, as `impl Iterator + 'a` carries the lifetimes of its arguments in Rust,
   so the caller cannot change what a live iterator reads. A function value is an aggregate of the variables its
   function reads and keeps their loans in the same way, so the call it is lent to cannot change them through
   another argument.
5. `codegen/emit_program.py` writes C from MIR: a label per basic block, by-pointer borrows, and a drop at each point where an
   owner lets go; the locals of `__module_values__` become `static` variables that it fills before `main()` and drops
   after it, while every other function borrows them, and a change in one that does not name the value in `global` is a
   `readonly-global` error; `codegen/intrinsics.py` gives the C of each builtin operation it calls. `codegen/generators.py` turns each
   generator into a struct of its locals and a function that jumps to the `yield` it stopped at, as rustc's coroutine
   transform does; closing it jumps to that `yield`'s unwind edge with `GeneratorExit` raised, which only
   an `except BaseException` or `except GeneratorExit` catches, so the drop tree drops what is initialized there, as CPython's `gen_close` does.
   `codegen/coroutines.py` does the same for each `async def`, with an `Await` terminator in place of `yield`: it polls the
   future in a local of the frame and, if that is pending, stores the state and returns false; when it is
   done, its result is moved out, and a failure unwinds through the terminator's unwind edge as a call's does. A
   frame moves only while its state is 0, when `create_task` copies it into the heap handle that `aio/loop.h` runs, or
   a recursive call boxes it; after its first poll nothing holds it by value, because the checker lets a coroutine
   be only the operand of `await` or an argument of `create_task`, `gather` or `wait_for`, never a variable, a field
   or a result. The borrows a frame holds are loans of the future's local, so a list it reads cannot change until
   the `await` ends, and a task takes only owned or copied parameters, so no two tasks reach one value.
   `runtime/aio/coroutines.h` holds the handle that owns a task and its frame, and the futures of `sleep`, a task and
   `gather` over `aio/loop.h`. `codegen/callables.py` writes
   each function value as a struct that starts with the call and holds the variables its function reads, passed as
   a pointer to that first member, as Rust passes `&dyn Fn`. `codegen/structs.py` writes a struct per class, tuple, optional, union, dict and set type, and `codegen/classes.py`, `codegen/lists.py`, `codegen/tuples.py`,
   `codegen/optionals.py` and `codegen/unions.py` the functions of each type they are named after,
   `codegen/dicts.py` writes each dict type's entries in insertion order with an open-addressing index over them; a
   deleted key leaves a marked hole in the entries and a deleted slot in the index, and the entries are compacted
   when holes outnumber keys or the index grows, as CPython's `dictobject.c` leaves `DKIX_DUMMY`, so `pop` takes
   constant time,
   `codegen/sets.py` writes each set type's table as CPython's `setobject.c` lays it out: the same int hash, linear probes
   of ten slots, perturbed jumps, deleted slots reused, and growth at three fifths full, so a set of ints prints in
   CPython's order, and `codegen/unicode.py` writes the Unicode tables read from the running CPython. `codegen/headers.py` lists
   the hand-written C of the `runtime/` folder in the order it is emitted, one header per concern as CPython
   keeps one file per object type: output and panics, exceptions, the heap (`core/heap.h`: values of up to 1024 bytes come from pages of one size, as in mimalloc), memory, `str`, hashing, indexing, `str`
   methods, arithmetic, builtins, substring search, float formatting, `bytes` and files, then `core/extension_errors.h`, `core/python_walk.h` (the one loop over the items of a Python list or dict, which holds each item and raises when the size changes), `core/python_sets.h` (the one place that knows the table of a CPython set, with the path through the public calls for a CPython whose table it does not know), `core/python_arguments.h` (the arguments of a call bound to their parameters and read as typethon values) and `core/extension.h` for extension modules
   and `objects/unicode.h` for the Unicode tables. `aio/tasks.h`, `aio/pool.h` and `aio/loop.h`, the single-threaded event loop, and
   `aio/coroutines.h`, the coroutines that run on it, are emitted only for a program with an `async def`: tasks, a first-in first-out ready queue, timers in a binary heap, `kqueue` or `epoll`
   readiness, SIGINT and SIGTERM through a self-pipe and a small pool of threads that look up host names, each on a copy that the job owns, so a task that is cancelled leaves its lookup behind, as asyncio's
   `_run_once` orders them. In an extension module the loop belongs to the thread that called `asyncio.run`: its state is thread-local, it lets the
   GIL go while it waits, takes no signal of its own but asks Python after each wait, and marks itself as asyncio's running loop. That half of the loop is `aio/own_loop.h`. A module whose `async def` Python may await, or that awaits an object of a package, has `aio/hosted.h` in its place: the event loop that Python runs wakes the module's tasks, for a timer, a ready socket or a result, and `aio/awaited.h` awaits a Python object from the module's frame. `aio/streams.h`, `aio/listen.h`, `aio/signals.h` and `aio/children.h` follow only where the generated C calls them. `objects/list.h`, `objects/set.h` and `objects/sort.h` hold the per-type list, set and sorting functions as C
   templates, as Cython keeps its utility code in `Cython/Utility/`: each `//// name` section is filled in for one
   element type, so the C reads as C and only the parts that differ by type stay in Python.
   `core/core.h` turns off gcc's `-fipa-bit-cp`, because gcc 15 computes a wrong value with it: a function called with
   `max(n, 0)`, once for `n = 3` and once for `n = 0`, receives 0 both times.
6. `codegen/extension.py` turns the same C into an extension module for `build --module`, as mypyc and PyO3 do: one
   wrapper per top-level function and method binds positional and keyword arguments with CPython's messages, copies
   or lends each argument into a typethon value and the result back into a Python object, each class becomes a type
   whose objects hold its value and whose slots call its special methods, and `core/extension.h` holds those conversions, with those of exceptions in `core/extension_errors.h`. `print` inside the module calls
   `sys.stdout.write` for each argument, separator and end as CPython's `print` does, at the `print`, so its output
   keeps its order with the caller's. A write that raises stops the call there with that exception; `except` inside
   the module does not catch it, as the module knows only the exceptions it names. A callable of Python is a
   function value whose call goes through `tt_py_called`. The exception it raises becomes the raised exception of the
   runtime under the class nearest to its own that typethon knows, with the Python object kept beside it, so an
   `except` of the module may catch it, each frame drops what it owns, and the caller gets the same object with its
   traceback; one that is no `Exception`, such as `KeyboardInterrupt`, passes through every `except`. The module holds the GIL, as it
   does not declare free-threading support, except where the C may wait for the system: `core/waiting.h` has `TT_WAITED(call)`, which
   puts the state of the running call aside (the raised and the handled exceptions, the captured text, how JSON is written), lets
   the GIL go for that one call of the system and takes the state back, as CPython's `Py_BEGIN_ALLOW_THREADS` does. The same state is
   put aside before any Python code runs, so a call made from `sys.stdout.write` or from another thread never sees another call's
   panic. A table of marks says which thread holds which object or module value and which one waits, so a call that finds one taken
   waits where the holder comes back and raises where it may not.
7. `codegen/stub.py` writes `NAME.pyi` next to the module, as mypy's `stubgen` does: each public function and class with
   the types Python passes, without `inout` and `own`, so a type checker such as mypy, pyright or ty checks the caller.
8. A module with a FastAPI `app` becomes a server. `libraries/fastapi/collect.py` takes the app, its routers and decorators out of the module,
   and the other stages of `libraries/fastapi/` write ordinary typethon functions in their place before the module is validated: one
   per route, a copy of its handler, and the classes of `libraries/fastapi/prelude.py`. So the checker, the borrow checker and the drops
   treat a handler as any other `async def`. `libraries/fastapi/answers.py` gives each `$native_web_...` call its C, `runtime/server/web.h` holds the state of
   one request and `runtime/server/form.h` reads forms, and `server/http.h` runs each request's coroutine inside its connection's task. The answer of a route with background tasks, or with a dependency that ends after it, is sent before those run, and an exception they raise reaches the `Exception` handler of the app, whose response is dropped, as does one of a mounted app, which has answered 500 itself. When the coroutine then waits, the socket moves to a new connection, so the client's next request does not wait for it. A `return StreamingResponse(...)` in a route function is not collected: `libraries/fastapi/stream.py` writes it into the handler as `await` of the head, of each chunk and of the end, so the connection sends each chunk as the generator makes it, and `server/stream.h` reads the socket meanwhile, so a client that leaves cancels the coroutine at its next `await` as Starlette's task group does. A route that yields is written the same way by `libraries/fastapi/generators.py`; for server-sent events `server/stream.h` also sends the keep-alive comment `: ping` after `ping_every` without a chunk, a timer on the connection's task that `runtime/server/sse.h` arms. A `StreamingResponse` anywhere else, or in a program with middleware, is still collected before it is sent.
9. `backend.py` is a PEP 517 build backend, as maturin is for PyO3: it compiles the files `[tool.typethon] modules`
   lists and packs them with the rest of their package into a wheel, or the sources into an sdist. `importer.py` builds the same
   files when Python imports them.
