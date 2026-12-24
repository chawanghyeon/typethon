# Architecture

## Stages

`src/typethon/` holds one package per stage, as rustc keeps one crate per stage in `compiler/`, and a package imports only
the packages below it in this order:

| package | what it does | modeled on |
|---|---|---|
| `backend.py`, `importer.py`, `cli.py`, `serve.py`, `driver.py`, `items.py`, `cuts.py`, `manifest.py` | entry points and the driver that runs the stages | `rustc_driver`, `rustc_interface` |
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
| `cli.py` | command line | |
| `driver.py` | runs the stages, and the stages each library declares at the phase each names, once for a program, with one `Diagnostics` that collects each stage's errors and from which a stage takes the items that are left; only a program with a web app, whose routes, dependencies and state are written together into shared functions, starts again without the items that failed, and so does one where a stage raised instead of recording; calls the C compiler `CC` names with the link flags of the `CProgram` | `rustc_interface`, `rustc_errors::DiagCtxt`, setuptools |
| `cuts.py` | what is left of an item after an error inside it: a statement that failed, or that reads a name that was lost, binds its names to an unknown value, which the checker skips without an error; a function body or a class member that a stage gave up in the middle of is taken out, while its signature, the rest of the class and the callers stay | `rustc_errors` poisoned types (`ty::Error`), `rustc_ast` `ExprKind::Err` |
| `items.py` | the `Keeper` of `Diagnostics`: which top-level item each error belongs to, whether the item is lost or only a part of it that `cuts.py` takes out, which items need the names a lost item defined in their signature, and which statements of a tree are left without them, so `errors.settle(tree)` at the end of a stage takes them out there and the stages after it go on with the rest; an error inside an item already taken out is not reported | `rustc_errors` poisoned types (`ty::Error`), `rustc_resolve` error recovery |
| `importer.py` | the import hook: `install()` puts a finder first on `sys.meta_path`, whose loader builds a listed module, after the import system has let go of its global lock, into `~/.cache/typethon/modules`, in a folder named by its build key, and loads the extension from there | pyximport, `maturin_import_hook` |
| `manifest.py` | the modules `[tool.typethon] modules` of a `pyproject.toml` lists, read by `backend.py` and `importer.py`; the project files each is built from; and the build key, a hash of those files, the compiler's source, the interpreter and the C compiler. It imports no compiler stage, so an import that builds nothing stays quick | `setuptools_rust`, ccache |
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
| `WRITTEN` | the files are joined | tests taken out of a served program, `from pydantic import X as Y` read as `X` |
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
`string`, `statistics`, `textwrap`, `shutil`, `calendar`, `fnmatch`, `glob`, `getpass`, `platform`, `zlib`, `stat` and `shlex`
need no more than that file, so their records stand in `libraries/registry.py`; the folders of the others are below.

| module | stage | modeled on |
|---|---|---|
| `libraries/registry.py` | the table of the libraries, with the record of each that is only its definitions | CPython `Modules/config.c.in` |
| `libraries/entries.py` | a table of module functions as data: the arguments, result, C and headers of each, and the one check and the one emitter that read such a table | CPython Argument Clinic |

### `libraries/ast/`

`ast.literal_eval`; its reader is typethon source in `libraries/ast/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/ast/library.py` | `ast.literal_eval(text)` as `json.loads` of the JSON text its definitions make of a Python literal, and `SyntaxError` as an exception of the program | CPython `Lib/ast.py` `literal_eval` |

After the `libraries/uuid/` section:

### `libraries/asyncio/`

The locks, queues, streams, processes and shared objects of `asyncio`.

| module | stage | modeled on |
|---|---|---|
| `libraries/asyncio/library.py` | what `asyncio` gives the compiler: its calls, the headers of the loop they need (`aio/sync.h`, `aio/streams.h`, `aio/listen.h`, `aio/signals.h` and `aio/children.h`), the classes that are handles, `asyncio.Task[T]` and `asyncio.run` | |
| `libraries/asyncio/calls.py` | `asyncio.sleep`, `create_task`, `gather` and `wait_for`: the arguments each takes and the future or task it gives, and the names of `asyncio` refused with what to write | `rustc_hir_typeck::callee` |
| `libraries/asyncio/queue.py` | `sync_push` and `sync_pop`: their types, and the C of one pair for each item type of a queue: move the item into the block's ring buffer, with the drop of its type for the items left at the end, and out again | |
| `libraries/asyncio/sync.py` | `asyncio.Lock`, `Event`, `Condition`, `Semaphore`, `BoundedSemaphore`, `Queue`, `QueueFull`, `QueueEmpty` and `timeout` before the web stages: each name written as the class of the prelude it stands for, with the forms of `stream_forms.py` and `loop_forms.py`, `asyncio.timeout(s)` as `AsyncioTimeout(float(s))`, `gather(*[f(x) for x in xs])` as a `gather` of `create_task(f(x))` in a list, and the classes the program names put after the imports; `BuiltinErrors` reads `asyncio.CancelledError` and `asyncio.TimeoutError` as the builtin names | CPython `Lib/asyncio/locks.py`, `queues.py`, `timeouts.py` |
| `libraries/asyncio/prelude.py` | the classes that port `locks.py`, `queues.py` and `timeouts.py` line by line over a few native calls on one shared block, `runtime/aio/sync.h`: its waiter list, its two counters and the items of a queue; a waiter is a future of the loop that a wake-up, a cancel or the end of the wait marks | CPython `Lib/asyncio/locks.py`, `queues.py`, `timeouts.py` |
| `libraries/asyncio/stream_forms.py` | `asyncio.open_connection`, `asyncio.start_server`, `get_extra_info` and a `StreamReader` that `connect_read_pipe` fills from standard input, part of the rewrite of `libraries/asyncio/sync.py`: a `start_server` call becomes a nested coroutine that listens and one that accepts, which starts the handler as a task for each connection, and `async with await asyncio.start_server(...) as s` an assignment and an `async with s` | CPython `Lib/asyncio/streams.py` |
| `libraries/asyncio/loop_forms.py` | `asyncio.get_running_loop`, `loop.add_signal_handler`, whose function and arguments become one function value of the signal, `loop.create_task` as `asyncio.create_task`, and `create_subprocess_exec`, `create_subprocess_shell` and the names of `asyncio.subprocess` | CPython `Lib/asyncio/unix_events.py`, `subprocess.py` |
| `libraries/asyncio/stream_prelude.py` | `StreamReader`, `StreamWriter`, `Server` and their exceptions, written in typethon over the native calls of `runtime/aio/streams.h` (one connection or pipe: its buffers, limits and close) and `runtime/aio/listen.h` (the listening sockets and the connections not yet taken) | CPython `Lib/asyncio/streams.py`, `selector_events.py`, `base_events.py` `Server` |
| `libraries/asyncio/process_prelude.py` | the event loop object with its signal handlers, over `runtime/aio/signals.h`, and `Process`, over `runtime/aio/children.h`, which starts a child with `system/process.h`, reaps it on SIGCHLD and kills it when the loop closes | CPython `Lib/asyncio/unix_events.py`, `base_subprocess.py`, `subprocess.py` |

### `libraries/atexit/`

`atexit`.

| module | stage | modeled on |
|---|---|---|
| `libraries/atexit/library.py` | the stage, and the function that `main` of the C runs last (`runs_last`) | CPython `Modules/atexitmodule.c` |
| `libraries/atexit/forms.py` | before the library is added: each `atexit.register(f, a, k=b)` and `@atexit.register` as a function value that calls `f` with the arguments worked out there, and its name for `atexit.unregister`; both refused in an extension module and in a served app | CPython `Modules/atexitmodule.c` |

### `libraries/binascii/`

`binascii`; its functions are typethon source in `libraries/binascii/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/binascii/library.py` | what `binascii` gives the compiler: how the running CPython's `a2b_base64` treats padding after a complete group, and whether it reads on after the first padded group, both found by calling it | CPython `Modules/binascii.c` |

### `libraries/bisect/`

`bisect`.

| module | stage | modeled on |
|---|---|---|
| `libraries/bisect/library.py` | what `bisect` gives the compiler: the definition a search with `key=` calls |  |

### `libraries/codecs/`

`codecs`; its classes are typethon source in `libraries/codecs/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/codecs/library.py` | what `codecs` gives the compiler: the byte order of its marks, the names that work only as a call, and the stage that reads `from codecs import open` as `codecs.open`, so it is not taken for the builtin | CPython `Lib/codecs.py` |
| `libraries/codecs/forms.py` | `codecs.encode` and `codecs.decode` as the methods of `str` and `bytes`, `codecs.lookup` with a table of every alias and codec name of the running CPython, `codecs.getincrementaldecoder("utf-8")` as the class that decodes in pieces, and `codecs.open` as an object over the file opened in binary | CPython `Lib/codecs.py`, `Lib/encodings/__init__.py` |

### `libraries/collections/`

`collections`.

| module | stage | modeled on |
|---|---|---|
| `libraries/collections/library.py` | what `collections` gives the compiler: the definition a `deque`, `OrderedDict`, `Counter` or `ChainMap` made from items calls, the field that holds the items of each class, and `namedtuple` refused with the `NamedTuple` class to write | CPython `Lib/collections/__init__.py` |
| `libraries/collections/forms.py` | the arguments of `Counter` and `ChainMap` as one list or dict, and the factory of each `defaultdict(...)`: a builtin or library class, a class, a function or a lambda of the module, found before the rewrite so an annotation `defaultdict[K, V]` picks the factory whose value type it names, with a lambda's type read from its literal, class call or nested `defaultdict`, and the value type's free parts bound by matching | Python `defaultdict`, rustc's trait selection by type |
| `libraries/collections/factories.py` | `defaultdict` as a copy of one template class for each kind of value, with the default written in place of `made()` | C++ class templates |

### `libraries/configparser/`

`configparser`.

| module | stage | modeled on |
|---|---|---|
| `libraries/configparser/library.py` | `interpolation=None` of a parser as `expands=False`, and `cfg.write(f)` of a variable that holds a parser as `f.write(cfg.format_ini())` | CPython `Lib/configparser.py` |

### `libraries/contextlib/`

`contextlib`.

| module | stage | modeled on |
|---|---|---|
| `libraries/contextlib/library.py` | the stage that rewrites the forms of `contextlib` | |
| `libraries/contextlib/forms.py` | before everything else: `with contextlib.suppress(...)`, `nullcontext`, `closing` and `redirect_stdout` into the `try` each means | CPython `Lib/contextlib.py`, `rustc_ast_lowering` |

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
| `libraries/dataclasses/library.py` | the hidden calls of `replace`, `astuple`, `fields`, `is_dataclass` and `asdict`: `replace` as the constructor call with the old field read for each field not given, the others as calls of the functions `libraries/dataclasses/functions.py` wrote, and the check that the fields `asdict` writes are ones CPython's `asdict` and the JSON writer agree on | CPython `Lib/dataclasses.py` |
| `libraries/dataclasses/functions.py` | `replace`, `astuple`, `fields` and `is_dataclass` of `dataclasses`: each call becomes a hidden call the checker resolves by the class of its argument, with the functions `C__astuple` and `C__fields` written for each dataclass | CPython `Lib/dataclasses.py` |
| `libraries/dataclasses/asdict.py` | `asdict(obj)` as the `JsonValue` that `pydantic_dumps` writes | CPython `Lib/dataclasses.py` `asdict` |

### `libraries/csv/`

`csv`; its functions are typethon source in `libraries/csv/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/csv/library.py` | the definitions of `csv` and the stage that rewrites its readers and writers | |
| `libraries/csv/forms.py` | before everything else: a `csv` reader over a file into a reader over `f.readlines()`, a `csv` writer and its `writerow`, `writerows` and `writeheader` into `f.write(...)` of the formatted text | `rustc_ast_lowering` |

### `libraries/datetime/`

`datetime` and `zoneinfo`.

| module | stage | modeled on |
|---|---|---|
| `libraries/datetime/library.py` | what `datetime` and `zoneinfo` give the compiler: the names `from datetime import` and `from zoneinfo import` give, the classes with their constructors and methods, and the C headers in the order the output needs them: `runtime/time/zoneinfo.h` (the TZif reader, its cache and lookups, with the POSIX footer), `time/datetime.h` and `time/datetime_text.h` | CPython `Lib/datetime.py`, `Lib/zoneinfo/_zoneinfo.py` |
| `libraries/datetime/names.py` | `datetime.date` of the module read as one name, and `UTC` and the constants of the classes, as `date.min`, written as calls; the error for a program that imports both the module and the class `datetime` | `rustc_resolve` |
| `libraries/datetime/calls.py` | the check of a constructor, class method or method against its signature: the defaults, a zone argument written as its kind and its number, and the directives of a format written out | `rustc_hir_typeck::callee` |
| `libraries/datetime/emit.py` | the C of the reads that may give `None`: `tzinfo`, `utcoffset`, `dst` and `tzname` | CPython `Modules/_datetimemodule.c` |
| `libraries/datetime/table.py` | the parameters and the result of each constructor, class method and method, and the ones refused with a reason | CPython `Lib/datetime.py` |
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

After the `libraries/pathlib/` section:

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
| `libraries/filesystem/library.py` | the `$native_fs_...` calls: their types, the `tt_fs_` C each becomes and the headers it needs, `system/fs.h`, `system/process.h` and `system/gzip.h`, which links `-lz`, beside `system/system.h`, which the tables of `libraries/entries.py` call | CPython `Modules/posixmodule.c`, `Modules/_posixsubprocess.c`, `Modules/zlibmodule.c` |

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
| `libraries/fastapi/main.py` | the table of routes, pages and mounts, one per mounted app, the job that runs one request as a coroutine, and `main` | uvicorn `Server`, starlette `routing.py` |
| `libraries/fastapi/dataclasses.py` | before `expand_decorators`, in a program with a `FastAPI` app: the standard-library `@dataclass` classes that a route function, a `Depends` function or a `response_model` reaches, through field annotations and bases, read as `pydantic.dataclasses.dataclass` classes by `pydantic_imports.as_model`, and the `BaseModel` and `Field` imports they need; options a model cannot take are rejected | FastAPI `_compat`, pydantic `dataclasses.py` |
| `libraries/fastapi/collect.py` | a program with `app = FastAPI(...)`: collects the apps (the served one and those it mounts, as a tree of `web_model.WebApp`s with their `Mount`s), their routers, `include_router` calls, route decorators and exception handlers into a `web_model.WebApp` each, one `RouteSpec` per route with its prefixes, tags, dependencies and responses merged as FastAPI merges them, and removes them from the module | FastAPI `routing.py` |
| `libraries/fastapi/frontend.py` | `app.frontend(...)` and `router.frontend(...)`: two low-priority routes per frontend (the path and what is under it) that call the prelude's `ttw__frontend_response`, a `check_dir` check at start, and the specificity that orders them after every other route | FastAPI `routing.py` `_FrontendRouteGroup` |
| `libraries/fastapi/ids.py` | a `generate_unique_id_function` evaluated at compile time for each route | FastAPI `generate_unique_id` |
| `libraries/fastapi/json.py` | `response_class=UJSONResponse`, `ORJSONResponse` and a class of the program whose `render` returns `orjson.dumps(content, option=...)`: the style of JSON that route writes (escaped `/`, orjson floats, indent, sorted keys, newline) as the `tt_json_style` bits `runtime/json/json.h` and `server/web.h` read, the removal of an `import orjson` nothing else uses, and the refusal at build time of an answer type whose floats or keys typethon cannot write as the package does | FastAPI `responses.py`, ujson, orjson |
| `libraries/fastapi/mounts.py` | `app.mount` and `StaticFiles`: which app serves, which it mounts and at which path, and the route a served folder is, mixed into the scanner of `libraries/fastapi/collect.py` | starlette `routing.py` `Mount` |
| `libraries/fastapi/rewrite.py` | the names of `fastapi` and `starlette` in the rest of the module: `Request` and the response classes become `WebRequest` and `WebResponse`, `status.HTTP_...` the number, a `JSONResponse(...)` call its intrinsic, `x: T = await request.json()` a read of `T`, and a route's parameters lose their `Annotated` markers and `Depends(...)` defaults | |
| `libraries/fastapi/docs.py` | a call of `get_swagger_ui_html`, `get_redoc_html` or `get_swagger_ui_oauth2_redirect_html` with arguments known at compile time (literals, constants, `app.title`, `app.openapi_url` and the other options of `FastAPI(...)`): the page worked out by `libraries/fastapi/openapi/pages.py`, answered as `HTMLResponse` | FastAPI `openapi/docs.py` |
| `libraries/fastapi/options.py` | `swagger_ui_parameters`, `swagger_ui_init_oauth`, `swagger_ui_oauth2_redirect_url` and `separate_input_output_schemas` of `FastAPI(...)` read into the `WebApp`, the slot each text and url worked out when the server starts has in the documents and page paths, `max_body_size` and `form_limits` read into the settings of an app, router or route, the options `telemetry` and `route_class` refused with their reason, and `response_class=FileResponse` written as a route that returns `FileResponse(path)` | FastAPI `applications.py` |
| `libraries/fastapi/routes.py` | the routers of a program while `libraries/fastapi/collect.py` reads it: the settings each merges into its routes and the routes that wait to be made, and which parameters a websocket route may have | FastAPI `routing.py` |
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
| `libraries/fastapi/prelude.py` | `Request`, `Response`, `HTTPException`, `UploadFile` and the rest, written in typethon | Starlette `requests.py`, `responses.py` |
| `libraries/fastapi/session.py` | the `WebSession` class that `request.session` is, the signing and reading of its cookie as itsdangerous's `TimestampSigner` does it, written as typethon source over the natives of `crypto/digest.h`, and the layer of `SessionMiddleware` that reads the cookie before the request and sets or clears it after | starlette `middleware/sessions.py`, itsdangerous `signer.py` |
| `libraries/fastapi/socket_prelude.py` | `WebSocket` and its methods, written in typethon over the frames `server/http.h` reads and sends | Starlette `websockets.py` |
| `libraries/fastapi/stream.py` | a `return StreamingResponse(X, ...)` in a route function, which `libraries/fastapi/rewrite.py` first writes as the chunks of `X` joined, written in the handler copy as the head sent, then each chunk of `X` sent as it is made, then the end, inside the route's own frame (as `try` or `with` around the `return` is left first, by a `while True` around the function), and which of the calls `X` makes are async generators | Starlette `StreamingResponse.stream_response` |
| `libraries/fastapi/tasks.py` | each function a program passes to `BackgroundTasks.add_task` as a class of its arguments and a branch of the coroutine that runs them | Starlette `BackgroundTasks` |
| `libraries/fastapi/names.py` | the names the web stages write into the program: the `$web_...` intrinsics and what each takes and gives, the classes `Request` and `Response` stand for, and their declarations | |
| `libraries/fastapi/params.py` | the kind of each route parameter, as FastAPI's `analyze_param` decides it, its constraints, aliases and dependencies, and the types of annotations | FastAPI `dependencies/utils.py` |
| `libraries/fastapi/testclient.py` | before everything else in a served program: functions that use `TestClient`, `pytest` or `httpx.ASGITransport` and that nothing calls, `client = TestClient(app)`, and the imports only they used, taken out | |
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
| `libraries/pydantic/url_prelude.py` | before `collect_web`: each name of pydantic's URL types (`HttpUrl`, `AnyUrl`, `PostgresDsn`, `RedisDsn` and the rest) a program imports into a class of its own that holds the normalized text and reads its parts, and each `Annotated[AnyUrl, UrlConstraints(...)]` into a class named for its constraints | pydantic `networks.py` |
| `libraries/pydantic/rewrite.py` | before `validate/syntax.py`: each `class M(BaseModel)` into a `@dataclass` class, each call of a model with its defaults filled in, and the `pydantic` imports removed | pydantic `_model_construction`, `rustc_ast_lowering` |
| `libraries/pydantic/support.py` | the source a program with a model gets beside its classes: `ValidationError`, `SecretStr`, the helpers of the checks and the imports they need, and the removal of an `Annotated` nothing uses any more | pydantic-core `ValidationError` |
| `libraries/pydantic/aliases.py` | `NAME = Annotated[T, AfterValidator(f), ...]` at module level, taken out of the module and written into each model field whose whole annotation is `NAME`, and refused where `NAME` is used anywhere else | pydantic `Annotated` type aliases |
| `libraries/pydantic/annotated.py` | `AfterValidator`, `BeforeValidator` and `PlainSerializer` in the `Annotated[...]` of a model field, each written as the method a `@field_validator` or `@field_serializer` would be, calling the function, lambda or `str` method it names, and the `str_to_lower`, `str_to_upper`, `str_min_length` and `str_max_length` of `model_config` as the checks of each `str` field | pydantic `functional_validators.py`, `functional_serializers.py` |
| `libraries/pydantic/calls.py` | `Model.model_construct(...)` as a call that skips the checks, `Model.model_json_schema(...)` as a marked text, and `Model.model_fields` where only its keys are read | pydantic `BaseModel` |
| `libraries/pydantic/classes.py` | a model field that names a plain class of the program, refused unless the model sets `arbitrary_types_allowed`, and an annotation that reads the default of a field with the name of its type, refused | pydantic `GenerateSchema` for an arbitrary type |
| `libraries/pydantic/computed.py` | the options of `@computed_field(alias=, repr=, return_type=, title=, description=)`, and the docstring that is its description | pydantic `ComputedFieldInfo` |
| `libraries/pydantic/generics.py` | a generic model's type variables, the fields a child of `Page[int]` or `Page[T]` takes with the type argument in place of the variable, and `TypeVar(bound=BaseModel)` read as a plain type variable | pydantic `_generics.py` |
| `libraries/pydantic/info.py` | the `info: ValidationInfo` parameter of a `@field_validator`: `info.data["x"]`, `info.data.get("x")` and `"x" in info.data` as reads of the field `x` declared before the checked one, `info.field_name` as the checked field's name, and `info.context` as `None`, so the validator becomes a method of the model | pydantic `ValidationInfo` |
| `libraries/pydantic/specs.py` | the `include=` and `exclude=` literals of `model_dump` and `model_dump_json` read into a `DumpSpec` and replaced by its number | pydantic-core `filter.rs` |
| `libraries/pydantic/type_adapters.py` | `NAME = TypeAdapter(T)` at module level and each call of its `validate_json`, `validate_python`, `dump_json` and `dump_python` into a function of its own over `pydantic_loads` and `pydantic_dumps`, which take the title of an error from the type | pydantic `TypeAdapter` |
| `libraries/pydantic/source.py` | the checking `__init__` of a model, its validators, `model_copy` and JSON methods, written as source text and parsed, and the helpers that print `ValidationError` as pydantic does | pydantic-core `ValidationError` |
| `libraries/pydantic/raw.py` | `before` validators that take `Any`: the argument of a typed call as its JSON value or the error that writes one, `$native_model_read`, which reads what the validators return as the type of the field and notes each error, the methods that give a `before` `model_validator` its data, and the refusals of the forms that hold no JSON value | pydantic-core `validators/function.rs` |
| `libraries/pydantic/details.py` | in a program that reads `errors()`, `error_count()`, `json()` or `title` of a caught `ValidationError`: the class that holds them, and the calls that record each failed check as JSON beside its line of text, over `runtime/json/details.h` | pydantic-core `ValidationError.errors` |
| `libraries/pydantic/extra.py` | `extra="allow"`: the hidden field `model_extra` of a model, `__pydantic_extra__` read as it, and the keywords of a call that name no field gathered into it | pydantic `BaseModel.__pydantic_extra__` |
| `libraries/pydantic/fields.py` | what `Field(...)`, `Annotated[...]` and `model_config` say about a model, read once into plain data, and `ModelKind`, a base class for models that another library adds | pydantic `FieldInfo`, `ConfigDict` |
| `libraries/pydantic/types.py` | `PositiveInt`, `NonNegativeInt` and the other limit aliases, `conint`, `confloat`, `constr`, `conlist` and `conset` read as the plain type and the `Field(...)` limits they stand for, on a model field and on a route parameter, and the same names as the plain type everywhere else | pydantic `types.py`, `annotated_types` |
| `libraries/pydantic/json_schema.py` | the JSON Schema of each type, field and model, in validation and serialization mode, with the `$ref` names, the `-Input`/`-Output` split of a model whose two schemas differ and the order of keys pydantic gives | pydantic `json_schema.py` |
| `libraries/pydantic/library.py` | what pydantic gives the compiler: its stages, what follows type checking, the tables the C of a model needs, and `tt_model_matches`, the check of a field's `pattern` by the same `tt_regex_search` the JSON reader calls, for a program that builds such a model | pydantic-core `validators/` |
| `libraries/pydantic/crossing.py` | how the models of a program cross JSON: the forms of `EmailStr`, `NameEmail`, `SecretStr` and the URL types, and the tables they and `include=` need | pydantic-core `validators/` |
| `libraries/pydantic/dump_specs.py` | the C tables of each `DumpSpec` and the functions that pick the entry a field's name leads to while a model is written | pydantic-core `filter.rs` |
| `libraries/pydantic/email_tables.py` | the tables `text/email.h` reads, the character classes and lower-case pairs of the running CPython, placed before `text/email.h` where a program needs it | `email-validator` `syntax.py`, `validate_email.py` |
| `libraries/pydantic/url_types.py` | the constraints of each URL type (schemes, length, default host, port and path, whether it takes several hosts) and the names of the classes that stand for them, read by the JSON stage, the OpenAPI schema and the parameter kinds | pydantic `UrlConstraints` |

### `libraries/pydantic_settings/`

`pydantic_settings`.

| module | stage | modeled on |
|---|---|---|
| `libraries/pydantic_settings/library.py` | `BaseSettings` as a `ModelKind`, which the record hands to pydantic in `extends` | |
| `libraries/pydantic_settings/forms.py` | a `BaseSettings` class and its `SettingsConfigDict`: the typethon source of the `.env` reader and of the object that gathers a settings model's JSON from the environment variables and the files, the method each class gets that lists its variables, and `Settings(...)` as `Settings.model_validate` of that JSON with the keywords merged over it | pydantic-settings `EnvSettingsSource`, `DotEnvSettingsSource`; python-dotenv `parser.py` |

### `libraries/functools/`

`functools`.

| module | stage | modeled on |
|---|---|---|
| `libraries/functools/library.py` | what `functools` gives the compiler: the definition `reduce` with a first value calls, the names that work in one form only, and `cached_property` refused | CPython `Lib/functools.py` |
| `libraries/functools/forms.py` | `partial` of literals as a lambda, and a `@cache` or `@lru_cache` function as a wrapper over a table of its results and the function itself | Rust `macro_rules!` expansion |
| `libraries/functools/ordering.py` | `@total_ordering` as the `__le__`, `__gt__` and `__ge__` that `functools` builds from `__lt__` and `==` | CPython `Lib/functools.py` |

### `libraries/gzip/`

`gzip`.

| module | stage | modeled on |
|---|---|---|
| `libraries/gzip/library.py` | what `gzip` gives the compiler: what the running CPython writes into a header, the error it shares with `zlib`, and the definition `compress` without `mtime` calls | CPython `Lib/gzip.py` |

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

### `libraries/io/`

`io`, and the files that a program passes on.

| module | stage | modeled on |
|---|---|---|
| `libraries/io/library.py` | what `io` gives the compiler: the names only its source writes for the runtime's files, and the generator that a `for` over a `TextIO` or `BinaryIO` calls | |
| `libraries/io/forms.py` | `TextIO`, `BinaryIO` and `IO[...]` of `typing` read as the classes of `io`; and `open(...)` and `sys.stdout` that are passed, returned or stored, written as `io.text_file(...)` or `io.byte_file(...)`, which put the file in an object. One whose methods alone are called in the function that opened it stays a file of the runtime | Rust `Box<dyn Write>` beside `File`, escape analysis |
| `libraries/io/definitions.py` | the bases `TextIO` and `BinaryIO`, `StringIO` and `BytesIO`, and the two classes that hold a file of the runtime | CPython `Lib/_pyio.py` |

### `libraries/itertools/`

`itertools`.

| module | stage | modeled on |
|---|---|---|
| `libraries/itertools/library.py` | what `itertools` gives the compiler: the definition the arguments of `islice`, `accumulate`, `zip_longest`, `chain`, `groupby` and `product` pick, `tee` in its one form, and the refusal of more inputs than those have | CPython `Modules/itertoolsmodule.c` |
| `libraries/itertools/iterators.py` | `islice` of an iterator (a generator call, a name that holds one, `iter(xs)`, `count()`, `zip`, `range`) where it is read, as a `zip` of the picks and the iterator, so the iterator goes on after it; and `a, b = tee(xs)` as one iterator over `xs` for each name | CPython `Modules/itertoolsmodule.c`, `rustc_ast_lowering` |

### `libraries/json/`

`json` and the class behind `Any`.

| module | stage | modeled on |
|---|---|---|
| `libraries/json/library.py` | the typed C functions that read and change the tree behind an `Any`, and the headers of JSON; an `Any` crosses into Python as the values `json/python.h` reads and makes | CPython `Modules/_json.c` |
| `libraries/json/calls.py` | the types `json.dumps` writes, and `default=` called for one that it does not | CPython `Lib/json/encoder.py` |
| `libraries/json/forms.py` | `typing.Any` and the `json` module: the class `JsonValue` that holds the tree of a parsed JSON value (`runtime/json/any.h`: 16 bytes a value, its lists and objects counted and copied before a change), written in typethon and added once to a program that names `Any`, imports `json`, calls `model_dump`, `model_validate` or `Model(**x)`, or serves requests, and each `json.dumps` and `json.loads` call as a call of its functions; the checker converts a typed value to it and it to a typed value with `typeck/any_conversions.py`'s `json_conversion`, `libraries/json/any_values.py` writes the C of each conversion | pydantic `JsonValue`, CPython `json` |
| `libraries/json/codec.py` | for each type that crosses the web boundary, the C that reads it from a parsed JSON tree with pydantic's lax conversions, messages and error locations, reads it from text and writes it as JSON; a type of a library brings its own as the `JsonRules` of its rules | pydantic-core validators and serializers |
| `libraries/json/stages.py` | the C that runs the `before` validators of a field or a model that take `Any`, each over the JSON tree the one before it returned, around the C that reads the last tree | pydantic-core `validators/function.rs` |
| `libraries/json/names.py` | the name and the C signature of the functions that read, check and write each type as JSON, and the label pydantic gives a type in the location of an error | pydantic-core `Validator::get_name` |
| `libraries/json/support.py` | what a program that crosses JSON gets beside its functions, from the `JsonUse` each call left: the C of its classes' readers and writers, the functions that run their validators, the text of a `ValidationError`, and one function per type read from or written as a text | pydantic-core `SchemaValidator`, `SchemaSerializer` |
| `libraries/json/any_values.py` | the C of the conversions between a typed value and the tree of an `Any`, one function per type, and of a model read from or written as a text | |
| `libraries/json/crossing.py` | how a class crosses JSON, as data: its fields with their keys, limits, defaults and functions, which `libraries/pydantic/finish.py` fills for a model and `support.py` for a plain class; `Form`, the C that reads and writes a class of its own form such as a URL; and `JsonUse`, what a call asks to be read or written | pydantic-core `core_schema` |

### `libraries/logging/`

`logging`.

| module | stage | modeled on |
|---|---|---|
| `libraries/logging/library.py` | what `logging` gives the compiler: its two stages, the check of each logger call, `Logger` and `Handler` as handles shared freely, and the two C functions that write a line and format a time | CPython `Lib/logging/__init__.py` |
| `libraries/logging/forms.py` | `logging.handlers.RotatingFileHandler` read as a name of `logging`; then each handler class as the function that makes one, `sys.stdout` and `sys.stderr` as numbers, `logging.info(...)` as a call of the root logger, `__name__` as the name of the file's module; the check of a format written out, and the refusal of a traceback that would go anywhere but stderr | CPython `Lib/logging/__init__.py`, `rustc_ast_lowering` |
| `libraries/logging/loggers.py` | each call of a logger by its type: the level, and the message as the f-string that its template and values mean | CPython `Lib/logging/__init__.py` |
| `libraries/logging/definitions.py` | loggers, handlers, formatters and records in typethon: the tree of loggers and the handlers are module values, and a `Logger` or `Handler` holds its number in them | CPython `Lib/logging/__init__.py`, `Lib/logging/handlers.py` |

### `libraries/math/`

`math`.

| module | stage | modeled on |
|---|---|---|
| `libraries/math/library.py` | what `math` gives the compiler: its functions, its constants and the names it refuses with a reason |  |
| `libraries/math/table.py` | the C, result and argument kinds of each function of `math` that takes numbers | CPython `Modules/mathmodule.c` |
| `libraries/math/check.py` | the types a call of `math` takes, with the lists of `prod`, `fsum` and `dist` | `rustc_hir_typeck::callee` |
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
| `libraries/os/rewrite.py` | `os.environ[k]` and `k in os.environ` as calls, and `os.path.join` of more parts as nested calls | `rustc_ast_lowering` |
| `libraries/os/forms.py` | `os.environ` where a copy of it is read, `os.walk`, `os.scandir`, `os.stat`, `os.lstat`, `os.DirEntry` and `os.stat_result`: each written as the function or class of the typethon source that stands for it, added after the imports of a program that names it; a `for` over `os.walk` whose body reads the list of folders written as a `while` that hands the list back before the next step, so changing it prunes the walk; `onerror=` and a call whose items are not read on the spot refused | CPython `Lib/os.py` `walk`, `Modules/posixmodule.c` |

### `libraries/pathlib/`

`pathlib`; its functions are typethon source in `libraries/pathlib/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/pathlib/library.py` | `Path` as a distinct type over `str`: its properties, its `/`, what it refuses and why, and the call that makes one of a text already normal | CPython `Lib/pathlib.py` |
| `libraries/pathlib/forms.py` | before everything else: `p.open(...)` into `open(p, ...)` | `rustc_ast_lowering` |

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
| `libraries/sqlite3/calls.py` | the packing of SQL parameters into one `bytes` and a row read as the type it is assigned to: which types each takes and the error for the rest | `rustc_hir_typeck` expectation |
| `libraries/sqlite3/rows.py` | the C of a program that imports `sqlite3`: the `#define`s of its exception codes, the packing of each parameter type and the check and building of each row type | |
| `libraries/sqlite3/prelude.py` | `Connection`, `Cursor`, the exception hierarchy and `connect`, written in typethon over a few native handle calls | CPython `Modules/_sqlite` |

### `libraries/struct/`

`struct`.

| module | stage | modeled on |
|---|---|---|
| `libraries/struct/library.py` | the stage that rewrites the calls of `struct` | |
| `libraries/struct/forms.py` | `struct.pack`, `unpack`, `unpack_from`, `iter_unpack`, `calcsize` and `Struct` with a format written out: the layout worked out at compile time with CPython's `struct`, and one typed function per format that reads and writes the bytes | CPython `Modules/_struct.c` |

### `libraries/subprocess/`

`subprocess`.

| module | stage | modeled on |
|---|---|---|
| `libraries/subprocess/library.py` | what `subprocess` gives the compiler: the definition `run` and `check_output` with `text=True` call | CPython `Lib/subprocess.py` |

### `libraries/sys/`

`sys`.

| module | stage | modeled on |
|---|---|---|
| `libraries/sys/library.py` | the calls of `sys` with their types and C, and its constants | CPython `Python/sysmodule.c` |
| `libraries/sys/rewrite.py` | `sys.argv` as `sys.$argv()`, and the refusal to change it | `rustc_ast_lowering` |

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
| `libraries/tomllib/library.py` | `tomllib.loads(text)` as `json.loads` of the JSON text its definitions make, and `tomllib.load(f)` as `loads` of `f.read().decode()` | CPython `Lib/tomllib/` |

### `libraries/unicodedata/`

`unicodedata`; its functions are typethon source in `libraries/unicodedata/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/unicodedata/library.py` | the typed C functions of `text/ucd_properties.h`, `text/ucd_numbers.h`, `text/ucd_names.h` and `text/ucd_normal.h`, the parts of the Hangul syllable names, the definition a call with a default picks, and `lookup` of a literal name written as its character | CPython `Modules/unicodedata.c` |
| `libraries/unicodedata/tables.py` | the C tables those headers read, made from the `unicodedata` of the running CPython for a program that uses the header | CPython `Tools/unicode/makeunicodedata.py` |

Row `codegen/class_numbers.py`, new second cell: for a library class that is a number, as `Fraction`: the C over its methods by which a dict, a set, `sum`, `min`, `max` and a union hash, add and compare it; and for one that is only a key, as `IPv4Address`, the hash

### `libraries/urllib_parse/`

`urllib.parse`.

| module | stage | modeled on |
|---|---|---|
| `libraries/urllib_parse/library.py` | what `urllib.parse` gives the compiler: the definition `urlencode` with `doseq` calls | CPython `Lib/urllib/parse.py` |

### `libraries/uuid/`

`uuid`.

| module | stage | modeled on |
|---|---|---|
| `libraries/uuid/library.py` | the type `UUID`, its comparisons, conversions and `hex`, and `UUID(...)`, `uuid4` and `uuid5` | CPython `Lib/uuid.py` |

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
| `libraries/argparse/lower.py` | `import argparse` before the library is added: the parsers read at compile time, each `parse_args`, `error`, `print_help` and `format_help` call rewritten to the generated functions, a field that only some commands require read as given where the program tests the command, `argparse.Namespace` and `argparse.ArgumentTypeError` written as the classes that stand for them | CPython `Lib/argparse.py`, `rustc_ast_lowering` |
| `libraries/argparse/source.py` | the tables of actions and parsers as typethon source, the help, usage and version texts that CPython's `argparse` formats at 80 columns, one class of typed fields per command line and the function that fills it from what the run-time scan found | CPython `Lib/argparse.py` `_get_formatter`, `Namespace` |
| `libraries/argparse/collect.py` | the builder statements of each parser (`ArgumentParser`, `add_argument`, groups, subparsers, `set_defaults`), read from literals into real `argparse` objects of the running CPython, so it checks them and fills in their defaults and destinations, and removed from the program | CPython `Lib/argparse.py` |
| `libraries/argparse/run.py` | the run-time scan of a command line as typethon source: prefix abbreviations, `--opt=value`, clusters, `--`, negative numbers, `nargs`, sub-commands, mutually exclusive groups, the messages and exit code 2 of `ArgumentParser.error` | CPython `argparse.py` `_parse_known_args`, `consume_optional`, `_get_values` |

### `libraries/auth/`

`hashlib`, `hmac`, `secrets`, `base64`, JWT and password libraries.

| module | stage | modeled on |
|---|---|---|
| `libraries/auth/library.py` | what `hashlib`, `hmac`, `secrets`, `base64`, the gzip layer, JWT and the password libraries give the compiler | |
| `libraries/auth/imports.py` | after `libraries/auth/hashing.py`: the `jwt`, `jose`, `pwdlib`, `passlib` and `bcrypt` imports of a program, in every spelling (`import jwt`, `from jwt.exceptions import InvalidTokenError`, `from jose import JWTError, jwt`, `import x as y`): each name used is replaced by the function or class of the typethon source that stands for it, that source is added after the imports, a literal `algorithm` that is not HS256, HS384 or HS512 and a `PasswordHash` or `CryptContext` of a kind typethon lacks are rejected, and `exp`, `iat` and `nbf` given as a `datetime` are written as whole seconds; returns whether `JsonValue` is needed | PyJWT `api_jwt.py`, python-jose `jwt.py`, pwdlib `PasswordHash`, passlib `CryptContext`, `rustc_ast_lowering` |
| `libraries/auth/hashing.py` | the `hashlib`, `hmac`, `secrets` and `base64` imports of a program: each module written as typethon source that calls the typed C functions of `crypto/digest.h`, and each `hashlib.sha256` or `hmac.new` name in the program replaced by the function that stands for it; `blake2b` and `blake2s` with their size, key, salt and person over `crypto/blake2_hash.h` | CPython `Lib/hashlib.py`, `Lib/hmac.py`, `Lib/base64.py` |
| `libraries/auth/jwt_prelude.py` | the typethon source of PyJWT and python-jose over the natives of `crypto/digest.h`: the compact signed token with PyJWT's separators and key order, `decode` with the order of PyJWT's checks (segments, header, signature, payload, `require`, `iat`, `nbf`, `exp`, `iss`, `aud`, `sub`, `jti`), its messages and its exception classes, and the `jwt_seconds` native that makes a `datetime` whole seconds | PyJWT `api_jws.py`, `api_jwt.py`, `exceptions.py`, python-jose `jwt.py` |
| `libraries/auth/password_prelude.py` | the typethon source of `bcrypt`, `pwdlib` (`PasswordHash`, `Argon2Hasher`, `BcryptHasher`) and `passlib.context.CryptContext`: the `$2b$` and `$argon2id$` strings, their parsing and the constant-time comparison, over the natives of `crypto/bcrypt.h` and `crypto/argon2.h` | bcrypt, pwdlib `password_hash.py`, passlib `context.py`, argon2-cffi |
| `libraries/auth/password_tables.py` | the tables `crypto/bcrypt.h` and `crypto/argon2.h` read, computed when a program needs them: the 1042 words of the Blowfish P-array and S-boxes, which are the hexadecimal digits of pi by Machin's formula, and BLAKE2b's initial words from the square roots of the first primes; `libraries/auth/library.py` lists each header with its table before it | OpenBSD `bcrypt.c`, `blowfish.c`, RFC 9106, RFC 7693 |
| `libraries/auth/digest_tables.py` | the tables `crypto/digest.h` reads, the SHA and MD5 constants computed from the first primes and from sines, which `libraries/auth/library.py` places before the header; it also lists `system/gzip_stream.h`, the deflater of a live answer behind the function pointers of `tt_deflate` | CPython `Modules/_hashopenssl.c`, `Modules/zlibmodule.c` |

### `libraries/http/`

`httpx`, `requests` and `urllib.request`.

| module | stage | modeled on |
|---|---|---|
| `libraries/http/library.py` | the headers of the HTTP client (`client/http_tls.h`, `client/http_decode.h`, `client/http_cookies.h` (the cookie store), `client/http_client.h`, `client/http_calls.h`, and `client/http_async.h` for a send that is awaited), each with the headers it needs and its link flags | CPython `Modules/_ssl.c`, `Lib/http/client.py`, `Lib/http/cookiejar.py` |
| `libraries/http/client.py` | `import httpx`, `import requests` and `import urllib.request`, before the library: removes the imports, writes each `httpx.NAME`, `requests.NAME` and `urlopen` as the class or function the prelude holds, refuses a name it does not have and a program that uses two of the three, and puts the prelude after the imports | PyO3's module registration |
| `libraries/http/requests_prelude.py` | `requests.get`, `Session`, `Response` and its exceptions, and `urllib.request.urlopen` with `URLError` and `HTTPError`, written in typethon over the same send | `requests/api.py`, `sessions.py`, `models.py`, CPython `Lib/urllib/request.py` |
| `libraries/http/httpx_prelude.py` | `httpx.Client`, `AsyncClient`, `Response`, `Headers`, `get` and the other verbs, and the exception tree, written in typethon with httpx's messages | `httpx/_client.py`, `_models.py`, `_exceptions.py` |
| `libraries/http/prelude.py` | the typed calls of the client's C (`natives`), and the typethon source every HTTP module shares: the raw result, the encoding of parameters, forms, JSON and cookies, and the blocking and the `async` send | `httpx/_client.py`, `httpx/_urlparse.py` |

### `libraries/re/`

`re`.

| module | stage | modeled on |
|---|---|---|
| `libraries/re/library.py` | the C of a program that imports `re`: `text/regex.h`, the table of its patterns and `text/re_module.h`, which runs a scan of a string for the prelude; for a program with patterns built at run time also `text/re_run_time.h`, the case tables of the running CPython, `text/regex_parse.h` and `text/regex_build.h` | CPython `Modules/_sre` |
| `libraries/re/module.py` | `import re`: each call of `re` or of a pattern rewritten to the prelude function of its group count, the prelude added after the imports; a call whose pattern or flags only the running program knows goes to `libraries/re/run_time.py`; a pattern written as `bytes` goes to the prelude for `bytes` | CPython `Lib/re/__init__.py`, `rustc_ast_lowering` |
| `libraries/re/matches.py` | `m.group(1)`, `m["name"]`, `m.groups()` and `m.groupdict()` of a match whose pattern is known, written as the calls that give a `str` for a group every match has, and `a, b = m.groups()` as a tuple of known length | |
| `libraries/re/flow.py` | which patterns the match in each variable may come from: a walk in the order of execution that joins the branches of `if`, loops, `try` and `match` | `rustc_mir_dataflow` |
| `libraries/re/patterns.py` | each pattern, given as a literal or a module constant, compiled once with its flags, and the pattern and arguments a call of `re` names; a pattern is a `str` or a `bytes` | CPython `Lib/re/__init__.py` |
| `libraries/re/groups.py` | the groups that take part in every match of a pattern: not under a repeat that may run zero times, an alternation, a conditional group or a negative look-around | CPython `Lib/re/_parser.py` |
| `libraries/re/run_time.py` | calls of `re` whose pattern, flags or template is known only when the program runs, as calls of `$re_compiled(pattern, flags)`; which of the two preludes a program gets; and the larger one, whose `Pattern` holds a pattern number or a `bytes` of the words that `text/regex_build.h` made, whose `re.error` has `msg`, `pattern`, `pos`, `lineno` and `colno`, and which reads templates | CPython `Lib/re/__init__.py`, `_parser.py` `parse_template` |
| `libraries/re/prelude.py` | `Match`, `Pattern` and the functions that find, split and replace, written in typethon over the four functions of `text/re_module.h`, and the typed C functions of both preludes; `Pattern[bytes]` and `Match[bytes]` come from the same templates over `tt_rx_scan_bytes` | CPython `Lib/re/__init__.py`, `Modules/_sre` |
| `libraries/re/matcher.py` | the C text of a compiled pattern: its words as a table and the Unicode category tables its matcher reads | Rust `regex` as pydantic-core uses it |
| `libraries/re/regex_compile.py` | a pattern parsed with CPython's own parser and compiled to the words `text/regex.h` runs: groups, back references, counted and lazy repeats, atomic groups, look-around, flags, and the template of a replacement; a pattern without back references, conditional groups, look-around or atomic parts also gets a second program whose `SEEN` words name what the rest of a match depends on (the loop counts, and whether an iteration is still empty), so the matcher tries each state at each position once; a `bytes` pattern is compiled with the ASCII classes | CPython `Lib/re/_compiler.py`, `_parser.py` |

### `libraries/signal/`

`signal`.

| module | stage | modeled on |
|---|---|---|
| `libraries/signal/library.py` | what `signal` gives the compiler | |
| `libraries/signal/forms.py` | `import signal`: each signal as its number, `raise_signal` and `signal.signal` with `SIG_IGN` or `SIG_DFL` as calls of `runtime/system/signals.h`, and a function as the handler refused | CPython `Lib/signal.py`, `Modules/signalmodule.c` |

### `libraries/sqlmodel/`

`sqlmodel`.

| module | stage | modeled on |
|---|---|---|
| `libraries/sqlmodel/library.py` | the stage that rewrites tables and sessions, and `Field` as a call whose constants are written out | |
| `libraries/sqlmodel/lower.py` | `from sqlmodel import ...` before `collect_sqlite`: each `SQLModel` class becomes a `BaseModel` without its `table=True` and SQL-only `Field` keywords, the columns of each table are read from its merged fields, and the generated code is put in the module | SQLModel `main.py` `SQLModelMetaclass` |
| `libraries/sqlmodel/sites.py` | each call that reaches a session, `session.get`, `session.exec`, `session.add`, `session.delete`, `session.refresh`, `create_engine` and `SQLModel.metadata.create_all`, written as a call of the generated functions, and the error for a changed object that is never added; the values a query kept in a variable reads are worked out where it is built | SQLAlchemy `orm/session.py` |
| `libraries/sqlmodel/query.py` | a `select(Hero).where(...).order_by(...).offset(...).limit(...)` chain as SQL text with `?` marks and the expressions bound to them, worked out at compile time | SQLAlchemy `sql/elements.py` operators, `sql/compiler.py` |
| `libraries/sqlmodel/source.py` | the typethon source of `Session` and `create_engine`'s engine, and for each table the methods `sql_add`, `sql_refresh`, `sql_delete` and the functions that run a query and read its rows into the class | SQLAlchemy `orm/session.py`, `orm/loading.py` |
| `libraries/sqlmodel/tables.py` | a table's columns, their SQL types, primary key, index, unique and foreign key, the order tables are created in, and the `CREATE TABLE` and `CREATE INDEX` text | SQLAlchemy `schema.py`, `sqltypes.py` |

### `typeck/`

Types and use modes of every expression, as side tables (`rustc_hir_typeck`, Clang `lib/Sema`). The checker is one state, `FnCtxt`,
and functions over it, `infer_BinOp(cx, e, ...)` in the file of its job; the rows stand highest first, and a module imports only
the modules below it.

| module | stage | modeled on |
|---|---|---|
| `typeck/check.py` | the checker: collects classes, constants and signatures, checks each function body once, fills `Entries`, and gives the typed program; a method a subclass inherits is checked only when something calls it | `rustc_hir_typeck` |
| `typeck/statements.py` | the table from each kind of statement to its function, and `if`, `while`, `assert`, `break`, an annotated assignment and an expression that stands alone | `rustc_hir_typeck::fn_ctxt::checks` `check_stmt` |
| `typeck/stores.py` | assignments to a tuple, field, element, slice or property, swaps, `x += v` and `del`, with the objects and keys a statement names twice worked out once, and `x += v` as a call of the `__iadd__` of its class | `rustc_hir_typeck::expr` `check_expr_assign` |
| `typeck/raising.py` | `try` and its handlers, `raise` and its cause | CPython `Python/compile.c` `compiler_try` |
| `typeck/patterns.py` | which values each `case` of a `match` covers: a pattern's type, a value no case covers, a case earlier cases cover and the union members that reach the last case, by the usefulness algorithm | `rustc_pattern_analysis` |
| `typeck/loops.py` | `for` loops: how the loop variables bind to what the iterable gives, through `zip`, `enumerate` and tuples | |
| `typeck/expressions.py` | the table from each kind of expression to its function, the conversion of a value to the type its place expects, what a condition may test, and constants, names, `:=`, `and`, `or` and `if` expressions | `rustc_hir_typeck::expr` |
| `typeck/fstrings.py` | each field of an f-string: its conversion, whether its type can be shown, and its format spec: one written out is read here, one with fields of its own or held in a variable becomes a call of `runtime/objects/format_spec.h`, and an object with `__format__` is given the text | `rustc_builtin_macros::format` |
| `typeck/displays.py` | list, set, dict and tuple displays and comprehensions, a display with `*` or `**` as steps that add each part to the new value | `rustc_hir_typeck::expr` `check_expr_array` |
| `typeck/operators.py` | operators, comparisons and `in` | `rustc_hir_typeck::op` |
| `typeck/blocks.py` | a block of statements: each one checked on its own, so an error poisons the names it would have bound and the next is checked, and what is known of a variable after a branch or a loop | `rustc_hir_typeck::fn_ctxt::checks` `check_block_with_expected` |
| `typeck/attributes.py` | a field, property, element, slice or enum member that an expression reads, and the borrow or copy it gives | `rustc_hir_typeck::expr` `check_expr_field`, `check_expr_index` |
| `typeck/any_copies.py` | which lists, dicts and objects move into an `Any` and which `Any` moves into a typed list or dict, and the error for a typed copy of an item of an `Any` that is changed in place, or whose source is | `rustc_hir_typeck::expr_use_visitor` |
| `typeck/callee.py` | a call expression: what stands before the parentheses, and the table from each builtin to its function | `rustc_hir_typeck::callee` |
| `typeck/attribute_calls.py` | a call through an attribute, `x.f(...)`: a function of a module, a static method, a method of a class, a method of a library's type or of a builtin type, with the table from each builtin type to its methods; and `append`, `update` or `add` on a list, dict or set made empty, which gives it its item type | `rustc_hir_typeck::method` |
| `typeck/generic_constructors.py` | a call of a generic class that leaves out the type arguments: each is read from the type the place expects or from the arguments, and the object is made from the copy of the class for them | `rustc_hir_typeck::callee`, `rustc_infer` unification |
| `typeck/named_calls.py` | a call of a function, class, enum, exception or `NewType` by its name: its parameters, the arguments bound to them and checked, and the object a class without `__init__` makes; `invoke`, which binds and checks the arguments, also serves the calls of methods | `rustc_hir_typeck::callee` `confirm_builtin_call` |
| `typeck/copying.py` | `copy.deepcopy(x)` and `x.copy()`: which values may be copied, and the edit for a copy that is not needed, that CPython lacks or that would share items | `rustc_hir_typeck::method`, Rust `Clone` |
| `typeck/inferred_params.py` | the error for each type a program leaves out and the fix that writes it: a parameter from what its calls pass, its default and what `typeck/param_uses.py` finds, a result from the body, a field of `__init__` from what is stored, there or in another method; a parameter of an override from the method it overrides, and one of a function passed as a value from the `Callable[...]` that takes it; a function with an untyped parameter is not checked until the type is written | TypeScript `--noImplicitAny` and its quick fix "infer from usage" |
| `typeck/generics.py` | calls of generic functions and methods: the type each argument, function value and packed `*args` or `**kwargs` gives each type variable, and the copy of the function lowered, resolved and checked for those types, so later stages see only plain functions | rustc monomorphization, `rustc_infer` unification |
| `typeck/methods.py` | the methods of `list`, `dict` and `set`, `set`, `frozenset` and `tuple` of an iterable, and the change each method makes to its receiver | `rustc_hir_typeck::method` |
| `typeck/reductions.py` | `sorted`, `list.sort`, `sum`, `any`, `all`, `min` and `max`, with a `key=` as the list of keys it was lowered to | CPython `Python/bltinmodule.c` |
| `typeck/record_methods.py` | `_replace`, `_asdict` and `_fields` of a named tuple, written as the constructor call, the dict display and the tuple of names they mean | CPython `Lib/collections/__init__.py` `namedtuple` |
| `typeck/assignments.py` | what an assignment to a variable does: binds, moves or borrows the value, which parameters a function changes, and which changes through `inout` reach the caller | `rustc_hir_typeck::expr_use_visitor` |
| `typeck/returns.py` | what a function gives back: the type a `return` or `yield` has, a result inferred from the body, and a part of a parameter lent or refused | `rustc_hir_typeck::expr` `check_expr_return` |
| `typeck/variants.py` | a call of a library function that has another definition for an argument that is a text, that is not `None`, that is left out or that has one of the types the library names: the definition the argument picks by its type | `rustc_hir_typeck::method` |
| `typeck/method_values.py` | a class, an enum, a builtin, `Class.method`, `str.upper` or `obj.method` where a `Callable[...]` is expected: a function of its own that calls it, made when the expression is checked, with the object a bound method belongs to as its first captured variable | `rustc_hir_typeck::closure`, Python bound methods |
| `typeck/instance_tests.py` | `isinstance`, `callable` and `type(x)`: the subclass or union member each test tells | mypy `checkexpr.py` |
| `typeck/exception_values.py` | an exception as a value: one made without raising it, `isinstance` of one, its `args`, `__cause__`, `__context__`, `__suppress_context__` and `__notes__`, the `code` of a `SystemExit`, `add_note` on the name of a handler, a user exception object kept as an `Exception`, and the refusal to compare two | CPython `Objects/exceptions.c` |
| `typeck/conditions.py` | what a condition tells about each optional, union and literal variable where it is true and where it is false | mypy `checker.py` `find_isinstance_check` |
| `typeck/any_values.py` | an `Any` once a test tells its kind: `isinstance(x, dict)`, a tuple or union of kinds and `type(x) is int` as a call of `JsonValue.is_kind`, the type a name holds where the test is true, kept in the same `narrowed` table as a union member, the read of that name as the type, and the reads that stay on the JSON text (`x["k"]`, `len(x)`, `x is None`, `print(x)`, a change in place) | mypy `binder.py` |
| `typeck/function_values.py` | nested functions, lambdas and `Callable[...]` parameters: the signature of each lifted function, a function passed as a value, one whose other parameters have defaults as a function of its own that calls it, and a call of a parameter | `rustc_hir_typeck::closure` |
| `typeck/collect.py` | class fields, function signatures and parameters, before any body is checked | `rustc_hir_analysis::collect` |
| `typeck/instances.py` | copies of generic classes: the class made for each set of type arguments an annotation or a call names, its base linked, its fields and methods declared, and the protocols a type argument must fit | rustc monomorphization |
| `typeck/native_calls.py` | `LibrarySite`, the object behind the `Site` protocol: what a library's check may ask the checker; the `$native_...` calls, the calls of a module's functions (`math.sqrt`) and the methods a library types: the C function of `Libraries` whose argument types fit, or the library's own check of a call whose C depends on its types | `rustc_hir_typeck::callee` |
| `typeck/awaits.py` | `await`, `anext` and `aclose` of an async generator, and the methods of a task: a coroutine is only awaited or handed to a task, and a task takes owned or copied parameters only | `rustc_hir_typeck` `check_expr_await` |
| `typeck/builtin_calls.py` | the other builtins that take values (`print`, `pow`, `len`, `str`, `int` and the conversions of `middle/conversions.py`), and an object given to one that its class answers with `__len__`, `__str__` or the like | CPython `Python/bltinmodule.c` |
| `typeck/enum_calls.py` | a method, property or field of an enum member as a call of the function `expand/enum_lower.py` lifted out of the class, and `str(m)`, `print(m)` and an f-string field of a member whose enum defines `__str__` as a call of it | `rustc_hir_typeck::method` |
| `typeck/shown.py` | whether a value can be printed and compared: a class without a `repr` or with another `__eq__` in a subclass is refused | CPython `Objects/object.c` `PyObject_Repr` |
| `typeck/files.py` | `open`, `input` and the methods of a file: the modes, the types each method takes and gives, and a file kept in its variable | `rustc_hir_typeck::method`, Rust's `std::fs::File` |
| `typeck/byte_methods.py` | the `bytes` type's methods, `bytes.fromhex` and `bytes.maketrans` | `rustc_hir_typeck::method` |
| `typeck/text_methods.py` | the methods of `str`, those `bytes` shares with it, and `str.encode` and `bytes.decode` with the codec and error handler as literals the checker turns into constants, and the refusal of `str.maketrans` outside `translate` | `rustc_hir_typeck::method` |
| `typeck/number_methods.py` | the methods of `int` and `float` (`bit_length`, `to_bytes`, `as_integer_ratio`, `hex` and the rest), `int.from_bytes`, `float.fromhex` and the reads of `real`, `imag`, `numerator` and `denominator` | `rustc_hir_typeck::method` |
| `typeck/iteration.py` | what a `for`, a comprehension or `next` reads from each iterable: a list, range, dict view, text, iterator, object with `__iter__` or tuple whose items have one type | |
| `typeck/library_objects.py` | an object of a library class that names the field holding its items, or whose `__iter__` reads one, where the program iterates it or looks up a key its loop just gave: the list or dict it holds, read in its place | |
| `typeck/method_calls.py` | the call of a method of a class by its name, for `obj.m()`, an operator or a builtin, the other method a library gives for the type of an operator's second operand, and the receiver it is given: read, changed or moved | `rustc_hir_typeck::method::confirm` |
| `typeck/dispatch.py` | which subclass objects stand in for a base: where an object is boxed or lent as its base, the fields each needs and the methods each call on a base reaches | `rustc_hir_typeck::coercion` unsizing to `dyn Trait` |
| `typeck/open_fields.py` | a field that `__init__` leaves as `None`, `[]`, `{}` or `set()` without a type: what the other methods store in it, for the error that writes its type; a statement that reads it is not checked further until the type is written | TypeScript's `--noImplicitAny` fix "infer from usage" |
| `typeck/places.py` | the type of each variable, field, element and slice an expression names, and which calls lend a part of a stored value | `rustc_hir_typeck::expr` `check_expr_field`, `check_expr_index` |
| `typeck/any_conversions.py` | where a typed value becomes an `Any` and an `Any` a typed value, which displays hold `Any`, and what a library's check may ask about a type | `rustc_hir_typeck::coercion` |
| `typeck/distinct.py` | a distinct type a library declares over a builtin type, as `pathlib.Path` over `str`: its constructor, attributes, methods and operators as calls of the functions `TYPE__NAME` of the library's own source, and the refusal of what `Distinct` says it lacks, of a comparison with its base type and of a `repr` | `rustc_hir_typeck::method` |
| `typeck/open_types.py` | a list, dict or set made empty: its item type found from the first value stored in it, the base in place of a class that has subclasses, and the error for one that never gets a value | rustc inference variables, mypy `partial types` |
| `typeck/arguments.py` | the arguments of a call bound to parameters and checked against their types, with `*args`, `**kwargs` and defaults | `rustc_hir_typeck::fn_ctxt::checks` `check_argument_types` |
| `typeck/variables.py` | what a name refers to where it is read: a local, a module value, a function, an enum or an exception; the names a program may not define, and the type of a function that is not known yet | `rustc_hir_typeck` `check_expr_path` |
| `typeck/typed_dict_calls.py` | each `m["key"]`, `m.get("key")`, `del m["key"]`, dict display and `"key" in m` test of a `TypedDict`, read where the checker sees the type: the key is checked against the class, the site is recorded in `Modes.keyed` and the front end runs again, so `models/typed_dicts.py` rewrites it | mypy `typeddict.py` |
| `typeck/param_uses.py` | what the body of a function tells about a parameter without a type: the typed parameters of functions, builtins and library calls it is handed on to, the typed field it is stored in and the type of its default; where none tells it, the first operation of the body that uses it, for the help | TypeScript's quick fix "infer from usage" |
| `typeck/param_evidence.py` | the type that the operations of a body give a parameter no call passes a value to: arithmetic, comparisons and `or` with a value of known type, an index, a loop over it whose variable has such a type, the methods of a text, a file or the one class of the program that has every member it reads | TypeScript's quick fix "infer from usage" |
| `typeck/constant_tests.py` | the edit that takes out a test of `None` or an `isinstance` whose answer the type already gives: the operand of an `or` or `and`, the branch of an `if` expression, or the `if` or `assert` statement | clippy `redundant_pattern_matching` |
| `typeck/none_asserts.py` | the edit for a `T | None` read as a `T`: `assert x is not None` on the line before, by `syntax/unconditional.py` | |
| `typeck/late_fields.py` | the edit for a field that a method such as `reset` sets first: the same assignment in `__init__`, where the value names nothing of that method | |
| `typeck/narrowing.py` | the names and paths narrowed to one type where the program stands, the values an `Any` was tested to hold, and which assignments and calls end that | mypy `binder.py` |
| `typeck/never_returns.py` | functions that never return: a call that ends its path, an unannotated function inferred as one, the refusal of a `return` in one and of a function that may return where a parameter takes `Callable[..., NoReturn]`, and the fix `-> NoReturn` for a `-> None` function whose every path raises or exits | mypy `NoReturn`, pyright `isAfterNodeReachable`, Rust `!` |
| `typeck/renames.py` | the edit for a variable given a value of another type and for a read-only parameter given a new value: a name of its own from there on, or a copy at the start of the function where the value comes back around a loop or a branch; and the edit that renames a parameter or local named like a builtin, a module or a definition | TypeScript's rename refactoring |
| `typeck/tables.py` | the edit for a tuple of items of one type that is indexed by a variable, looped over or searched: the annotation `tuple[T, ...]` where the name is given its value | clippy's `useless_vec`, the other way round |
| `typeck/annotations.py` | the type a written annotation names, one function per generic form, the type of a module constant, and the error for a value of another type | `rustc_hir_analysis::hir_ty_lowering` |
| `typeck/lineage.py` | the bases and subclasses of a class, the method a class has by a name, the class an instance was made from, and which classes a library made | `rustc_middle::ty::adt` |
| `typeck/state.py` | `FnCtxt`, the one state of the checker: every table and every fact of the path being checked, declared once, with the current function and what `aside` puts back after another function is checked; and `Entries`, the eight calls that lead from a low module back up (an expression, a conversion, a condition, a statement, a call, an invocation, a generic class and the check of another function) | `rustc_hir_typeck::FnCtxt` |
| `typeck/choices.py` | what the checker learns about the locals of one function while it checks it: which borrow, own or may be `None`, and which displays hold `Any`; when it learns one, what the function's check recorded is undone and that function alone is checked again | `rustc_hir_typeck` fallback, mypy `partial types` |

### `codegen/`

MIR to C (`rustc_codegen_ssa`, `mypyc/codegen`).

| module | stage | modeled on |
|---|---|---|
| `codegen/stub.py` | the `.pyi` stub of a module: the types Python callers see, without `inout` and `own` | mypy `stubgen` |
| `codegen/extension.py` | an extension module: the Python type of each class, the constructors, the module's tables and its `PyInit`, with `core/extension.h` and, for exceptions, `core/extension_errors.h` | mypyc, PyO3 |
| `codegen/raised_classes.py` | an exception class with fields as Python sees it: the object made when one leaves the module, its fields set as attributes, `args` from the text the raise kept, the typethon value read back for each method, and `__init__` | PyO3 `create_exception!`, CPython `BaseException` |
| `codegen/special_slots.py` | the special methods of a class as the slots of its Python type, the ones a dataclass writes and the ones the program writes alike, `NotImplemented` for an operand a method does not take, and the iterator type `__iter__` returns, which borrows the object while it lives | PyO3 `#[pymethods]` protocols, CPython `Objects/typeobject.c` |
| `codegen/python_calls.py` | the C function Python calls for each function and method: its arguments bound and converted, the borrows it takes, the call, what it writes back and its result, and the row of the method table | mypyc `emitwrapper`, PyO3 |
| `codegen/module_uses.py` | the run-time borrow flag of each module value a function changes, and which of them each call from Python takes, from `mir/summaries.py`; a call that reaches none takes none | Rust `RefCell`, PyO3 `PyRefMut` |
| `codegen/emit_program.py` | the whole C program in the order C needs it: runtime headers, types, helpers, functions and `main` | `rustc_codegen_ssa::base` |
| `codegen/dicts.py` | each dict type's entries in insertion order and an index into them probed linearly, as CPython's compact dict keeps entries apart from its index | CPython `Objects/dictobject.c` |
| `codegen/emit_frames.py` | the emitters of generators, coroutines and async generators: a local that is still read after a `yield` or an `await`, that owns a value, that is borrowed or that tells whether a drop runs lives in the frame, and every other one is a C local of the step function | `rustc_mir_transform::coroutine` |
| `codegen/async_generators.py` | each async generator's frame: a heap-allocated struct of its locals and the item it last yielded, one step function that resumes it at the `yield` or `await` it stopped at (yields numbered first), the `anext` and `aclose` futures that step it from the awaiting task, and the drop that closes it at once or, when a `try` around a `yield` has cleanup, in a task of its own as `loop.call_soon_threadsafe(create_task, aclose())` does | CPython `asyncgen`, `rustc_mir_transform::coroutine` |
| `codegen/emit_func.py` | MIR → C for one function, one label per basic block | `rustc_codegen_ssa::mir` |
| `codegen/unions.py` | the functions of each union type, which drop, copy and show the member it holds, and the C that hands a union to a wider one and reads the number a union holds, one function per pair of types | `rustc_codegen_ssa::mir::rvalue` |
| `codegen/python_functions.py` | the C function behind each `Callable[...]` that Python gives the module: its arguments made Python objects, the call, the result read back and checked, and the exception Python raised taken into the runtime; and the release of a callable the module kept | PyO3 `Py<PyAny>::call1` |
| `codegen/callables.py` | each function value's C: a struct per `Callable[...]` type that holds the call, a struct per function passed as a value that adds the variables it reads, and a thunk that calls the function with them; for an owned function value (`BoxFnT`) a counted heap block that holds those variables with its release function and, for a callable of Python, that object, the one that makes it, and the drop, copy and equality of its pointer | `rustc_codegen_ssa::meth` closure vtables, C++ lambda closure types |
| `codegen/python_values.py` | the conversion of each type to a Python object and back | PyO3 `FromPyObject`, `IntoPyObject` |
| `codegen/exports.py` | which functions, classes and exception classes Python reaches, and the errors for a signature, a special method or a field that cannot cross into Python | PyO3 |
| `codegen/generators.py` | each generator's state: a struct of its locals, the function that makes it, one that resumes it at the `yield` it stopped at, and one that closes it by unwinding from that `yield`; a generator that makes its own iterator, directly or through another, keeps its locals in a heap block its iterator points to, freed when it ends, unwinds or is closed | `rustc_mir_transform::coroutine`, CPython `gen_close`, `Box<dyn Iterator>` |
| `codegen/sets.py` | each set type's open-addressing table, probed, grown and copied as CPython's `setobject.c` does, so a set prints in CPython's order; a `frozenset[T]` has the C struct of `set[T]` and its own functions, as `tuple[T, ...]` has the struct of `list[T]`, and is copied as an exact clone of the table, as CPython shares the object | CPython `Objects/setobject.c` |
| `codegen/vtables.py` | one vtable per class whose objects stand in for a base: its number, field offsets and one slot per method, nested so it starts with its base's and is cast up or down as C++ single inheritance does, and the boxes, thunks and helpers each object needs | `rustc_codegen_ssa::meth`, the Itanium C++ ABI vtable |
| `codegen/class_numbers.py` | for a library class that is a number, as `Fraction`: the C over its methods by which a dict, a set, `sum`, `min`, `max` and a union hash, add and compare it | CPython `Objects/longobject.c` |
| `codegen/enums.py` | each enum's tables of names, texts and values, and the functions that print, look up, compare and hash its members; a `StrEnum` or `IntEnum` prints its value, and `mir/build.py` reads a member of an enum that is also a `str` or `int` through its value where one is expected | CPython `Lib/enum.py` |
| `codegen/intrinsics.py` | the C each intrinsic call becomes, as a template or a function of its argument types, and C literals | `rustc_codegen_ssa::mir::intrinsic` |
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
| `codegen/comparisons.py` | when two values of a type are equal and which one comes first: item by item, a number with a number of another type, and a class by its own `__eq__` and `__lt__` | CPython `Objects/object.c` `PyObject_RichCompare` |
| `codegen/text_parts.py` | the methods of `str`, `bytes` and files that give a list or a tuple of parts: `split`, `rsplit`, `splitlines`, `partition`, `rpartition` and `readlines` | CPython `Objects/stringlib/split.h`, `partition.h` |
| `codegen/folds.py` | `sum`, `min` and `max` of values taken one at a time, as from a generator, and the error text for no values | CPython `Python/bltinmodule.c` |
| `codegen/shown.py` | the C that prints a value as `str` and as `repr`, the same text as a `str` value or as the text of an error, and the fields of an object between parentheses | CPython `Objects/object.c` `PyObject_Str`, `PyObject_Repr` |
| `codegen/values.py` | the C that handles a value by its type: empty, declared, passed, copied and dropped, and the parts it holds, as the member a union has now and the entries still in a dict | `rustc_codegen_ssa::mir::operand` |
| `codegen/error_codes.py` | the number each exception class has in C, and the test that a raised exception is one of some classes | CPython `Python/errors.c` `PyErr_GivenExceptionMatches` |
| `codegen/c_definitions.py` | C definitions read as text: the prototype of one, and which ones the rest of the program reaches, so a helper nothing calls is left out | `rustc_monomorphize::collector` |
| `codegen/c_names.py` | the C name of each type, class and function of the program | `rustc_symbol_mangling` |
| `codegen/unicode.py` | Unicode property tables read from the running CPython, emitted before the C of `objects/unicode.h` that reads them | |
| `codegen/headers.py` | the C headers of `runtime/`, one per concern, read by name in the order they are emitted, those of a library named by the library itself; `Included`, which puts each `Header` a program needs in the C once, after the tables it reads, and gathers its link flags; `CProgram`, the C with those flags; and the `objects/list.h`, `objects/set.h` and `objects/sort.h` templates whose `//// name` sections are instantiated per element type with `$name` values; `server/url.h` (percent decoding, query strings, cookies, route patterns) and `server/http_request.h`, `server/proxy.h`, `server/http.h` and `server/stream.h` (the parser of a request, the scheme and client a trusted proxy forwards, as uvicorn's `ProxyHeadersMiddleware` reads them, the HTTP/1.1 server on the event loop, and the head, chunks and end of an answer sent while its coroutine runs, with the watch for the client that leaves) are emitted, in that order after the loop, for a program that serves requests, before `server/form.h`, `server/web.h` and `server/webstream.h` (the futures that send the head, a chunk and the end); `text/regex.h` (the backtracking matcher of a pattern's words for `re`, which moves to the second program of a pattern when it has taken more steps than the text has states, and a matcher that follows every path at once for pydantic's `pattern`), `text/re_module.h` (the scan of a string that the `re` prelude calls), `text/re_run_time.h` (a scan with a pattern compiled at run time), and `text/regex_parse.h` and `text/regex_build.h` (the parser and the compiler of a pattern text at run time, which make the words `libraries/re/regex_compile.py` makes and give CPython's messages and positions, within limits on nesting, length and size); `server/weburl.h` parses pydantic's URL types as the `url` crate and pydantic-core do (normalization, punycode hosts, IPv4 and IPv6, pydantic-core's messages) and is emitted after `json/models.h`, only for a program that names a URL type | CPython `Include/`, `Objects/`; Cython `Utility/` |

### `lowering/`

Desugaring of the syntax tree before names are resolved (`rustc_ast_lowering`).

| module | stage | modeled on |
|---|---|---|
| `lowering/keywords.py` | the arguments of a call bound to a function's parameters by `syntax/arguments.py`, with the checker's error for each mismatch, and calls of a function with `**kwargs: T`: the keywords no parameter takes as one `dict[str, T]` argument, a `**d` argument merged into it with CPython's `TypeError` for a name given twice, `f(*pair)` of a tuple of known length as its parts and `f(*xs)` of a list as `tuple(xs)` | CPython `PyEval_EvalCode` argument binding |
| `lowering/lower.py` | desugaring before names are resolved: the order the rewrites of this package run in, over a module, a class or a function, with the small ones: `d.setdefault(k, v)` into the entry `d[k]` that adds `v` first, `a = b = v` into one temporary stored into each target, `pow(a, b)` into `a ** b`, and `@classmethod` into `@staticmethod` | `rustc_ast_lowering` |
| `lowering/constructors.py` | the `__init__` of a class as a function that builds the object: each `self.x = v` a local of its own, the object made from them at each end or before the first statement that uses it whole, and the fields that have no written type | `rustc_ast_lowering` |
| `lowering/lowered.py` | what the rewrites of a program share: `Scope`, the names and rewriters each function is lowered with, and `Lowered`, the tables they leave for the checker | `rustc_ast_lowering` `LoweringContext` |
| `lowering/iterator_classes.py` | a class with `__next__`: an `__iter__` that returns `self` written as the generator that calls `__next__` until `StopIteration`, and the same generator as `__items__`, which `next(obj, default)` reads | `rustc_ast_lowering`, CPython `Objects/typeobject.c` `slot_tp_iternext` |
| `lowering/iter_calls.py` | `it = iter(xs)` as a nested generator over `xs`, `iter` taken off where a loop or `list` reads it, and `for x in iter(f, last)` as a `while` that calls `f` | `rustc_ast_lowering`, CPython `Objects/iterobject.c` |
| `lowering/map_calls.py` | a `map(f, xs)` or `filter(f, xs)` that a `for`, a comprehension or `list`, `sum` or `join` reads into the generator, loop or comprehension it means | `rustc_ast_lowering` |
| `lowering/iterables.py` | `list(x)`, `dict(x)`, `dict.fromkeys(xs, v)` and `yield from xs` into comprehensions and loops whose variables each record the code they stand for and whether it copies, hands out or reads the items, so the checker states a broken rule in the program's words, `(*xs, y)` into `tuple([*xs, y])` and `print(*xs)` into a `join` | `rustc_ast_lowering` |
| `lowering/async_loops.py` | each `async for` into a `while` that awaits `anext` and ends at `StopAsyncIteration`, dropping the iterator it made after the loop, and an async comprehension that is the whole value of an assignment, `return` or statement into that loop adding to a collection | `rustc_ast_lowering` |
| `lowering/builtin_lowering.py` | `format(x, spec)` into the f-string it means, the typed C functions that read a spec while the program runs, `ascii(x)` into a native call over `repr(x)`, `min` and `max` of three or more values into calls of two, and a set operation or comparison of `d.keys()` views into the same operation on `set(d)` | `rustc_ast_lowering` |
| `lowering/choices.py` | `a or b` outside a condition into `a if a else b`, with `a` kept in a temporary unless reading it twice is free and runs no code of the program | `rustc_ast_lowering` |
| `lowering/class_attributes.py` | each constant of a class body written as a `@property` that returns its value, before subclasses copy their base's methods, and each `Cls.NAME` read and each `self.NAME` read in `__init__` replaced by that value | `rustc_ast_lowering`, mypy `ClassVar` |
| `lowering/closures.py` | each nested `def` and lambda lifted into a function of its own that takes the variables it reads from the functions around it as its first parameters, its calls passing them and its other uses made into function values, as lambda lifting does, with the scopes of `syntax/scopes.py` | `rustc_ast_lowering` closures, Johnsson's lambda lifting |
| `lowering/contexts.py` | each `with` into the entry, a `try` that runs the exit on the exception path and a copy of the exit on every `return`, `break` and `continue` out of the body; the `__enter__` and `__exit__` of a class and each `@contextmanager` generator as plain functions; each `@asynccontextmanager` function written into the `async with` that enters it, around its body, and `aclosing(x)` as an `aclose` on exit | `rustc_mir_build::builder::scope` exit scopes, CPython `with` |
| `lowering/declared.py` | `x: T` without a value: the annotation moves to the first assignment of `x` that follows, so the borrow checker finds the paths that leave `x` unassigned | `rustc_ast_lowering` |
| `lowering/file_lowering.py` | `sys.stdin`, `sys.stdout`, `sys.stderr` and the `buffer` of each as hidden locals, `print(..., file=f)` and `f.writelines(xs)` as calls of `write`, and `for line in f` as a loop of `readline` | `rustc_ast_lowering` |
| `lowering/inherit.py` | each subclass given copies of its base's fields and methods, with the type arguments of a generic base in place of its type variables, each method compiled again for the subclass, `super().m()` turned into a hidden copy of the base's `m` and `super().__init__(...)` into the base's object unpacked into the subclass's fields | Rust's default trait methods, compiled for each implementing type; C++ class templates, whose member functions are instantiated only when used |
| `lowering/dataclass_init.py` | the `__init__` of a `@dataclass` that has a keyword-only field, a `default_factory` or a `__post_init__`, written from the fields, as the generated `__init__` of CPython's `dataclasses` | CPython `Lib/dataclasses.py` `_init_fn` |
| `lowering/key_arguments.py` | the `key=` of `sorted`, `min`, `max` and `list.sort` as a list comprehension of keys, a method such as `key=self.size` or `key=str.lower` as its call, and `key=d.get` over `d` as `d[k]` | `rustc_ast_lowering` |
| `lowering/patterns.py` | each `match` into an `if`/`elif` chain whose tests compare the subject or call `isinstance` and whose captures are assignments | `rustc_mir_build::builder::matches` |
| `lowering/stores.py` | `d[item.id] = item` with its key read first, and each statement that stores a name, `d[k] = item`, `self.last = item` or `xs.append(item)`, recorded with the place it stores into, so the error for a later use of the name writes the line that reads it back | `rustc_ast_lowering` |
| `lowering/templates.py` | each `str.format` and `str.format_map` call and `%` with a literal template rewritten into the f-string it means, its fields, and those inside a format spec, matched to its arguments or to the keys of one dict with CPython's messages, and a `*` width or precision as a field of the spec | CPython `Objects/stringlib/unicode_format.h`, `PyUnicode_Format` |
| `lowering/unpacking.py` | `a, *rest = xs` into one assignment per target, after a test that `xs` holds enough items, and `Reads`, which tells the rewrites here, in `lowering/choices.py`, `lowering/iterables.py`, `lowering/map_calls.py` and `lowering/stores.py` whether an expression may be written twice: not when it calls, reads a property or uses an operator that a class of the program defines as a method; and `JoinedLoops`, which reads `enumerate(zip(a, b))` and a `zip` of a `zip` as one loop over all their parts | `rustc_ast_lowering` destructuring assignment |
| `lowering/updates.py` | before inheritance: `__iadd__` and the other in-place operators of a class checked to return `self` at every end and written as methods that return nothing, with the mark that gives Python the object back | `rustc_ast_lowering`, Rust `AddAssign` |
| `lowering/walks.py` | a parameter that a function rebinds to a field or element of itself, as `node = node.after` while walking a structure, read through a local that borrows it, as `cur = node` first would, or for an `Any` through a copy that raises when it is changed in place | `rustc_ast_lowering` |

### `mir/`

MIR, its construction, the borrow checker and the passes over it (`rustc_mir_build`, `rustc_borrowck`, `rustc_mir_dataflow`, `rustc_mir_transform`).

| module | stage | modeled on |
|---|---|---|
| `mir/borrowck.py` | the borrow checker: walks each body with what `mir/moves.py` and `mir/reaching_loans.py` found at each point, and reports a use of a value that is moved or not assigned, a move out of a borrow, a change through a read-only borrow and an access that conflicts with a loan; the drop of an iterator whose generator has a `finally` or a `with` to run counts as a use of what it borrows, and a call that can enter an owned closure again is refused while a variable the closure captured and changes is borrowed | `rustc_borrowck/src/lib.rs`, its drop-liveness |
| `mir/reaching_loans.py` | which loans reach each point and which locals keep each of them: a forward dataflow where a local that takes a reference, an iterator or a lent result also keeps the loans behind it, and a loan ends when no live local keeps it | `rustc_borrowck/src/dataflow.rs` `Borrows` |
| `mir/moves.py` | which locals may be unassigned, moved or deleted at each point and which of their parts may be moved out: a forward dataflow that keeps the reason of each, with its note and fix, for the error at a later use | `rustc_mir_dataflow::impls` `MaybeUninitializedPlaces` |
| `mir/stoppers.py` | the borrow checker's errors that disappear when the calls of a `-> None` function that never returns end their path: the body is checked again with those calls cut, and the error gets the fix that annotates the function `-> NoReturn`; and the error for a function that can reach its end without a value | `rustc_borrowck` calls with `target: None` |
| `mir/module_changes.py` | the functions that change a module value, in place or through a local that borrows a part of it, without `global` in the function the program wrote, and the edit that declares every one a function leaves out in one line, `global A, B`; a value the program does not name itself, as a library's table, needs none | `rustc_borrowck` `static mut` checks |
| `mir/variants.py` | which optional, union, subclass and `Any` places may have changed since the program tested them: a forward dataflow that a test or an assignment of a known value clears and that a call, a drop, an `await` or a `yield` that may store another value sets, and the error for a use of the tested value after that | `rustc_borrowck` match guards |
| `mir/late_reads.py` | a variable that a nested generator or coroutine captured by value and that is given another value while the iterator, the coroutine or its task is still used, where CPython would read the new one: a forward dataflow over the iterators and tasks that keep such a value | `rustc_borrowck` loans |
| `mir/build.py` | typed AST → MIR: the locals a function starts with, its body from the first check to the last drop, `if`, `assert`, `return`, `yield` and expression statements, the two tables from each kind of statement and expression to its function, and the `Entries` that the modules below reach them by | `rustc_mir_build` |
| `mir/build_exprs.py` | the value of each kind of expression written into a place: constants, names, attributes, subscripts and slices, operators, comparisons, `and`, `or` and `if` expressions, and the name of a type | `rustc_mir_build::builder::expr::into` |
| `mir/build_assign.py` | assignments, swaps, `old, x.f = x.f, new`, which moves the old value out, tuple targets, `del` and augmented assignments | `rustc_mir_build::builder::expr::stmt` |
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
| `mir/check_bodies.py` | runs the borrow checker and the variant checker on each body, once over the program: `mir/changing.py` finds before it which lent values are changed, and the summaries are the same after it; where a borrow of an immutable value is in the way of a change, `mir/sharing.py` makes that variable a copy, and where a name must stand for a stored value or one still in use, `mir/pointers.py` makes it a pointer, and the body is checked with it | `rustc_borrowck::do_mir_borrowck` |
| `mir/changing.py` | a value a function lends that its caller changes: the arguments it may come from, and what those borrow from, borrowed to change it too, so the error for one that is read-only names it at the call | `rustc_hir_typeck` `convert_place_derefs_to_mutable` |
| `mir/rewrite.py` | a statement or terminator with some of its places or moves replaced: a local read through a pointer, renamed, or a move of another owner | `rustc_middle::mir::visit::MutVisitor` |
| `mir/pointers.py` | a local that is given a stored place, or a value whose first name is used again, as a pointer to that place; a new value it is also given lives in a hidden owner, and a move out of the name takes the value from its owner where a forward dataflow knows which one that is | rustc `ReferencePropagation` |
| `mir/sharing.py` | a local that only takes copies of stored immutable values, as `name = person.name` or a loop over texts does, reads them in place through a reference, so no text is copied while nothing changes it | rustc `ReferencePropagation` |
| `mir/copies.py` | a move of an immutable value that is borrowed, a field or element, or used again becomes a copy | Mojo implicit copies, moved on last use |
| `mir/drops.py` | each drop elaborated by what is initialized there: kept, removed, opened into fields or guarded by a flag; each edge into a cleanup block, an unwind or the end of a named handler that raised, pointed into a shared drop chain | `rustc_mir_transform::elaborate_drops`, `rustc_mir_build::builder::scope::DropTree` |
| `mir/summaries.py` | one summary of each function, for the facts that no signature states: which module values it reads and changes and which fields and module values it gives another value, through every call it makes, the functions its function values carry, the `__del__` its drops run and the `__str__` its f-strings run; which functions run as tasks, which generators run code when closed, which parameters are variables an owned closure captured, and whether another task can change a borrowed place while an `await` waits. The borrow checker only rejects with it | the summaries of Facebook Infer |
| `mir/chains.py` | the calls that lead from a statement to the function that changes a value, as notes of the error that a summary caused | `rustc_borrowck::diagnostics::explain_borrow` |
| `mir/lending.py` | where a lent result may come from: by the signature, every parameter and module value that can hold its type; by the body, the module value it is a part of, which needs `global` when a caller changes the result; and which locals of a body lead to its result | `rustc_borrowck` `universal_regions`, Rust lifetime elision |
| `mir/ranges.py` | deletes each `assert` of the MIR that a forward dataflow analysis proves: an `int` operation that cannot overflow, a divisor that is not zero, a list index that is in range because of a loop bound, a condition or an earlier check of the same index; a fact about `len(xs)` ends at anything that may change the list, and no fact is kept about a list that is a module value | rustc `ConstProp`, LLVM `CorrelatedValuePropagation` |
| `mir/bounds.py` | the facts `mir/ranges.py` keeps: sparse difference constraints `x - y <= c` over `int` locals, the `len` of a list and zero, searched for the tightest bound, eliminated when a variable changes, joined and widened at loop headers | Miné's octagon and difference-bound domains |
| `mir/dataflow.py` | forward and backward worklist solver, and liveness | `rustc_mir_dataflow` |
| `mir/conflicts.py` | the kinds of access the borrow checker tells apart, the message of each conflict with a borrow that is still used, and the edit for each: a key kept in a variable before its container is borrowed, a copy of an argument, a name read again after the statement in its way, or a field given its new value as its old one is taken out | `rustc_borrowck::diagnostics::conflict_errors` |
| `mir/origins.py` | whether a function that returns a part of a stored value may also return a new one: a walk back from its `return`s over the assignments that reach them, which picks between the fix `borrow[...]` and a copy | `rustc_mir_dataflow` reaching definitions |
| `mir/loans.py` | a loan and which places overlap it, which places each reference, iterator and closure may borrow from, and the order that drops an iterator before what it borrows | `rustc_borrowck::borrow_set`, `rustc_borrowck::places_conflict` |
| `mir/body.py` | places, operands, rvalues, statements, terminators, and what each reads, writes and moves | `rustc_middle::mir` |

### `resolve/`

Names, constants and the files of a program (`rustc_resolve`, `rustc_const_eval`, `ty_module_resolver`).

| module | stage | modeled on |
|---|---|---|
| `resolve/constant_arguments.py` | before the stages of the libraries that read a call at compile time: a module constant named in a call that a library's `literal_calls` picks, as `Field`, `Query` or `conint`, or as the default of a parameter or a class field, and operators over such constants, written as its value by `resolve/consteval.py`, so those stages read literals only; only for a program that imports a library with `literal_calls` | `rustc_const_eval` |
| `resolve/consteval.py` | module constants and default values, evaluated once at compile time | `rustc_const_eval` |
| `resolve/project.py` | the files of a program joined into one module before the front end reads it: each import of a project file read in CPython's import order, each file once, with the imports of other modules hoisted to the top, and a missing file, an import cycle that CPython breaks with `ImportError`, a name used in a file that does not define it and a type-only import used at run time rejected; `Project` holds the source and gives each run of the front end its joined tree | CPython `importlib` `_find_and_load`, rustc's module tree before name resolution |
| `resolve/decided.py` | the branches whose answer is known when a file is compiled, as each file is read: an `if` over `sys.version_info`, `sys.platform`, `sys.implementation.name`, `os.name` or a constant set from them keeps the branch that runs, a `try` that only imports keeps the imports typethon has or the body of its `except ImportError`, and the `else` of `if TYPE_CHECKING:` stands in its place | mypy `reachability.py` |
| `resolve/project_rename.py` | the walk over each file's statements that replaces a name imported from another file, and `mod.name` of an imported module, with the name of the definition, and gives a definition whose name another file also uses a name no source text uses, with the names each function, class and comprehension binds read from `syntax/scopes.py`; in the entry file, or a program of one file, a function, class or value named like a builtin gets such a name too, unless the name is a type or an exception, or the module reads it before the definition | `rustc_resolve` |
| `resolve/resolve.py` | which variable each name refers to: one walk over a stack of comprehension, handler, loop and branch scopes; a name used only inside one `if`, assigned first in each branch, is a variable of its own in each; a name of a tuple target that nothing reads, or that the same target stores again, as `_` in `for _, _, x in rows`, is one of its own at each place | `rustc_resolve` |

### `expand/`

Decorators and library forms expanded before validation (`rustc_expand`), and the libraries written in typethon added to the program (`rustc_builtin_macros`).

| module | stage | modeled on |
|---|---|---|
| `expand/library_definitions.py` | the libraries written in typethon added to the program: each `from itertools import chain` or `import itertools` is replaced by copies of the definitions the program names and those they use, renamed so none meets the program's names, with every position before line one so no message points into them | rustc's `std` crate, whose items a program reaches by `use` and which compiles with it |
| `expand/library_uses.py` | each use of a library name in the program written as the name of its definition: a call picks the definition for its arguments by the `overloads` of the library's record, and what the library's `Forms` make of a call, an annotation or a decorated function is written in its place; and `Names`, the name each definition gets | `rustc_builtin_macros` |
| `expand/library_imports.py` | which names of the program an import of a library written in typethon binds, and the errors for a name the library lacks and for one the program defines again | `rustc_resolve::imports` |
| `expand/library_source.py` | the `definitions.py` of a library read once: its imports, its definitions by name, the names a program may import, and the values it takes from the running CPython | `rustc_metadata::creader` |
| `expand/decorators.py` | before everything else: each decorator written in the program applied at compile time, the wrapper copied once per decorated function with `*args: P.args, **kwargs: P.kwargs` written as the function's own parameters and `func(*args, **kwargs)` as a direct call of the original, which is kept under a name of its own; a decorator's arguments, `nonlocal` variables and `func.__name__` become values written in place, `@functools.wraps(func)` and `ParamSpec` leave no trace, and a decorator that is only used this way is removed | C++ template instantiation, Rust `macro_rules!` expansion |
| `expand/enum_lower.py` | before the web stages: each method, `@property`, `@staticmethod` and `@classmethod` of an enum lifted into a function `Enum__name` after the class, `Enum.NAME = OTHER` aliases, the values of an enum with tuple, float or `__init__` values as one function per field that picks the member's constant, `len(Enum)`, `Enum["NAME"]` and `m in Enum` as constants and calls; a member stays a small integer | CPython `Lib/enum.py`, `rustc_ast_lowering` |
| `expand/flag_lower.py` | before the web stages: each `class P(Flag)` into a plain class that holds the int `value`, checks it as `Flag`'s default `STRICT` boundary does, has `|`, `&`, `^`, `~`, `in`, truth, `==`, iteration, `name`, `str` and `repr` as methods, each `P.NAME` read as `P(value)` and a loop over `P` as a list | CPython `Lib/enum.py` `Flag` |
| `expand/module_names.py` | before everything else: `import uuid`, `import typing as t` and `from datetime import datetime as dt` read as the names later stages know: each `uuid.uuid4` and `dt` in the program becomes the name `uuid4` or `datetime`, imported by `from`, and a name the program also defines is refused; `from time import sleep` of a library called through its module becomes `time.sleep`, and `import a, b` one import each | CPython `Python/compile.c` `compiler_from_import` |
| `expand/type_aliases.py` | after `expand/module_names.py`: a type alias of the module, `Kind = Literal["a", "b"]` or `Ids: TypeAlias = list[int]`, written out in each annotation that names it, so the library stages read the type itself; an alias of an `Annotated` stays, as its metadata belongs to a library; then a second name of a class, an exception or a tuple of them, `error = ParseError`, read as what it names wherever it is used | `rustc_hir_analysis` type alias expansion |
| `expand/typed_dicts.py` | before `collect_web`: each `class M(TypedDict)` into a `@dataclass(kw_only=True)` class with one field per key, a `NotRequired` key as `T | None`, a hidden `ttd_order` that holds which keys are present in the order they were set, and the methods that print, compare, count, iterate, read, set and remove them as a dict does; each site `Modes.keyed` names rewritten into a field, a call of one of those methods or a call of the class, and an `update` whose values are not free to work out late into a call of a method made for its keys | mypy `typeddict.py`, CPython `dict` |
| `expand/unused.py` | last of the stages before validation: the functions, classes and methods that a library added and nothing names, found by following names from the program's code, taken out, so no later stage works on them; `Expansion.called` holds the names that only the checker or the C of a library uses, and `Library.variants` the ones an argument picks | rustc's collection of mono items, `gcc -ffunction-sections` with `--gc-sections` |

### `validate/`

The shape of modules, classes and signatures (`rustc_ast_passes`).

| module | stage | modeled on |
|---|---|---|
| `validate/function_rules.py` | after `syntax.validate`: which functions may leave out the return annotation (`main` and `__init__` are given `-> None`, an extension module, a generator, a decorated, abstract or generic function keep the demand), and the `global NAME` statements of a function: checked, taken out and recorded for `resolve/resolve.py` | TypeScript return type inference, CPython `symtable` |
| `validate/syntax.py` | the order a module is validated in, which statements may stand at the top level and what each declares | CPython `Python/ast.c` |
| `validate/class_kinds.py` | what a top-level class is: an enum, an exception, a named tuple, a plain or a generic class, and the base it may have | CPython `Python/ast.c` |
| `validate/type_names.py` | the names a module gives to types: aliases, `NewType` and `TypeVar`, which functions are generic, and the protocols bound to type variables | `rustc_hir_analysis::collect` |
| `validate/constant_shape.py` | the values a constant of a module or a class may have, and which assignment builds a value when the module loads | `rustc_const_eval` |
| `validate/annotation_names.py` | the annotations of a module: the names of `typing` and `contextlib` that need an import, and a class named before its definition without `from __future__ import annotations` | CPython `Python/future.c` |
| `validate/raised_names.py` | the exception classes an `except` and a `raise` name | CPython `Python/ast.c` |
| `validate/library_constants.py` | each constant of a library's module, as `math.pi` or `sys.maxsize`, written as its value | `rustc_const_eval` |
| `validate/builtin_names.py` | the builtin names a program may use, and the error for a name that is not defined | CPython `Python/bltinmodule.c` |
| `validate/module.py` | `Module`, what validation read from the tree: its classes, functions, constants and values by name, and `settle`, which takes the failed items and the items that use them out of each of those tables | `rustc_resolve` module data, `rustc_errors` poisoned types (`ty::Error`) |
| `validate/generator_types.py` | the return annotation of a generator: `Generator[T]` and `AsyncGenerator[T]` read as `Iterator[T]` and `AsyncIterator[T]`, and the error with its fix for one annotated otherwise | CPython `Python/symtable.c` `ste_generator` |
| `validate/entry_guard.py` | the shape of the `if __name__ == "__main__"` guard: `main()` or `asyncio.run(main())`, once, at the end | |
| `validate/exception_classes.py` | an exception class with fields into a class whose objects a `raise` throws, with the text CPython keeps in `args` computed where the object is made, and in an extension module also the `repr` of `args`, from which Python gets the tuple | CPython `BaseException_new` |
| `validate/imports.py` | the modules and names a program may import, what to write for one typethon lacks, and the edit that moves an import out of a function to the top of the file | |
| `validate/markers.py` | the markers a class and its methods carry that only the checker of the source reads: `ABC`, `Protocol`, `@abstractmethod`, `@override` and `@name.setter` are erased, the abstract methods each class leaves are counted for the error at a call that builds it, a protocol becomes a type variable bound to it on each parameter that names it, and a setter becomes a method of its own | `abc`, `typing.Protocol`, mypy's protocol check |
| `validate/module_values.py` | module-level lists, dicts, sets and objects: which top-level assignments build a value when the module loads, `A, B = 1, 2` and `A = B = 0` as one assignment per name, the order they and what they call must be defined in, and the function that builds them all once before `main()`, whose locals become the static values every other function borrows read-only | CPython module execution; Rust `static` with a `LazyLock` |
| `validate/shared_attributes.py` | before `validate/syntax.py`: a class constant that code assigns through its class, `Counter.count += 1` or `cls.count += 1`, and one of a plain class whose value is computed, as `token = re.compile(...)` or `names = {}`, into a module value `Counter__count` the assigning function declares `global`, which the constant's property returns, or lends where the value is computed | CPython class attribute lookup |
| `validate/class_defaults.py` | in `validate/shared_attributes.py`, before those: a value in a class body that a method sets on `self`, refused with the edit that sets it in `__init__` | rustc's error for a field given a value in a `struct` |
| `validate/method_aliases.py` | in `validate/shared_attributes.py`: a second name of a method in its class body, `__repr__ = __str__`, as a copy of the method under that name, so a subclass that overrides one keeps the other | CPython class namespaces |
| `validate/exports.py` | `__all__`: its names read once, each checked to be bound by the file itself, as an imported module is, in a program that runs and to be one Python can take from an extension module, and the edit that takes a name out | CPython `import *` |
| `validate/class_shape.py` | class, enum, named tuple and exception shape: the fields, methods and decorators a class body may hold | CPython `Python/ast.c` |
| `validate/dataclass_shape.py` | the options of `@dataclass(...)`, each `field(...)` and the expression a `default_factory` makes | CPython `Lib/dataclasses.py` |
| `validate/special_methods.py` | what to write in place of each special method typethon does not have, the edit that deletes a `__ne__` that only negates `==`, and the three parameters of `__exit__` | CPython data model |
| `validate/spellings.py` | first of the package: forms with the same meaning written one way, so the later stages know one of them: `x.__class__` as `type(x)`, `super(C, self)` and, in a program without multiple inheritance, `Base.m(self)` as `super().m()`, and `-1` as one constant | `rustc_ast_lowering` |
| `validate/nested_classes.py` | before `validate/syntax.py`: each class or enum written in a class body moved before its outer class under its own name, and `Outer.Inner` read as `Inner` | CPython class namespaces |

### `middle/`

The typed program and the types and tables every later stage reads (`rustc_middle`).

| module | stage | modeled on |
|---|---|---|
| `middle/conversions.py` | builtin conversions such as `int`, `round` and `divmod`: the types each takes, the type it gives and the C that computes it, and `str` methods by name, read by the checker and the emitter | |
| `middle/contracts.py` | the fix that writes a contract into a signature: `inout[...]` or `own[...]` on a parameter its function changes or keeps, in every class that has the method, `borrow[...]` around a result that is a part of a parameter, and the type of a parameter, a result or a module table written without one | `rustc_borrowck::diagnostics::mutability_errors`, `rustc_hir_analysis` placeholder types |
| `middle/library.py` | what a library gives the compiler, as data: its typed C functions, the calls whose C it writes from their types, the functions, methods and types it adds, the distinct types it declares over a builtin type (`Distinct`), the names a program imports from it and how the program's uses of them are written alike, the constants, the rewrite of a function that uses it, the C headers it brings, in the order they are emitted, each a `Header` with the headers it needs, its link flags and the C that comes before it, the ones each of its types needs (`type_headers`), and the C its programs start with, the exceptions it adds and where they stand in the table (`Errors`), which classes of its source are handles shared freely or lend what they were given (`ClassRules`) and the types only its own source names; the `Stage`s it runs before validation, each in a `Phase`, over the `Expansion` they share, what it does after type checking, whether a program is one it serves, the modules whose imports its stages take out, the calls whose constants are written out (`LiteralCalls`) and what it adds to another library; for a module written in typethon, the file that holds its definitions, which definition a call picks for its arguments, the names that work in one form only and its `Forms`, which rewrite the program's calls, annotations and decorated functions through `Rewriting`; `Site`, what such a check may ask the checker; and `Libraries`, the table the driver hands to the checker and the emitter | mypy `plugin.py`, mypyc `irbuild/specialize.py` |
| `middle/natives.py` | typed C functions the compiler's own typethon source calls by name, with the types each takes and gives and the headers it needs, the indenting of its lines, and the parsing of that source into nodes placed at the code it stands for | `rustc_codegen_ssa::mir::intrinsic` |
| `middle/special.py` | the special methods a class may define, their parameter counts and result types, and which classes show, compare and order by a method of their own, read by the checker, the builder and the emitter | CPython data model |
| `middle/program.py` | the typed program: functions, classes and side tables, with the bindings `resolve/resolve.py` and the keys `lowering/lower.py` fill | `rustc_middle::ty` |
| `middle/format_spec.py` | f-string format specs written out in the code, parsed once for checking and emitting; `runtime/objects/format_spec.h` parses the others while the program runs | CPython `Python/formatter_unicode.c` |
| `middle/version.py` | the version of the running CPython as one number | |
| `middle/typed_keys.py` | the keys of a TypedDict and the names of the methods `expand/typed_dicts.py` writes for them | |
| `middle/types.py` | type model and the exception hierarchy; `LitT` and `NewT` are `Prim`s that compare equal to their base, so every stage below the checker sees `str` or `int`, `NeverT`, the result of a function that never returns, compares equal to `None` in the same way, and `refined_slot` is where the checker keeps the values and the distinct type; an `OpaqueT` is a type a library declares, whose `OpaqueRules` give its operators, comparisons, conversions, attributes, format spec, JSON, the base types a value stands for and the class of Python it crosses as (`PythonTwin`) as data; a `ClassT` carries the `ClassRules` its library gave it and a `CoroT` the C future it is, and `Exceptions` joins the exceptions of the language and the libraries with those of the program | TypeScript literal types, mypy `NewType` |

### `syntax/`

Helpers over the syntax tree (`rustc_ast`).

| module | stage | modeled on |
|---|---|---|
| `syntax/walk.py` | `walk`, `children`, `copied`, `Visitor` and `Transformer`: `ast.walk`, `ast.iter_child_nodes`, `copy.deepcopy`, `ast.NodeVisitor` and `ast.NodeTransformer` with the fields that hold nodes and the method of each node class looked up once per class; the nodes of a function without those of the functions inside it, and the parent of each node; `Written`, the mark of a node that stands for code of the program, which a copy shares | CPython `Lib/ast.py` |
| `syntax/scope_renames.py` | every use of a parameter or local in the written source, with the nested functions and comprehensions that read it and the calls that pass it by keyword, under a new name; it tells whether each such call was found | `rustc_resolve` ribs |
| `syntax/method_names.py` | the edit for a method kept in a variable that is only called, as `push = out.append` or `find = re.compile(p).match`: the method written at each call | clippy `redundant_closure`, the other way round |
| `syntax/unconditional.py` | whether a statement of the written source always reads a name or a field, not only on one side of an `and` or in a lambda, and the line `assert x is not None` to put before it | clippy `option_unwrap_used`, the other way round |
| `syntax/branches.py` | an `if` or `elif` of the written source whose test has one answer, replaced by the branch that runs, and a statement taken out of its block | clippy `needless_bool` |
| `syntax/rebinding.py` | which uses of a name in the written source read the value one assignment, `for` or `with` gives it, found in the source text because lowering has changed the tree, with the f-strings that hold it rewritten and compared as trees; no answer where a loop, a branch, a nested function or `global` reads both values; and a new name that neither the function, the module nor `builtins` has | `rustc_resolve` ribs |
| `syntax/scopes.py` | which names a function, lambda, class or comprehension binds and how (parameter, assignment, `:=` in a comprehension, `del`, handler, `match` capture, definition, loop target), as a table of scopes built in one walk; which scope a name read in one refers to; and the visitors that rename or hide names by scope | CPython `Python/symtable.c` |
| `syntax/contracts.py` | the contract written in an annotation, `inout[T]` or `own[T]` of a parameter and `borrow[T]` of a result, and the type inside it; the only reader of a written contract, which takes `borrow` off each result before the other stages read it | `rustc_ast::ast::BindingMode` |
| `syntax/annotation_parts.py` | the parts of a written annotation: the name a subscript is of, the type and the metadata inside `Annotated[...]`, which only this module unwraps, the members of a union and their source text in the order written, the type inside a quoted annotation, and the type arguments and type variables of a generic one | `rustc_ast::util` |
| `syntax/import_forms.py` | `from re import compile as rx` and `import re as regex` written as `re.compile` and `re` in every scope that does not define the name again, with a mark on each `re` it writes that keeps it apart from a variable of that name, and before that a mark on each name of the program that is spelled as a module it did not import whole, so `reads_module` tells a library which `random` is the module; over the table of `syntax/imports.py` | CPython `Python/compile.c` `compiler_from_import` |
| `syntax/imports.py` | the import table: each imported name with the name it binds, the module and member it stands for and its statement, the removal of names from their statements, and whether a module or a name is imported | `rustc_resolve::imports` |
| `syntax/substitution.py` | names replaced by the expressions they stand for, as the parameter of a `map` lambda, a decorator's variables, the `cls` of a class method, a capture in a `match` guard and a name of a nested comprehension target are, except where a comprehension, lambda or nested function binds the name again | `rustc_resolve` ribs |
| `syntax/compile_time.py` | an expression of literals, `str` methods and builtins evaluated when the program is compiled, for `generate_unique_id_function` and the default a `PlainSerializer` writes in a schema | `rustc_const_eval` |
| `syntax/arguments.py` | the parameters a function declares, with their defaults, and the one binder of a call: `bind` gives each parameter its argument, with what is left for `*args` and `**kwargs`, or says what does not fit (too many, missing, unknown name, given twice, a `**` nothing takes), and each caller words its own error; and a default written in place of each argument left out | CPython `Python/ceval.c` `initialize_locals` |
| `syntax/comprehensions.py` | the parts of a comprehension a stage writes: a loop that binds one name to each item, and a pair of names to bind | `rustc_ast::util` |
| `syntax/new_nodes.py` | the nodes the compiler writes, each placed at the code it stands for: a name read or stored, a call, an attribute, an assignment, a display of constants, an f-string and an import | `rustc_expand::build` |
| `syntax/flow.py` | whether control passes the end of a block, the loops that never end, the first `return` of a function, and the `yield`s that stand in a `try` with handlers | `rustc_passes::liveness` |
| `syntax/statements.py` | what a statement is and does: the names, places and value of an assignment, the call it makes, the item it yields, the classes a handler catches and the docstring of a body; the line of a module where new statements go; and a rewrite applied to each statement of a block | `rustc_ast::util` |
| `syntax/names.py` | the names a tree reads and stores, the attributes it names, the words in a text, and a name that is not taken yet | `rustc_ast::util` |
| `syntax/declarations.py` | the functions and classes a tree declares, by name and by decorator, and the annotated fields of a class | `rustc_ast::util` |
| `syntax/calls.py` | what a call calls, by name or by method, and the arguments it is given, by position and by keyword | `rustc_ast::util` |
| `syntax/expressions.py` | what one expression is, read from its shape alone: a literal and its value, a display and its items, a dotted name, an access path, a test, the branches of an `if` expression, and whether two expressions are the same | `rustc_ast::util` |
| `syntax/astutil.py` | where a node stands and the code it stands for: `placed` puts a node the compiler made at the code it replaces, `source_text` prints that code and `tree_text` the node itself; the order of nodes in the source; and the marks a node carries, as that of a coroutine. It is the only module that calls `ast.copy_location` and `ast.unparse` | `rustc_span` |

### `diagnostics/`

Errors, their codes and the explanation of each (`rustc_errors`, `rustc_error_codes`).

| module | stage | modeled on |
|---|---|---|
| `diagnostics/errors.py` | `CompileError` and its diagnostics: code, span, notes and fix, printed as text or JSON | `rustc_errors` |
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
   exception hierarchy in `middle/types.py`; `syntax/` holds the helpers over the syntax tree every stage reads. Rejections are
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
   `mir/dataflow.py`) and rejects use after a move, changes through a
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
   transform does; closing it jumps to that `yield`'s unwind edge with `GeneratorExit` raised, which no handler
   catches, so the drop tree drops what is initialized there, as CPython's `gen_close` does.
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
   methods, arithmetic, builtins, substring search, float formatting, `bytes` and files, then `core/extension_errors.h` and `core/extension.h` for extension modules
   and `objects/unicode.h` for the Unicode tables. `aio/tasks.h`, `aio/pool.h` and `aio/loop.h`, the single-threaded event loop, and
   `aio/coroutines.h`, the coroutines that run on it, are emitted only for a program with an `async def`: tasks, a first-in first-out ready queue, timers in a binary heap, `kqueue` or `epoll`
   readiness, SIGINT and SIGTERM through a self-pipe and a small thread pool for blocking calls, as asyncio's
   `_run_once` orders them. `aio/streams.h`, `aio/listen.h`, `aio/signals.h` and `aio/children.h` follow only where the generated C calls them. `objects/list.h`, `objects/set.h` and `objects/sort.h` hold the per-type list, set and sorting functions as C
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
   does not declare free-threading support, and a panic is taken out of the runtime before any Python code runs, so
   a call made from `sys.stdout.write` or from another thread never sees another call's panic.
7. `codegen/stub.py` writes `NAME.pyi` next to the module, as mypy's `stubgen` does: each public function and class with
   the types Python passes, without `inout` and `own`, so a type checker such as mypy, pyright or ty checks the caller.
8. A module with a FastAPI `app` becomes a server. `libraries/fastapi/collect.py` takes the app, its routers and decorators out of the module,
   and the other stages of `libraries/fastapi/` write ordinary typethon functions in their place before the module is validated: one
   per route, a copy of its handler, and the classes of `libraries/fastapi/prelude.py`. So the checker, the borrow checker and the drops
   treat a handler as any other `async def`. `libraries/fastapi/answers.py` gives each `$native_web_...` call its C, `runtime/server/web.h` holds the state of
   one request and `runtime/server/form.h` reads forms, and `server/http.h` runs each request's coroutine inside its connection's task. The answer of a route with a dependency that ends after it is sent before that end, and when the coroutine then waits, the socket moves to a new connection, so the client's next request does not wait for it. A `return StreamingResponse(...)` in a route function is not collected: `libraries/fastapi/stream.py` writes it into the handler as `await` of the head, of each chunk and of the end, so the connection sends each chunk as the generator makes it, and `server/stream.h` reads the socket meanwhile, so a client that leaves cancels the coroutine at its next `await` as Starlette's task group does. A route that yields is written the same way by `libraries/fastapi/generators.py`; for server-sent events `server/stream.h` also sends the keep-alive comment `: ping` after `ping_every` without a chunk, a timer on the connection's task that `runtime/server/sse.h` arms. A `StreamingResponse` anywhere else, or in a program with middleware, is still collected before it is sent.
9. `backend.py` is a PEP 517 build backend, as maturin is for PyO3: it compiles the files `[tool.typethon] modules`
   lists and packs them with the rest of their package into a wheel, or the sources into an sdist. `importer.py` builds the same
   files when Python imports them.
### `libraries/warnings/`

`warnings`.

| module | stage | modeled on |
|---|---|---|
| `libraries/warnings/library.py` | the stage, and the classes of its source that are shared freely | |
| `libraries/warnings/forms.py` | before the library is added: each `warnings.warn` with its category made and its file, line, source line and module written out, each filter as a function that tests a warning, `catch_warnings(action=...)` as its filter, and `w.category` of a record read from its message | CPython `Lib/warnings.py`, `Python/_warnings.c` |
| `libraries/warnings/callers.py` | the functions that warn with `stacklevel=2`: each takes the place of its call as a hidden keyword that every call of it passes, and one whose callers cannot all be found is refused | Rust `#[track_caller]` |

Add to the phrase that lists what `middle/library.py` holds: "the function a program runs last (`runs_last`)".

### `libraries/zipfile/`

`zipfile`; its classes are typethon source in `libraries/zipfile/definitions.py`, over the zlib and file calls of `libraries/filesystem/library.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/zipfile/library.py` | what `zipfile` gives the compiler: the letters of code page 437 read from the running CPython, the error it shares with `zlib`, and the definition a call picks when it is given a `ZipInfo` in place of a name | CPython `Lib/zipfile/__init__.py` |
| `libraries/zipfile/definitions.py` | `ZipInfo`, `ZipExtFile`, `ZipFile` and the forms of them that a call picks | CPython `Lib/zipfile/__init__.py` |
| `libraries/zipfile/parts/definitions.py` | the exceptions, the numbers and names as the bytes of an archive, its dates and compression | CPython `Lib/zipfile/__init__.py` |
| `libraries/zipfile/forms.py` | before decorators are applied: `z.open(...)` of an archive as a function that makes a `ZipExtFile`, `ZipFile(buffer)` and `is_zipfile(buffer)` as the functions that read a buffer, and `with ZipFile(buffer, "w") as z` as a `try` whose `finally` writes the archive into the buffer | CPython `Lib/zipfile/__init__.py`, `rustc_ast_lowering` |

# Architecture

## Stages

`src/typethon/` holds one package per stage, as rustc keeps one crate per stage in `compiler/`, and a package imports only
the packages below it in this order:

| package | what it does | modeled on |
|---|---|---|
| `backend.py`, `importer.py`, `cli.py`, `serve.py`, `driver.py`, `items.py`, `cuts.py`, `manifest.py` | entry points and the driver that runs the stages | `rustc_driver`, `rustc_interface` |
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
| `cli.py` | command line | |
| `driver.py` | runs the stages, and the stages each library declares at the phase each names, once for a program, with one `Diagnostics` that collects each stage's errors and from which a stage takes the items that are left; only a program with a web app, whose routes, dependencies and state are written together into shared functions, starts again without the items that failed, and so does one where a stage raised instead of recording; calls the C compiler `CC` names with the link flags of the `CProgram` | `rustc_interface`, `rustc_errors::DiagCtxt`, setuptools |
| `cuts.py` | what is left of an item after an error inside it: a statement that failed, or that reads a name that was lost, binds its names to an unknown value, which the checker skips without an error; a function body or a class member that a stage gave up in the middle of is taken out, while its signature, the rest of the class and the callers stay | `rustc_errors` poisoned types (`ty::Error`), `rustc_ast` `ExprKind::Err` |
| `items.py` | the `Keeper` of `Diagnostics`: which top-level item each error belongs to, whether the item is lost or only a part of it that `cuts.py` takes out, which items need the names a lost item defined in their signature, and which statements of a tree are left without them, so `errors.settle(tree)` at the end of a stage takes them out there and the stages after it go on with the rest; an error inside an item already taken out is not reported | `rustc_errors` poisoned types (`ty::Error`), `rustc_resolve` error recovery |
| `importer.py` | the import hook: `install()` puts a finder first on `sys.meta_path`, whose loader builds a listed module, after the import system has let go of its global lock, into `~/.cache/typethon/modules`, in a folder named by its build key, and loads the extension from there | pyximport, `maturin_import_hook` |
| `manifest.py` | the modules `[tool.typethon] modules` of a `pyproject.toml` lists, read by `backend.py` and `importer.py`; the project files each is built from; and the build key, a hash of those files, the compiler's source, the interpreter and the C compiler. It imports no compiler stage, so an import that builds nothing stays quick | `setuptools_rust`, ccache |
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
| `WRITTEN` | the files are joined | tests taken out of a served program, `from pydantic import X as Y` read as `X` |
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
`string`, `statistics`, `textwrap`, `tempfile`, `shutil`, `calendar`, `fnmatch`, `glob`, `getpass`, `platform`, `zlib`, `stat` and `shlex`
need no more than that file, so their records stand in `libraries/registry.py`; the folders of the others are below.

| module | stage | modeled on |
|---|---|---|
| `libraries/registry.py` | the table of the libraries, with the record of each that is only its definitions | CPython `Modules/config.c.in` |
| `libraries/entries.py` | a table of module functions as data: the arguments, result, C and headers of each, and the one check and the one emitter that read such a table | CPython Argument Clinic |

### `libraries/ast/`

`ast.literal_eval`; its reader is typethon source in `libraries/ast/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/ast/library.py` | `ast.literal_eval(text)` as `json.loads` of the JSON text its definitions make of a Python literal, and `SyntaxError` as an exception of the program | CPython `Lib/ast.py` `literal_eval` |

After the `libraries/uuid/` section:

### `libraries/asyncio/`

The locks, queues, streams, processes and shared objects of `asyncio`.

| module | stage | modeled on |
|---|---|---|
| `libraries/asyncio/library.py` | what `asyncio` gives the compiler: its calls, the headers of the loop they need (`aio/sync.h`, `aio/streams.h`, `aio/listen.h`, `aio/signals.h` and `aio/children.h`), the classes that are handles, `asyncio.Task[T]` and `asyncio.run` | |
| `libraries/asyncio/calls.py` | `asyncio.sleep`, `create_task`, `gather` and `wait_for`: the arguments each takes and the future or task it gives, and the names of `asyncio` refused with what to write | `rustc_hir_typeck::callee` |
| `libraries/asyncio/queue.py` | `sync_push` and `sync_pop`: their types, and the C of one pair for each item type of a queue: move the item into the block's ring buffer, with the drop of its type for the items left at the end, and out again | |
| `libraries/asyncio/sync.py` | `asyncio.Lock`, `Event`, `Condition`, `Semaphore`, `BoundedSemaphore`, `Queue`, `QueueFull`, `QueueEmpty` and `timeout` before the web stages: each name written as the class of the prelude it stands for, with the forms of `stream_forms.py` and `loop_forms.py`, `asyncio.timeout(s)` as `AsyncioTimeout(float(s))`, `gather(*[f(x) for x in xs])` as a `gather` of `create_task(f(x))` in a list, and the classes the program names put after the imports; `BuiltinErrors` reads `asyncio.CancelledError` and `asyncio.TimeoutError` as the builtin names | CPython `Lib/asyncio/locks.py`, `queues.py`, `timeouts.py` |
| `libraries/asyncio/prelude.py` | the classes that port `locks.py`, `queues.py` and `timeouts.py` line by line over a few native calls on one shared block, `runtime/aio/sync.h`: its waiter list, its two counters and the items of a queue; a waiter is a future of the loop that a wake-up, a cancel or the end of the wait marks | CPython `Lib/asyncio/locks.py`, `queues.py`, `timeouts.py` |
| `libraries/asyncio/stream_forms.py` | `asyncio.open_connection`, `asyncio.start_server`, `get_extra_info` and a `StreamReader` that `connect_read_pipe` fills from standard input, part of the rewrite of `libraries/asyncio/sync.py`: a `start_server` call becomes a nested coroutine that listens and one that accepts, which starts the handler as a task for each connection, and `async with await asyncio.start_server(...) as s` an assignment and an `async with s` | CPython `Lib/asyncio/streams.py` |
| `libraries/asyncio/loop_forms.py` | `asyncio.get_running_loop`, `loop.add_signal_handler`, whose function and arguments become one function value of the signal, `loop.create_task` as `asyncio.create_task`, and `create_subprocess_exec`, `create_subprocess_shell` and the names of `asyncio.subprocess` | CPython `Lib/asyncio/unix_events.py`, `subprocess.py` |
| `libraries/asyncio/stream_prelude.py` | `StreamReader`, `StreamWriter`, `Server` and their exceptions, written in typethon over the native calls of `runtime/aio/streams.h` (one connection or pipe: its buffers, limits and close) and `runtime/aio/listen.h` (the listening sockets and the connections not yet taken) | CPython `Lib/asyncio/streams.py`, `selector_events.py`, `base_events.py` `Server` |
| `libraries/asyncio/process_prelude.py` | the event loop object with its signal handlers, over `runtime/aio/signals.h`, and `Process`, over `runtime/aio/children.h`, which starts a child with `system/process.h`, reaps it on SIGCHLD and kills it when the loop closes | CPython `Lib/asyncio/unix_events.py`, `base_subprocess.py`, `subprocess.py` |

### `libraries/binascii/`

`binascii`; its functions are typethon source in `libraries/binascii/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/binascii/library.py` | what `binascii` gives the compiler: how the running CPython's `a2b_base64` treats padding after a complete group, and whether it reads on after the first padded group, both found by calling it | CPython `Modules/binascii.c` |

### `libraries/bisect/`

`bisect`.

| module | stage | modeled on |
|---|---|---|
| `libraries/bisect/library.py` | what `bisect` gives the compiler: the definition a search with `key=` calls |  |

### `libraries/codecs/`

`codecs`; its classes are typethon source in `libraries/codecs/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/codecs/library.py` | what `codecs` gives the compiler: the byte order of its marks, the names that work only as a call, and the stage that reads `from codecs import open` as `codecs.open`, so it is not taken for the builtin | CPython `Lib/codecs.py` |
| `libraries/codecs/forms.py` | `codecs.encode` and `codecs.decode` as the methods of `str` and `bytes`, `codecs.lookup` with a table of every alias and codec name of the running CPython, `codecs.getincrementaldecoder("utf-8")` as the class that decodes in pieces, and `codecs.open` as an object over the file opened in binary | CPython `Lib/codecs.py`, `Lib/encodings/__init__.py` |

### `libraries/collections/`

`collections`.

| module | stage | modeled on |
|---|---|---|
| `libraries/collections/library.py` | what `collections` gives the compiler: the definition a `deque`, `OrderedDict`, `Counter` or `ChainMap` made from items calls, the field that holds the items of each class, and `namedtuple` refused with the `NamedTuple` class to write | CPython `Lib/collections/__init__.py` |
| `libraries/collections/forms.py` | the arguments of `Counter` and `ChainMap` as one list or dict, and the factory of each `defaultdict(...)`: a builtin or library class, a class, a function or a lambda of the module, found before the rewrite so an annotation `defaultdict[K, V]` picks the factory whose value type it names, with a lambda's type read from its literal, class call or nested `defaultdict`, and the value type's free parts bound by matching | Python `defaultdict`, rustc's trait selection by type |
| `libraries/collections/factories.py` | `defaultdict` as a copy of one template class for each kind of value, with the default written in place of `made()` | C++ class templates |

### `libraries/configparser/`

`configparser`.

| module | stage | modeled on |
|---|---|---|
| `libraries/configparser/library.py` | `interpolation=None` of a parser as `expands=False`, and `cfg.write(f)` of a variable that holds a parser as `f.write(cfg.format_ini())` | CPython `Lib/configparser.py` |

### `libraries/contextlib/`

`contextlib`.

| module | stage | modeled on |
|---|---|---|
| `libraries/contextlib/library.py` | the stage that rewrites the forms of `contextlib` | |
| `libraries/contextlib/forms.py` | before everything else: `with contextlib.suppress(...)`, `nullcontext`, `closing` and `redirect_stdout` into the `try` each means | CPython `Lib/contextlib.py`, `rustc_ast_lowering` |

### `libraries/dataclasses/`

`dataclasses`.

| module | stage | modeled on |
|---|---|---|
| `libraries/dataclasses/library.py` | the hidden calls of `replace`, `astuple`, `fields`, `is_dataclass` and `asdict`: `replace` as the constructor call with the old field read for each field not given, the others as calls of the functions `libraries/dataclasses/functions.py` wrote, and the check that the fields `asdict` writes are ones CPython's `asdict` and the JSON writer agree on | CPython `Lib/dataclasses.py` |
| `libraries/dataclasses/functions.py` | `replace`, `astuple`, `fields` and `is_dataclass` of `dataclasses`: each call becomes a hidden call the checker resolves by the class of its argument, with the functions `C__astuple` and `C__fields` written for each dataclass | CPython `Lib/dataclasses.py` |
| `libraries/dataclasses/asdict.py` | `asdict(obj)` as the `JsonValue` that `pydantic_dumps` writes | CPython `Lib/dataclasses.py` `asdict` |

### `libraries/csv/`

`csv`; its functions are typethon source in `libraries/csv/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/csv/library.py` | the definitions of `csv` and the stage that rewrites its readers and writers | |
| `libraries/csv/forms.py` | before everything else: a `csv` reader over a file into a reader over `f.readlines()`, a `csv` writer and its `writerow`, `writerows` and `writeheader` into `f.write(...)` of the formatted text | `rustc_ast_lowering` |

### `libraries/datetime/`

`datetime` and `zoneinfo`.

| module | stage | modeled on |
|---|---|---|
| `libraries/datetime/library.py` | what `datetime` and `zoneinfo` give the compiler: the names `from datetime import` and `from zoneinfo import` give, the classes with their constructors and methods, and the C headers in the order the output needs them: `runtime/time/zoneinfo.h` (the TZif reader, its cache and lookups, with the POSIX footer), `time/datetime.h` and `time/datetime_text.h` | CPython `Lib/datetime.py`, `Lib/zoneinfo/_zoneinfo.py` |
| `libraries/datetime/names.py` | `datetime.date` of the module read as one name, and `UTC` and the constants of the classes, as `date.min`, written as calls; the error for a program that imports both the module and the class `datetime` | `rustc_resolve` |
| `libraries/datetime/calls.py` | the check of a constructor, class method or method against its signature: the defaults, a zone argument written as its kind and its number, and the directives of a format written out | `rustc_hir_typeck::callee` |
| `libraries/datetime/emit.py` | the C of the reads that may give `None`: `tzinfo`, `utcoffset`, `dst` and `tzname` | CPython `Modules/_datetimemodule.c` |
| `libraries/datetime/table.py` | the parameters and the result of each constructor, class method and method, and the ones refused with a reason | CPython `Lib/datetime.py` |
| `libraries/datetime/type.py` | the types `date`, `time`, `datetime`, `timedelta`, `timezone`, `tzinfo`, `ZoneInfo` and `IsoCalendarDate` as records of ints (a `datetime` holds the zone's number beside its offset, and `ZoneInfo` is that number): what each operator, comparison and conversion gives and its C, its JSON over `json/datetime_json.h`, and its crossing into Python over `time/datetime_python.h` | CPython `Lib/datetime.py`, `Modules/_datetimemodule.c`, speedate |

### `libraries/decimal/`

`decimal`.

| module | stage | modeled on |
|---|---|---|
| `libraries/decimal/type.py` | the type `Decimal`: what each operator, comparison and conversion gives and its C, its format spec, and the limits a model field checks | CPython `Lib/_pydecimal.py`, pydantic-core `decimal.rs` |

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
| `libraries/filesystem/library.py` | the `$native_fs_...` calls: their types, the `tt_fs_` C each becomes and the headers it needs, `system/fs.h`, `system/process.h` and `system/gzip.h`, which links `-lz`, beside `system/system.h`, which the tables of `libraries/entries.py` call | CPython `Modules/posixmodule.c`, `Modules/_posixsubprocess.c`, `Modules/zlibmodule.c` |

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
| `libraries/fastapi/main.py` | the table of routes, pages and mounts, one per mounted app, the job that runs one request as a coroutine, and `main` | uvicorn `Server`, starlette `routing.py` |
| `libraries/fastapi/dataclasses.py` | before `expand_decorators`, in a program with a `FastAPI` app: the standard-library `@dataclass` classes that a route function, a `Depends` function or a `response_model` reaches, through field annotations and bases, read as `pydantic.dataclasses.dataclass` classes by `pydantic_imports.as_model`, and the `BaseModel` and `Field` imports they need; options a model cannot take are rejected | FastAPI `_compat`, pydantic `dataclasses.py` |
| `libraries/fastapi/collect.py` | a program with `app = FastAPI(...)`: collects the apps (the served one and those it mounts, as a tree of `web_model.WebApp`s with their `Mount`s), their routers, `include_router` calls, route decorators and exception handlers into a `web_model.WebApp` each, one `RouteSpec` per route with its prefixes, tags, dependencies and responses merged as FastAPI merges them, and removes them from the module | FastAPI `routing.py` |
| `libraries/fastapi/frontend.py` | `app.frontend(...)` and `router.frontend(...)`: two low-priority routes per frontend (the path and what is under it) that call the prelude's `ttw__frontend_response`, a `check_dir` check at start, and the specificity that orders them after every other route | FastAPI `routing.py` `_FrontendRouteGroup` |
| `libraries/fastapi/ids.py` | a `generate_unique_id_function` evaluated at compile time for each route | FastAPI `generate_unique_id` |
| `libraries/fastapi/json.py` | `response_class=UJSONResponse`, `ORJSONResponse` and a class of the program whose `render` returns `orjson.dumps(content, option=...)`: the style of JSON that route writes (escaped `/`, orjson floats, indent, sorted keys, newline) as the `tt_json_style` bits `runtime/json/json.h` and `server/web.h` read, the removal of an `import orjson` nothing else uses, and the refusal at build time of an answer type whose floats or keys typethon cannot write as the package does | FastAPI `responses.py`, ujson, orjson |
| `libraries/fastapi/mounts.py` | `app.mount` and `StaticFiles`: which app serves, which it mounts and at which path, and the route a served folder is, mixed into the scanner of `libraries/fastapi/collect.py` | starlette `routing.py` `Mount` |
| `libraries/fastapi/rewrite.py` | the names of `fastapi` and `starlette` in the rest of the module: `Request` and the response classes become `WebRequest` and `WebResponse`, `status.HTTP_...` the number, a `JSONResponse(...)` call its intrinsic, `x: T = await request.json()` a read of `T`, and a route's parameters lose their `Annotated` markers and `Depends(...)` defaults | |
| `libraries/fastapi/docs.py` | a call of `get_swagger_ui_html`, `get_redoc_html` or `get_swagger_ui_oauth2_redirect_html` with arguments known at compile time (literals, constants, `app.title`, `app.openapi_url` and the other options of `FastAPI(...)`): the page worked out by `libraries/fastapi/openapi/pages.py`, answered as `HTMLResponse` | FastAPI `openapi/docs.py` |
| `libraries/fastapi/options.py` | `swagger_ui_parameters`, `swagger_ui_init_oauth`, `swagger_ui_oauth2_redirect_url` and `separate_input_output_schemas` of `FastAPI(...)` read into the `WebApp`, the slot each text and url worked out when the server starts has in the documents and page paths, `max_body_size` and `form_limits` read into the settings of an app, router or route, the options `telemetry` and `route_class` refused with their reason, and `response_class=FileResponse` written as a route that returns `FileResponse(path)` | FastAPI `applications.py` |
| `libraries/fastapi/routes.py` | the routers of a program while `libraries/fastapi/collect.py` reads it: the settings each merges into its routes and the routes that wait to be made, and which parameters a websocket route may have | FastAPI `routing.py` |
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
| `libraries/fastapi/prelude.py` | `Request`, `Response`, `HTTPException`, `UploadFile` and the rest, written in typethon | Starlette `requests.py`, `responses.py` |
| `libraries/fastapi/session.py` | the `WebSession` class that `request.session` is, the signing and reading of its cookie as itsdangerous's `TimestampSigner` does it, written as typethon source over the natives of `crypto/digest.h`, and the layer of `SessionMiddleware` that reads the cookie before the request and sets or clears it after | starlette `middleware/sessions.py`, itsdangerous `signer.py` |
| `libraries/fastapi/socket_prelude.py` | `WebSocket` and its methods, written in typethon over the frames `server/http.h` reads and sends | Starlette `websockets.py` |
| `libraries/fastapi/stream.py` | a `return StreamingResponse(X, ...)` in a route function, which `libraries/fastapi/rewrite.py` first writes as the chunks of `X` joined, written in the handler copy as the head sent, then each chunk of `X` sent as it is made, then the end, inside the route's own frame (as `try` or `with` around the `return` is left first, by a `while True` around the function), and which of the calls `X` makes are async generators | Starlette `StreamingResponse.stream_response` |
| `libraries/fastapi/tasks.py` | each function a program passes to `BackgroundTasks.add_task` as a class of its arguments and a branch of the coroutine that runs them | Starlette `BackgroundTasks` |
| `libraries/fastapi/names.py` | the names the web stages write into the program: the `$web_...` intrinsics and what each takes and gives, the classes `Request` and `Response` stand for, and their declarations | |
| `libraries/fastapi/params.py` | the kind of each route parameter, as FastAPI's `analyze_param` decides it, its constraints, aliases and dependencies, and the types of annotations | FastAPI `dependencies/utils.py` |
| `libraries/fastapi/testclient.py` | before everything else in a served program: functions that use `TestClient`, `pytest` or `httpx.ASGITransport` and that nothing calls, `client = TestClient(app)`, and the imports only they used, taken out | |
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

### `libraries/pydantic/`

Pydantic models rewritten as classes (pydantic).

| module | stage | modeled on |
|---|---|---|
| `libraries/pydantic/email_prelude.py` | before `collect_web`: `EmailStr` and `NameEmail` taken out of the pydantic imports, `EmailStr` left as a `str` that the model checks and normalizes with `$native_email_part`, and the class `NameEmail` that holds a name and an address written in typethon | pydantic `networks.py`, `email-validator` |
| `libraries/pydantic/schemas.py` | after checking, each marked `model_json_schema` text replaced by the schema `libraries/pydantic/json_schema.py` makes of the model, in pydantic's `$defs` form | pydantic `json_schema.py` |
| `libraries/pydantic/finish.py` | after checking, each model's fields with their checked types for the web stages, and the errors for a model printed with `str`, a frozen model assigned to | `rustc_hir_typeck` after-checks, pydantic `BaseModel` |
| `libraries/pydantic/imports.py` | before `libraries/pydantic/rewrite.py`: `from pydantic import X as Y` read as `X`, and each class decorated with `pydantic.dataclasses.dataclass` written as the `BaseModel` that checks the same fields, its `field(...)` defaults as `Field(...)` | pydantic `dataclasses.py` |
| `libraries/pydantic/url_prelude.py` | before `collect_web`: each name of pydantic's URL types (`HttpUrl`, `AnyUrl`, `PostgresDsn`, `RedisDsn` and the rest) a program imports into a class of its own that holds the normalized text and reads its parts, and each `Annotated[AnyUrl, UrlConstraints(...)]` into a class named for its constraints | pydantic `networks.py` |
| `libraries/pydantic/rewrite.py` | before `validate/syntax.py`: each `class M(BaseModel)` into a `@dataclass` class, each call of a model with its defaults filled in, and the `pydantic` imports removed | pydantic `_model_construction`, `rustc_ast_lowering` |
| `libraries/pydantic/support.py` | the source a program with a model gets beside its classes: `ValidationError`, `SecretStr`, the helpers of the checks and the imports they need, and the removal of an `Annotated` nothing uses any more | pydantic-core `ValidationError` |
| `libraries/pydantic/aliases.py` | `NAME = Annotated[T, AfterValidator(f), ...]` at module level, taken out of the module and written into each model field whose whole annotation is `NAME`, and refused where `NAME` is used anywhere else | pydantic `Annotated` type aliases |
| `libraries/pydantic/annotated.py` | `AfterValidator`, `BeforeValidator` and `PlainSerializer` in the `Annotated[...]` of a model field, each written as the method a `@field_validator` or `@field_serializer` would be, calling the function, lambda or `str` method it names, and the `str_to_lower`, `str_to_upper`, `str_min_length` and `str_max_length` of `model_config` as the checks of each `str` field | pydantic `functional_validators.py`, `functional_serializers.py` |
| `libraries/pydantic/calls.py` | `Model.model_construct(...)` as a call that skips the checks, `Model.model_json_schema(...)` as a marked text, and `Model.model_fields` where only its keys are read | pydantic `BaseModel` |
| `libraries/pydantic/classes.py` | a model field that names a plain class of the program, refused unless the model sets `arbitrary_types_allowed`, and an annotation that reads the default of a field with the name of its type, refused | pydantic `GenerateSchema` for an arbitrary type |
| `libraries/pydantic/computed.py` | the options of `@computed_field(alias=, repr=, return_type=, title=, description=)`, and the docstring that is its description | pydantic `ComputedFieldInfo` |
| `libraries/pydantic/generics.py` | a generic model's type variables, the fields a child of `Page[int]` or `Page[T]` takes with the type argument in place of the variable, and `TypeVar(bound=BaseModel)` read as a plain type variable | pydantic `_generics.py` |
| `libraries/pydantic/info.py` | the `info: ValidationInfo` parameter of a `@field_validator`: `info.data["x"]`, `info.data.get("x")` and `"x" in info.data` as reads of the field `x` declared before the checked one, `info.field_name` as the checked field's name, and `info.context` as `None`, so the validator becomes a method of the model | pydantic `ValidationInfo` |
| `libraries/pydantic/specs.py` | the `include=` and `exclude=` literals of `model_dump` and `model_dump_json` read into a `DumpSpec` and replaced by its number | pydantic-core `filter.rs` |
| `libraries/pydantic/type_adapters.py` | `NAME = TypeAdapter(T)` at module level and each call of its `validate_json`, `validate_python`, `dump_json` and `dump_python` into a function of its own over `pydantic_loads` and `pydantic_dumps`, which take the title of an error from the type | pydantic `TypeAdapter` |
| `libraries/pydantic/source.py` | the checking `__init__` of a model, its validators, `model_copy` and JSON methods, written as source text and parsed, and the helpers that print `ValidationError` as pydantic does | pydantic-core `ValidationError` |
| `libraries/pydantic/raw.py` | `before` validators that take `Any`: the argument of a typed call as its JSON value or the error that writes one, `$native_model_read`, which reads what the validators return as the type of the field and notes each error, the methods that give a `before` `model_validator` its data, and the refusals of the forms that hold no JSON value | pydantic-core `validators/function.rs` |
| `libraries/pydantic/details.py` | in a program that reads `errors()`, `error_count()`, `json()` or `title` of a caught `ValidationError`: the class that holds them, and the calls that record each failed check as JSON beside its line of text, over `runtime/json/details.h` | pydantic-core `ValidationError.errors` |
| `libraries/pydantic/extra.py` | `extra="allow"`: the hidden field `model_extra` of a model, `__pydantic_extra__` read as it, and the keywords of a call that name no field gathered into it | pydantic `BaseModel.__pydantic_extra__` |
| `libraries/pydantic/fields.py` | what `Field(...)`, `Annotated[...]` and `model_config` say about a model, read once into plain data, and `ModelKind`, a base class for models that another library adds | pydantic `FieldInfo`, `ConfigDict` |
| `libraries/pydantic/types.py` | `PositiveInt`, `NonNegativeInt` and the other limit aliases, `conint`, `confloat`, `constr`, `conlist` and `conset` read as the plain type and the `Field(...)` limits they stand for, on a model field and on a route parameter, and the same names as the plain type everywhere else | pydantic `types.py`, `annotated_types` |
| `libraries/pydantic/json_schema.py` | the JSON Schema of each type, field and model, in validation and serialization mode, with the `$ref` names, the `-Input`/`-Output` split of a model whose two schemas differ and the order of keys pydantic gives | pydantic `json_schema.py` |
| `libraries/pydantic/library.py` | what pydantic gives the compiler: its stages, what follows type checking, the tables the C of a model needs, and `tt_model_matches`, the check of a field's `pattern` by the same `tt_regex_search` the JSON reader calls, for a program that builds such a model | pydantic-core `validators/` |
| `libraries/pydantic/crossing.py` | how the models of a program cross JSON: the forms of `EmailStr`, `NameEmail`, `SecretStr` and the URL types, and the tables they and `include=` need | pydantic-core `validators/` |
| `libraries/pydantic/dump_specs.py` | the C tables of each `DumpSpec` and the functions that pick the entry a field's name leads to while a model is written | pydantic-core `filter.rs` |
| `libraries/pydantic/email_tables.py` | the tables `text/email.h` reads, the character classes and lower-case pairs of the running CPython, placed before `text/email.h` where a program needs it | `email-validator` `syntax.py`, `validate_email.py` |
| `libraries/pydantic/url_types.py` | the constraints of each URL type (schemes, length, default host, port and path, whether it takes several hosts) and the names of the classes that stand for them, read by the JSON stage, the OpenAPI schema and the parameter kinds | pydantic `UrlConstraints` |

### `libraries/pydantic_settings/`

`pydantic_settings`.

| module | stage | modeled on |
|---|---|---|
| `libraries/pydantic_settings/library.py` | `BaseSettings` as a `ModelKind`, which the record hands to pydantic in `extends` | |
| `libraries/pydantic_settings/forms.py` | a `BaseSettings` class and its `SettingsConfigDict`: the typethon source of the `.env` reader and of the object that gathers a settings model's JSON from the environment variables and the files, the method each class gets that lists its variables, and `Settings(...)` as `Settings.model_validate` of that JSON with the keywords merged over it | pydantic-settings `EnvSettingsSource`, `DotEnvSettingsSource`; python-dotenv `parser.py` |

### `libraries/functools/`

`functools`.

| module | stage | modeled on |
|---|---|---|
| `libraries/functools/library.py` | what `functools` gives the compiler: the definition `reduce` with a first value calls, the names that work in one form only, and `cached_property` refused | CPython `Lib/functools.py` |
| `libraries/functools/forms.py` | `partial` of literals as a lambda, and a `@cache` or `@lru_cache` function as a wrapper over a table of its results and the function itself | Rust `macro_rules!` expansion |
| `libraries/functools/ordering.py` | `@total_ordering` as the `__le__`, `__gt__` and `__ge__` that `functools` builds from `__lt__` and `==` | CPython `Lib/functools.py` |

### `libraries/gzip/`

`gzip`.

| module | stage | modeled on |
|---|---|---|
| `libraries/gzip/library.py` | what `gzip` gives the compiler: what the running CPython writes into a header, the error it shares with `zlib`, and the definition `compress` without `mtime` calls | CPython `Lib/gzip.py` |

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

### `libraries/io/`

`io`, and the files that a program passes on.

| module | stage | modeled on |
|---|---|---|
| `libraries/io/library.py` | what `io` gives the compiler: the names only its source writes for the runtime's files, and the generator that a `for` over a `TextIO` or `BinaryIO` calls | |
| `libraries/io/forms.py` | `TextIO`, `BinaryIO` and `IO[...]` of `typing` read as the classes of `io`; and `open(...)` and `sys.stdout` that are passed, returned or stored, written as `io.text_file(...)` or `io.byte_file(...)`, which put the file in an object. One whose methods alone are called in the function that opened it stays a file of the runtime | Rust `Box<dyn Write>` beside `File`, escape analysis |
| `libraries/io/definitions.py` | the bases `TextIO` and `BinaryIO`, `StringIO` and `BytesIO`, and the two classes that hold a file of the runtime | CPython `Lib/_pyio.py` |

### `libraries/itertools/`

`itertools`.

| module | stage | modeled on |
|---|---|---|
| `libraries/itertools/library.py` | what `itertools` gives the compiler: the definition the arguments of `islice`, `accumulate`, `zip_longest`, `chain`, `groupby` and `product` pick, and the refusal of more inputs than those have | CPython `Modules/itertoolsmodule.c` |

### `libraries/json/`

`json` and the class behind `Any`.

| module | stage | modeled on |
|---|---|---|
| `libraries/json/library.py` | the typed C functions that read and change the tree behind an `Any`, and the headers of JSON; an `Any` crosses into Python as the values `json/python.h` reads and makes | CPython `Modules/_json.c` |
| `libraries/json/calls.py` | the types `json.dumps` writes, and `default=` called for one that it does not | CPython `Lib/json/encoder.py` |
| `libraries/json/forms.py` | `typing.Any` and the `json` module: the class `JsonValue` that holds the tree of a parsed JSON value (`runtime/json/any.h`: 16 bytes a value, its lists and objects counted and copied before a change), written in typethon and added once to a program that names `Any`, imports `json`, calls `model_dump`, `model_validate` or `Model(**x)`, or serves requests, and each `json.dumps` and `json.loads` call as a call of its functions; the checker converts a typed value to it and it to a typed value with `typeck/any_conversions.py`'s `json_conversion`, `libraries/json/any_values.py` writes the C of each conversion | pydantic `JsonValue`, CPython `json` |
| `libraries/json/codec.py` | for each type that crosses the web boundary, the C that reads it from a parsed JSON tree with pydantic's lax conversions, messages and error locations, reads it from text and writes it as JSON; a type of a library brings its own as the `JsonRules` of its rules | pydantic-core validators and serializers |
| `libraries/json/stages.py` | the C that runs the `before` validators of a field or a model that take `Any`, each over the JSON tree the one before it returned, around the C that reads the last tree | pydantic-core `validators/function.rs` |
| `libraries/json/names.py` | the name and the C signature of the functions that read, check and write each type as JSON, and the label pydantic gives a type in the location of an error | pydantic-core `Validator::get_name` |
| `libraries/json/support.py` | what a program that crosses JSON gets beside its functions, from the `JsonUse` each call left: the C of its classes' readers and writers, the functions that run their validators, the text of a `ValidationError`, and one function per type read from or written as a text | pydantic-core `SchemaValidator`, `SchemaSerializer` |
| `libraries/json/any_values.py` | the C of the conversions between a typed value and the tree of an `Any`, one function per type, and of a model read from or written as a text | |
| `libraries/json/crossing.py` | how a class crosses JSON, as data: its fields with their keys, limits, defaults and functions, which `libraries/pydantic/finish.py` fills for a model and `support.py` for a plain class; `Form`, the C that reads and writes a class of its own form such as a URL; and `JsonUse`, what a call asks to be read or written | pydantic-core `core_schema` |

### `libraries/logging/`

`logging`.

| module | stage | modeled on |
|---|---|---|

### `libraries/math/`

`math`.

| module | stage | modeled on |
|---|---|---|
| `libraries/math/library.py` | what `math` gives the compiler: its functions, its constants and the names it refuses with a reason |  |
| `libraries/math/table.py` | the C, result and argument kinds of each function of `math` that takes numbers | CPython `Modules/mathmodule.c` |
| `libraries/math/check.py` | the types a call of `math` takes, with the lists of `prod`, `fsum` and `dist` | `rustc_hir_typeck::callee` |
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
| `libraries/os/rewrite.py` | `os.environ[k]` and `k in os.environ` as calls, and `os.path.join` of more parts as nested calls | `rustc_ast_lowering` |
| `libraries/os/forms.py` | `os.environ` where a copy of it is read, `os.walk`, `os.scandir`, `os.stat`, `os.lstat`, `os.DirEntry` and `os.stat_result`: each written as the function or class of the typethon source that stands for it, added after the imports of a program that names it; a `for` over `os.walk` whose body reads the list of folders written as a `while` that hands the list back before the next step, so changing it prunes the walk; `onerror=` and a call whose items are not read on the spot refused | CPython `Lib/os.py` `walk`, `Modules/posixmodule.c` |

### `libraries/pathlib/`

`pathlib`; its functions are typethon source in `libraries/pathlib/definitions.py`.

| module | stage | modeled on |
|---|---|---|
| `libraries/pathlib/library.py` | `Path` as a distinct type over `str`: its properties, its `/`, what it refuses and why, and the call that makes one of a text already normal | CPython `Lib/pathlib.py` |
| `libraries/pathlib/forms.py` | before everything else: `p.open(...)` into `open(p, ...)` | `rustc_ast_lowering` |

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
| `libraries/sqlite3/calls.py` | the packing of SQL parameters into one `bytes` and a row read as the type it is assigned to: which types each takes and the error for the rest | `rustc_hir_typeck` expectation |
| `libraries/sqlite3/rows.py` | the C of a program that imports `sqlite3`: the `#define`s of its exception codes, the packing of each parameter type and the check and building of each row type | |
| `libraries/sqlite3/prelude.py` | `Connection`, `Cursor`, the exception hierarchy and `connect`, written in typethon over a few native handle calls | CPython `Modules/_sqlite` |

### `libraries/struct/`

`struct`.

| module | stage | modeled on |
|---|---|---|
| `libraries/struct/library.py` | the stage that rewrites the calls of `struct` | |
| `libraries/struct/forms.py` | `struct.pack`, `unpack`, `unpack_from`, `iter_unpack`, `calcsize` and `Struct` with a format written out: the layout worked out at compile time with CPython's `struct`, and one typed function per format that reads and writes the bytes | CPython `Modules/_struct.c` |

### `libraries/subprocess/`

`subprocess`.

| module | stage | modeled on |
|---|---|---|
| `libraries/subprocess/library.py` | what `subprocess` gives the compiler: the definition `run` and `check_output` with `text=True` call | CPython `Lib/subprocess.py` |

### `libraries/sys/`

`sys`.

| module | stage | modeled on |
|---|---|---|
| `libraries/sys/library.py` | the calls of `sys` with their types and C, and its constants | CPython `Python/sysmodule.c` |
| `libraries/sys/rewrite.py` | `sys.argv` as `sys.$argv()`, and the refusal to change it | `rustc_ast_lowering` |

### `libraries/time/`

`time`.

| module | stage | modeled on |
|---|---|---|
| `libraries/time/library.py` | the calls of `time` with their types and C | CPython `Modules/timemodule.c` |

### `libraries/tomllib/`

`tomllib`.

| module | stage | modeled on |
|---|---|---|
| `libraries/tomllib/library.py` | `tomllib.loads(text)` as `json.loads` of the JSON text its definitions make, and `tomllib.load(f)` as `loads` of `f.read().decode()` | CPython `Lib/tomllib/` |

### `libraries/urllib_parse/`

`urllib.parse`.

| module | stage | modeled on |
|---|---|---|
| `libraries/urllib_parse/library.py` | what `urllib.parse` gives the compiler: the definition `urlencode` with `doseq` calls | CPython `Lib/urllib/parse.py` |

### `libraries/uuid/`

`uuid`.

| module | stage | modeled on |
|---|---|---|
| `libraries/uuid/library.py` | the type `UUID`, its comparisons, conversions and `hex`, and `UUID(...)`, `uuid4` and `uuid5` | CPython `Lib/uuid.py` |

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
| `libraries/argparse/lower.py` | `import argparse` before the library is added: the parsers read at compile time, each `parse_args`, `error`, `print_help` and `format_help` call rewritten to the generated functions, a field that only some commands require read as given where the program tests the command, `argparse.Namespace` and `argparse.ArgumentTypeError` written as the classes that stand for them | CPython `Lib/argparse.py`, `rustc_ast_lowering` |
| `libraries/argparse/source.py` | the tables of actions and parsers as typethon source, the help, usage and version texts that CPython's `argparse` formats at 80 columns, one class of typed fields per command line and the function that fills it from what the run-time scan found | CPython `Lib/argparse.py` `_get_formatter`, `Namespace` |
| `libraries/argparse/collect.py` | the builder statements of each parser (`ArgumentParser`, `add_argument`, groups, subparsers, `set_defaults`), read from literals into real `argparse` objects of the running CPython, so it checks them and fills in their defaults and destinations, and removed from the program | CPython `Lib/argparse.py` |
| `libraries/argparse/run.py` | the run-time scan of a command line as typethon source: prefix abbreviations, `--opt=value`, clusters, `--`, negative numbers, `nargs`, sub-commands, mutually exclusive groups, the messages and exit code 2 of `ArgumentParser.error` | CPython `argparse.py` `_parse_known_args`, `consume_optional`, `_get_values` |

### `libraries/auth/`

`hashlib`, `hmac`, `secrets`, `base64`, JWT and password libraries.

| module | stage | modeled on |
|---|---|---|
| `libraries/auth/library.py` | what `hashlib`, `hmac`, `secrets`, `base64`, the gzip layer, JWT and the password libraries give the compiler | |
| `libraries/auth/imports.py` | after `libraries/auth/hashing.py`: the `jwt`, `jose`, `pwdlib`, `passlib` and `bcrypt` imports of a program, in every spelling (`import jwt`, `from jwt.exceptions import InvalidTokenError`, `from jose import JWTError, jwt`, `import x as y`): each name used is replaced by the function or class of the typethon source that stands for it, that source is added after the imports, a literal `algorithm` that is not HS256, HS384 or HS512 and a `PasswordHash` or `CryptContext` of a kind typethon lacks are rejected, and `exp`, `iat` and `nbf` given as a `datetime` are written as whole seconds; returns whether `JsonValue` is needed | PyJWT `api_jwt.py`, python-jose `jwt.py`, pwdlib `PasswordHash`, passlib `CryptContext`, `rustc_ast_lowering` |
| `libraries/auth/hashing.py` | the `hashlib`, `hmac`, `secrets` and `base64` imports of a program: each module written as typethon source that calls the typed C functions of `crypto/digest.h`, and each `hashlib.sha256` or `hmac.new` name in the program replaced by the function that stands for it | CPython `Lib/hashlib.py`, `Lib/hmac.py`, `Lib/base64.py` |
| `libraries/auth/jwt_prelude.py` | the typethon source of PyJWT and python-jose over the natives of `crypto/digest.h`: the compact signed token with PyJWT's separators and key order, `decode` with the order of PyJWT's checks (segments, header, signature, payload, `require`, `iat`, `nbf`, `exp`, `iss`, `aud`, `sub`, `jti`), its messages and its exception classes, and the `jwt_seconds` native that makes a `datetime` whole seconds | PyJWT `api_jws.py`, `api_jwt.py`, `exceptions.py`, python-jose `jwt.py` |
| `libraries/auth/password_prelude.py` | the typethon source of `bcrypt`, `pwdlib` (`PasswordHash`, `Argon2Hasher`, `BcryptHasher`) and `passlib.context.CryptContext`: the `$2b$` and `$argon2id$` strings, their parsing and the constant-time comparison, over the natives of `crypto/bcrypt.h` and `crypto/argon2.h` | bcrypt, pwdlib `password_hash.py`, passlib `context.py`, argon2-cffi |
| `libraries/auth/password_tables.py` | the tables `crypto/bcrypt.h` and `crypto/argon2.h` read, computed when a program needs them: the 1042 words of the Blowfish P-array and S-boxes, which are the hexadecimal digits of pi by Machin's formula, and BLAKE2b's initial words from the square roots of the first primes; `libraries/auth/library.py` lists each header with its table before it | OpenBSD `bcrypt.c`, `blowfish.c`, RFC 9106, RFC 7693 |
| `libraries/auth/digest_tables.py` | the tables `crypto/digest.h` reads, the SHA and MD5 constants computed from the first primes and from sines, which `libraries/auth/library.py` places before the header; it also lists `system/gzip_stream.h`, the deflater of a live answer behind the function pointers of `tt_deflate` | CPython `Modules/_hashopenssl.c`, `Modules/zlibmodule.c` |

### `libraries/http/`

`httpx`, `requests` and `urllib.request`.

| module | stage | modeled on |
|---|---|---|
| `libraries/http/library.py` | the headers of the HTTP client (`client/http_tls.h`, `client/http_decode.h`, `client/http_cookies.h` (the cookie store), `client/http_client.h`, `client/http_calls.h`, and `client/http_async.h` for a send that is awaited), each with the headers it needs and its link flags | CPython `Modules/_ssl.c`, `Lib/http/client.py`, `Lib/http/cookiejar.py` |
| `libraries/http/client.py` | `import httpx`, `import requests` and `import urllib.request`, before the library: removes the imports, writes each `httpx.NAME`, `requests.NAME` and `urlopen` as the class or function the prelude holds, refuses a name it does not have and a program that uses two of the three, and puts the prelude after the imports | PyO3's module registration |
| `libraries/http/requests_prelude.py` | `requests.get`, `Session`, `Response` and its exceptions, and `urllib.request.urlopen` with `URLError` and `HTTPError`, written in typethon over the same send | `requests/api.py`, `sessions.py`, `models.py`, CPython `Lib/urllib/request.py` |
| `libraries/http/httpx_prelude.py` | `httpx.Client`, `AsyncClient`, `Response`, `Headers`, `get` and the other verbs, and the exception tree, written in typethon with httpx's messages | `httpx/_client.py`, `_models.py`, `_exceptions.py` |
| `libraries/http/prelude.py` | the typed calls of the client's C (`natives`), and the typethon source every HTTP module shares: the raw result, the encoding of parameters, forms, JSON and cookies, and the blocking and the `async` send | `httpx/_client.py`, `httpx/_urlparse.py` |

### `libraries/re/`

`re`.

| module | stage | modeled on |
|---|---|---|
| `libraries/re/library.py` | the C of a program that imports `re`: `text/regex.h`, the table of its patterns and `text/re_module.h`, which runs a scan of a string for the prelude; for a program with patterns built at run time also `text/re_run_time.h`, the case tables of the running CPython, `text/regex_parse.h` and `text/regex_build.h` | CPython `Modules/_sre` |
| `libraries/re/module.py` | `import re`: each call of `re` or of a pattern rewritten to the prelude function of its group count, the prelude added after the imports; a call whose pattern or flags only the running program knows goes to `libraries/re/run_time.py`; a pattern written as `bytes` goes to the prelude for `bytes` | CPython `Lib/re/__init__.py`, `rustc_ast_lowering` |
| `libraries/re/matches.py` | `m.group(1)`, `m["name"]`, `m.groups()` and `m.groupdict()` of a match whose pattern is known, written as the calls that give a `str` for a group every match has, and `a, b = m.groups()` as a tuple of known length | |
| `libraries/re/flow.py` | which patterns the match in each variable may come from: a walk in the order of execution that joins the branches of `if`, loops, `try` and `match` | `rustc_mir_dataflow` |
| `libraries/re/patterns.py` | each pattern, given as a literal or a module constant, compiled once with its flags, and the pattern and arguments a call of `re` names; a pattern is a `str` or a `bytes` | CPython `Lib/re/__init__.py` |
| `libraries/re/groups.py` | the groups that take part in every match of a pattern: not under a repeat that may run zero times, an alternation, a conditional group or a negative look-around | CPython `Lib/re/_parser.py` |
| `libraries/re/run_time.py` | calls of `re` whose pattern, flags or template is known only when the program runs, as calls of `$re_compiled(pattern, flags)`; which of the two preludes a program gets; and the larger one, whose `Pattern` holds a pattern number or a `bytes` of the words that `text/regex_build.h` made, whose `re.error` has `msg`, `pattern`, `pos`, `lineno` and `colno`, and which reads templates | CPython `Lib/re/__init__.py`, `_parser.py` `parse_template` |
| `libraries/re/prelude.py` | `Match`, `Pattern` and the functions that find, split and replace, written in typethon over the four functions of `text/re_module.h`, and the typed C functions of both preludes; `Pattern[bytes]` and `Match[bytes]` come from the same templates over `tt_rx_scan_bytes` | CPython `Lib/re/__init__.py`, `Modules/_sre` |
| `libraries/re/matcher.py` | the C text of a compiled pattern: its words as a table and the Unicode category tables its matcher reads | Rust `regex` as pydantic-core uses it |
| `libraries/re/regex_compile.py` | a pattern parsed with CPython's own parser and compiled to the words `text/regex.h` runs: groups, back references, counted and lazy repeats, atomic groups, look-around, flags, and the template of a replacement; a pattern without back references, conditional groups, look-around or atomic parts also gets a second program whose `SEEN` words name what the rest of a match depends on (the loop counts, and whether an iteration is still empty), so the matcher tries each state at each position once; a `bytes` pattern is compiled with the ASCII classes | CPython `Lib/re/_compiler.py`, `_parser.py` |

### `libraries/signal/`

`signal`.

| module | stage | modeled on |
|---|---|---|
| `libraries/signal/library.py` | what `signal` gives the compiler | |
| `libraries/signal/forms.py` | `import signal`: each signal as its number, `raise_signal` and `signal.signal` with `SIG_IGN` or `SIG_DFL` as calls of `runtime/system/signals.h`, and a function as the handler refused | CPython `Lib/signal.py`, `Modules/signalmodule.c` |

### `libraries/sqlmodel/`

`sqlmodel`.

| module | stage | modeled on |
|---|---|---|
| `libraries/sqlmodel/library.py` | the stage that rewrites tables and sessions, and `Field` as a call whose constants are written out | |
| `libraries/sqlmodel/lower.py` | `from sqlmodel import ...` before `collect_sqlite`: each `SQLModel` class becomes a `BaseModel` without its `table=True` and SQL-only `Field` keywords, the columns of each table are read from its merged fields, and the generated code is put in the module | SQLModel `main.py` `SQLModelMetaclass` |
| `libraries/sqlmodel/sites.py` | each call that reaches a session, `session.get`, `session.exec`, `session.add`, `session.delete`, `session.refresh`, `create_engine` and `SQLModel.metadata.create_all`, written as a call of the generated functions, and the error for a changed object that is never added; the values a query kept in a variable reads are worked out where it is built | SQLAlchemy `orm/session.py` |
| `libraries/sqlmodel/query.py` | a `select(Hero).where(...).order_by(...).offset(...).limit(...)` chain as SQL text with `?` marks and the expressions bound to them, worked out at compile time | SQLAlchemy `sql/elements.py` operators, `sql/compiler.py` |
| `libraries/sqlmodel/source.py` | the typethon source of `Session` and `create_engine`'s engine, and for each table the methods `sql_add`, `sql_refresh`, `sql_delete` and the functions that run a query and read its rows into the class | SQLAlchemy `orm/session.py`, `orm/loading.py` |
| `libraries/sqlmodel/tables.py` | a table's columns, their SQL types, primary key, index, unique and foreign key, the order tables are created in, and the `CREATE TABLE` and `CREATE INDEX` text | SQLAlchemy `schema.py`, `sqltypes.py` |

### `typeck/`

Types and use modes of every expression, as side tables (`rustc_hir_typeck`, Clang `lib/Sema`). The checker is one state, `FnCtxt`,
and functions over it, `infer_BinOp(cx, e, ...)` in the file of its job; the rows stand highest first, and a module imports only
the modules below it.

| module | stage | modeled on |
|---|---|---|
| `typeck/check.py` | the checker: collects classes, constants and signatures, checks each function body once, fills `Entries`, and gives the typed program; a method a subclass inherits is checked only when something calls it | `rustc_hir_typeck` |
| `typeck/statements.py` | the table from each kind of statement to its function, and `if`, `while`, `assert`, `break`, an annotated assignment and an expression that stands alone | `rustc_hir_typeck::fn_ctxt::checks` `check_stmt` |
| `typeck/stores.py` | assignments to a tuple, field, element, slice or property, swaps, `x += v` and `del`, with the objects and keys a statement names twice worked out once | `rustc_hir_typeck::expr` `check_expr_assign` |
| `typeck/raising.py` | `try` and its handlers, `raise` and its cause | CPython `Python/compile.c` `compiler_try` |
| `typeck/patterns.py` | which values each `case` of a `match` covers: a pattern's type, a value no case covers, a case earlier cases cover and the union members that reach the last case, by the usefulness algorithm | `rustc_pattern_analysis` |
| `typeck/loops.py` | `for` loops: how the loop variables bind to what the iterable gives, through `zip`, `enumerate` and tuples | |
| `typeck/expressions.py` | the table from each kind of expression to its function, the conversion of a value to the type its place expects, what a condition may test, and constants, names, `:=`, `and`, `or` and `if` expressions | `rustc_hir_typeck::expr` |
| `typeck/fstrings.py` | each field of an f-string: its conversion, whether its type can be shown, and its format spec: one written out is read here, one with fields of its own or held in a variable becomes a call of `runtime/objects/format_spec.h`, and an object with `__format__` is given the text | `rustc_builtin_macros::format` |
| `typeck/displays.py` | list, set, dict and tuple displays and comprehensions, a display with `*` or `**` as steps that add each part to the new value | `rustc_hir_typeck::expr` `check_expr_array` |
| `typeck/operators.py` | operators, comparisons and `in` | `rustc_hir_typeck::op` |
| `typeck/blocks.py` | a block of statements: each one checked on its own, so an error poisons the names it would have bound and the next is checked, and what is known of a variable after a branch or a loop | `rustc_hir_typeck::fn_ctxt::checks` `check_block_with_expected` |
| `typeck/attributes.py` | a field, property, element, slice or enum member that an expression reads, and the borrow or copy it gives | `rustc_hir_typeck::expr` `check_expr_field`, `check_expr_index` |
| `typeck/any_copies.py` | which lists, dicts and objects move into an `Any` and which `Any` moves into a typed list or dict, and the error for a typed copy of an item of an `Any` that is changed in place, or whose source is | `rustc_hir_typeck::expr_use_visitor` |
| `typeck/callee.py` | a call expression: what stands before the parentheses, and the table from each builtin to its function | `rustc_hir_typeck::callee` |
| `typeck/attribute_calls.py` | a call through an attribute, `x.f(...)`: a function of a module, a static method, a method of a class, a method of a library's type or of a builtin type, with the table from each builtin type to its methods; and `append`, `update` or `add` on a list, dict or set made empty, which gives it its item type | `rustc_hir_typeck::method` |
| `typeck/generic_constructors.py` | a call of a generic class that leaves out the type arguments: each is read from the type the place expects or from the arguments, and the object is made from the copy of the class for them | `rustc_hir_typeck::callee`, `rustc_infer` unification |
| `typeck/named_calls.py` | a call of a function, class, enum, exception or `NewType` by its name: its parameters, the arguments bound to them and checked, and the object a class without `__init__` makes; `invoke`, which binds and checks the arguments, also serves the calls of methods | `rustc_hir_typeck::callee` `confirm_builtin_call` |
| `typeck/copying.py` | `copy.deepcopy(x)` and `x.copy()`: which values may be copied, and the edit for a copy that is not needed, that CPython lacks or that would share items | `rustc_hir_typeck::method`, Rust `Clone` |
| `typeck/inferred_params.py` | the error for each type a program leaves out and the fix that writes it: a parameter from what its calls pass, its default and what `typeck/param_uses.py` finds, a result from the body, a field of `__init__` from what is stored, there or in another method; a parameter of an override from the method it overrides, and one of a function passed as a value from the `Callable[...]` that takes it; a function with an untyped parameter is not checked until the type is written | TypeScript `--noImplicitAny` and its quick fix "infer from usage" |
| `typeck/generics.py` | calls of generic functions and methods: the type each argument, function value and packed `*args` or `**kwargs` gives each type variable, and the copy of the function lowered, resolved and checked for those types, so later stages see only plain functions | rustc monomorphization, `rustc_infer` unification |
| `typeck/methods.py` | the methods of `list`, `dict` and `set`, `set`, `frozenset` and `tuple` of an iterable, and the change each method makes to its receiver | `rustc_hir_typeck::method` |
| `typeck/reductions.py` | `sorted`, `list.sort`, `sum`, `any`, `all`, `min` and `max`, with a `key=` as the list of keys it was lowered to | CPython `Python/bltinmodule.c` |
| `typeck/record_methods.py` | `_replace`, `_asdict` and `_fields` of a named tuple, written as the constructor call, the dict display and the tuple of names they mean | CPython `Lib/collections/__init__.py` `namedtuple` |
| `typeck/assignments.py` | what an assignment to a variable does: binds, moves or borrows the value, which parameters a function changes, and which changes through `inout` reach the caller | `rustc_hir_typeck::expr_use_visitor` |
| `typeck/returns.py` | what a function gives back: the type a `return` or `yield` has, a result inferred from the body, and a part of a parameter lent or refused | `rustc_hir_typeck::expr` `check_expr_return` |
| `typeck/variants.py` | a call of a library function that has another definition for an argument that is a text, that is not `None`, that is left out or that has one of the types the library names: the definition the argument picks by its type | `rustc_hir_typeck::method` |
| `typeck/method_values.py` | a class, an enum, a builtin, `Class.method`, `str.upper` or `obj.method` where a `Callable[...]` is expected: a function of its own that calls it, made when the expression is checked, with the object a bound method belongs to as its first captured variable | `rustc_hir_typeck::closure`, Python bound methods |
| `typeck/instance_tests.py` | `isinstance`, `callable` and `type(x)`: the subclass or union member each test tells | mypy `checkexpr.py` |
| `typeck/exception_values.py` | an exception as a value: one made without raising it, `isinstance` of one, its `args`, `__cause__`, `__context__`, `__suppress_context__` and `__notes__`, the `code` of a `SystemExit`, `add_note` on the name of a handler, a user exception object kept as an `Exception`, and the refusal to compare two | CPython `Objects/exceptions.c` |
| `typeck/conditions.py` | what a condition tells about each optional, union and literal variable where it is true and where it is false | mypy `checker.py` `find_isinstance_check` |
| `typeck/any_values.py` | an `Any` once a test tells its kind: `isinstance(x, dict)`, a tuple or union of kinds and `type(x) is int` as a call of `JsonValue.is_kind`, the type a name holds where the test is true, kept in the same `narrowed` table as a union member, the read of that name as the type, and the reads that stay on the JSON text (`x["k"]`, `len(x)`, `x is None`, `print(x)`, a change in place) | mypy `binder.py` |
| `typeck/function_values.py` | nested functions, lambdas and `Callable[...]` parameters: the signature of each lifted function, a function passed as a value, one whose other parameters have defaults as a function of its own that calls it, and a call of a parameter | `rustc_hir_typeck::closure` |
| `typeck/collect.py` | class fields, function signatures and parameters, before any body is checked | `rustc_hir_analysis::collect` |
| `typeck/instances.py` | copies of generic classes: the class made for each set of type arguments an annotation or a call names, its base linked, its fields and methods declared, and the protocols a type argument must fit | rustc monomorphization |
| `typeck/native_calls.py` | `LibrarySite`, the object behind the `Site` protocol: what a library's check may ask the checker; the `$native_...` calls, the calls of a module's functions (`math.sqrt`) and the methods a library types: the C function of `Libraries` whose argument types fit, or the library's own check of a call whose C depends on its types | `rustc_hir_typeck::callee` |
| `typeck/awaits.py` | `await`, `anext` and `aclose` of an async generator, and the methods of a task: a coroutine is only awaited or handed to a task, and a task takes owned or copied parameters only | `rustc_hir_typeck` `check_expr_await` |
| `typeck/builtin_calls.py` | the other builtins that take values (`print`, `pow`, `len`, `str`, `int` and the conversions of `middle/conversions.py`), and an object given to one that its class answers with `__len__`, `__str__` or the like | CPython `Python/bltinmodule.c` |
| `typeck/enum_calls.py` | a method, property or field of an enum member as a call of the function `expand/enum_lower.py` lifted out of the class, and `str(m)`, `print(m)` and an f-string field of a member whose enum defines `__str__` as a call of it | `rustc_hir_typeck::method` |
| `typeck/shown.py` | whether a value can be printed and compared: a class without a `repr` or with another `__eq__` in a subclass is refused | CPython `Objects/object.c` `PyObject_Repr` |
| `typeck/files.py` | `open`, `input` and the methods of a file: the modes, the types each method takes and gives, and a file kept in its variable | `rustc_hir_typeck::method`, Rust's `std::fs::File` |
| `typeck/byte_methods.py` | the `bytes` type's methods, `bytes.fromhex` and `bytes.maketrans` | `rustc_hir_typeck::method` |
| `typeck/text_methods.py` | the methods of `str`, those `bytes` shares with it, and `str.encode` and `bytes.decode` with the codec and error handler as literals the checker turns into constants, and the refusal of `str.maketrans` outside `translate` | `rustc_hir_typeck::method` |
| `typeck/number_methods.py` | the methods of `int` and `float` (`bit_length`, `to_bytes`, `as_integer_ratio`, `hex` and the rest), `int.from_bytes`, `float.fromhex` and the reads of `real`, `imag`, `numerator` and `denominator` | `rustc_hir_typeck::method` |
| `typeck/iteration.py` | what a `for`, a comprehension or `next` reads from each iterable: a list, range, dict view, text, iterator, object with `__iter__` or tuple whose items have one type | |
| `typeck/library_objects.py` | an object of a library class that names the field holding its items, or whose `__iter__` reads one, where the program iterates it or looks up a key its loop just gave: the list or dict it holds, read in its place | |
| `typeck/method_calls.py` | the call of a method of a class by its name, for `obj.m()`, an operator or a builtin, the other method a library gives for the type of an operator's second operand, and the receiver it is given: read, changed or moved | `rustc_hir_typeck::method::confirm` |
| `typeck/dispatch.py` | which subclass objects stand in for a base: where an object is boxed or lent as its base, the fields each needs and the methods each call on a base reaches | `rustc_hir_typeck::coercion` unsizing to `dyn Trait` |
| `typeck/open_fields.py` | a field that `__init__` leaves as `None`, `[]`, `{}` or `set()` without a type: what the other methods store in it, for the error that writes its type; a statement that reads it is not checked further until the type is written | TypeScript's `--noImplicitAny` fix "infer from usage" |
| `typeck/places.py` | the type of each variable, field, element and slice an expression names, and which calls lend a part of a stored value | `rustc_hir_typeck::expr` `check_expr_field`, `check_expr_index` |
| `typeck/any_conversions.py` | where a typed value becomes an `Any` and an `Any` a typed value, which displays hold `Any`, and what a library's check may ask about a type | `rustc_hir_typeck::coercion` |
| `typeck/distinct.py` | a distinct type a library declares over a builtin type, as `pathlib.Path` over `str`: its constructor, attributes, methods and operators as calls of the functions `TYPE__NAME` of the library's own source, and the refusal of what `Distinct` says it lacks, of a comparison with its base type and of a `repr` | `rustc_hir_typeck::method` |
| `typeck/open_types.py` | a list, dict or set made empty: its item type found from the first value stored in it, the base in place of a class that has subclasses, and the error for one that never gets a value | rustc inference variables, mypy `partial types` |
| `typeck/arguments.py` | the arguments of a call bound to parameters and checked against their types, with `*args`, `**kwargs` and defaults | `rustc_hir_typeck::fn_ctxt::checks` `check_argument_types` |
| `typeck/variables.py` | what a name refers to where it is read: a local, a module value, a function, an enum or an exception; the names a program may not define, and the type of a function that is not known yet | `rustc_hir_typeck` `check_expr_path` |
| `typeck/typed_dict_calls.py` | each `m["key"]`, `m.get("key")`, `del m["key"]`, dict display and `"key" in m` test of a `TypedDict`, read where the checker sees the type: the key is checked against the class, the site is recorded in `Modes.keyed` and the front end runs again, so `models/typed_dicts.py` rewrites it | mypy `typeddict.py` |
| `typeck/param_uses.py` | what the body of a function tells about a parameter without a type: the typed parameters of functions, builtins and library calls it is handed on to, the typed field it is stored in and the type of its default; where none tells it, the first operation of the body that uses it, for the help | TypeScript's quick fix "infer from usage" |
| `typeck/param_evidence.py` | the type that the operations of a body give a parameter no call passes a value to: arithmetic, comparisons and `or` with a value of known type, an index, a loop over it whose variable has such a type, the methods of a text, a file or the one class of the program that has every member it reads | TypeScript's quick fix "infer from usage" |
| `typeck/constant_tests.py` | the edit that takes out a test of `None` or an `isinstance` whose answer the type already gives: the operand of an `or` or `and`, the branch of an `if` expression, or the `if` or `assert` statement | clippy `redundant_pattern_matching` |
| `typeck/none_asserts.py` | the edit for a `T | None` read as a `T`: `assert x is not None` on the line before, by `syntax/unconditional.py` | |
| `typeck/late_fields.py` | the edit for a field that a method such as `reset` sets first: the same assignment in `__init__`, where the value names nothing of that method | |
| `typeck/narrowing.py` | the names and paths narrowed to one type where the program stands, the values an `Any` was tested to hold, and which assignments and calls end that | mypy `binder.py` |
| `typeck/never_returns.py` | functions that never return: a call that ends its path, an unannotated function inferred as one, the refusal of a `return` in one and of a function that may return where a parameter takes `Callable[..., NoReturn]`, and the fix `-> NoReturn` for a `-> None` function whose every path raises or exits | mypy `NoReturn`, pyright `isAfterNodeReachable`, Rust `!` |
| `typeck/renames.py` | the edit for a variable given a value of another type and for a read-only parameter given a new value: a name of its own from there on, or a copy at the start of the function where the value comes back around a loop or a branch; and the edit that renames a parameter or local named like a builtin, a module or a definition | TypeScript's rename refactoring |
| `typeck/tables.py` | the edit for a tuple of items of one type that is indexed by a variable, looped over or searched: the annotation `tuple[T, ...]` where the name is given its value | clippy's `useless_vec`, the other way round |
| `typeck/annotations.py` | the type a written annotation names, one function per generic form, the type of a module constant, and the error for a value of another type | `rustc_hir_analysis::hir_ty_lowering` |
| `typeck/lineage.py` | the bases and subclasses of a class, the method a class has by a name, the class an instance was made from, and which classes a library made | `rustc_middle::ty::adt` |
| `typeck/state.py` | `FnCtxt`, the one state of the checker: every table and every fact of the path being checked, declared once, with the current function and what `aside` puts back after another function is checked; and `Entries`, the eight calls that lead from a low module back up (an expression, a conversion, a condition, a statement, a call, an invocation, a generic class and the check of another function) | `rustc_hir_typeck::FnCtxt` |
| `typeck/choices.py` | what the checker learns about the locals of one function while it checks it: which borrow, own or may be `None`, and which displays hold `Any`; when it learns one, what the function's check recorded is undone and that function alone is checked again | `rustc_hir_typeck` fallback, mypy `partial types` |

### `codegen/`

MIR to C (`rustc_codegen_ssa`, `mypyc/codegen`).

| module | stage | modeled on |
|---|---|---|
| `codegen/stub.py` | the `.pyi` stub of a module: the types Python callers see, without `inout` and `own` | mypy `stubgen` |
| `codegen/extension.py` | an extension module: the Python type of each class, the constructors, the module's tables and its `PyInit`, with `core/extension.h` and, for exceptions, `core/extension_errors.h` | mypyc, PyO3 |
| `codegen/raised_classes.py` | an exception class with fields as Python sees it: the object made when one leaves the module, its fields set as attributes, `args` from the text the raise kept, the typethon value read back for each method, and `__init__` | PyO3 `create_exception!`, CPython `BaseException` |
| `codegen/special_slots.py` | the special methods of a class as the slots of its Python type, the ones a dataclass writes and the ones the program writes alike, `NotImplemented` for an operand a method does not take, and the iterator type `__iter__` returns, which borrows the object while it lives | PyO3 `#[pymethods]` protocols, CPython `Objects/typeobject.c` |
| `codegen/python_calls.py` | the C function Python calls for each function and method: its arguments bound and converted, the borrows it takes, the call, what it writes back and its result, and the row of the method table | mypyc `emitwrapper`, PyO3 |
| `codegen/module_uses.py` | the run-time borrow flag of each module value a function changes, and which of them each call from Python takes, from `mir/summaries.py`; a call that reaches none takes none | Rust `RefCell`, PyO3 `PyRefMut` |
| `codegen/emit_program.py` | the whole C program in the order C needs it: runtime headers, types, helpers, functions and `main` | `rustc_codegen_ssa::base` |
| `codegen/dicts.py` | each dict type's entries in insertion order and an index into them probed linearly, as CPython's compact dict keeps entries apart from its index | CPython `Objects/dictobject.c` |
| `codegen/emit_frames.py` | the emitters of generators, coroutines and async generators: a local that is still read after a `yield` or an `await`, that owns a value, that is borrowed or that tells whether a drop runs lives in the frame, and every other one is a C local of the step function | `rustc_mir_transform::coroutine` |
| `codegen/async_generators.py` | each async generator's frame: a heap-allocated struct of its locals and the item it last yielded, one step function that resumes it at the `yield` or `await` it stopped at (yields numbered first), the `anext` and `aclose` futures that step it from the awaiting task, and the drop that closes it at once or, when a `try` around a `yield` has cleanup, in a task of its own as `loop.call_soon_threadsafe(create_task, aclose())` does | CPython `asyncgen`, `rustc_mir_transform::coroutine` |
| `codegen/emit_func.py` | MIR → C for one function, one label per basic block | `rustc_codegen_ssa::mir` |
| `codegen/unions.py` | the functions of each union type, which drop, copy and show the member it holds, and the C that hands a union to a wider one and reads the number a union holds, one function per pair of types | `rustc_codegen_ssa::mir::rvalue` |
| `codegen/python_functions.py` | the C function behind each `Callable[...]` that Python gives the module: its arguments made Python objects, the call, the result read back and checked, and the exception Python raised taken into the runtime; and the release of a callable the module kept | PyO3 `Py<PyAny>::call1` |
| `codegen/callables.py` | each function value's C: a struct per `Callable[...]` type that holds the call, a struct per function passed as a value that adds the variables it reads, and a thunk that calls the function with them; for an owned function value (`BoxFnT`) a counted heap block that holds those variables with its release function and, for a callable of Python, that object, the one that makes it, and the drop, copy and equality of its pointer | `rustc_codegen_ssa::meth` closure vtables, C++ lambda closure types |
| `codegen/python_values.py` | the conversion of each type to a Python object and back | PyO3 `FromPyObject`, `IntoPyObject` |
| `codegen/exports.py` | which functions, classes and exception classes Python reaches, and the errors for a signature, a special method or a field that cannot cross into Python | PyO3 |
| `codegen/generators.py` | each generator's state: a struct of its locals, the function that makes it, one that resumes it at the `yield` it stopped at, and one that closes it by unwinding from that `yield`; a generator that makes its own iterator, directly or through another, keeps its locals in a heap block its iterator points to, freed when it ends, unwinds or is closed | `rustc_mir_transform::coroutine`, CPython `gen_close`, `Box<dyn Iterator>` |
| `codegen/sets.py` | each set type's open-addressing table, probed, grown and copied as CPython's `setobject.c` does, so a set prints in CPython's order; a `frozenset[T]` has the C struct of `set[T]` and its own functions, as `tuple[T, ...]` has the struct of `list[T]`, and is copied as an exact clone of the table, as CPython shares the object | CPython `Objects/setobject.c` |
| `codegen/vtables.py` | one vtable per class whose objects stand in for a base: its number, field offsets and one slot per method, nested so it starts with its base's and is cast up or down as C++ single inheritance does, and the boxes, thunks and helpers each object needs | `rustc_codegen_ssa::meth`, the Itanium C++ ABI vtable |
| `codegen/class_numbers.py` | for a library class that is a number, as `Fraction`: the C over its methods by which a dict, a set, `sum`, `min`, `max` and a union hash, add and compare it | CPython `Objects/longobject.c` |
| `codegen/enums.py` | each enum's tables of names, texts and values, and the functions that print, look up, compare and hash its members; a `StrEnum` or `IntEnum` prints its value, and `mir/build.py` reads a member of an enum that is also a `str` or `int` through its value where one is expected | CPython `Lib/enum.py` |
| `codegen/intrinsics.py` | the C each intrinsic call becomes, as a template or a function of its argument types, and C literals | `rustc_codegen_ssa::mir::intrinsic` |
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
| `codegen/comparisons.py` | when two values of a type are equal and which one comes first: item by item, a number with a number of another type, and a class by its own `__eq__` and `__lt__` | CPython `Objects/object.c` `PyObject_RichCompare` |
| `codegen/text_parts.py` | the methods of `str`, `bytes` and files that give a list or a tuple of parts: `split`, `rsplit`, `splitlines`, `partition`, `rpartition` and `readlines` | CPython `Objects/stringlib/split.h`, `partition.h` |
| `codegen/folds.py` | `sum`, `min` and `max` of values taken one at a time, as from a generator, and the error text for no values | CPython `Python/bltinmodule.c` |
| `codegen/shown.py` | the C that prints a value as `str` and as `repr`, the same text as a `str` value or as the text of an error, and the fields of an object between parentheses | CPython `Objects/object.c` `PyObject_Str`, `PyObject_Repr` |
| `codegen/values.py` | the C that handles a value by its type: empty, declared, passed, copied and dropped, and the parts it holds, as the member a union has now and the entries still in a dict | `rustc_codegen_ssa::mir::operand` |
| `codegen/error_codes.py` | the number each exception class has in C, and the test that a raised exception is one of some classes | CPython `Python/errors.c` `PyErr_GivenExceptionMatches` |
| `codegen/c_definitions.py` | C definitions read as text: the prototype of one, and which ones the rest of the program reaches, so a helper nothing calls is left out | `rustc_monomorphize::collector` |
| `codegen/c_names.py` | the C name of each type, class and function of the program | `rustc_symbol_mangling` |
| `codegen/unicode.py` | Unicode property tables read from the running CPython, emitted before the C of `objects/unicode.h` that reads them | |
| `codegen/headers.py` | the C headers of `runtime/`, one per concern, read by name in the order they are emitted, those of a library named by the library itself; `Included`, which puts each `Header` a program needs in the C once, after the tables it reads, and gathers its link flags; `CProgram`, the C with those flags; and the `objects/list.h`, `objects/set.h` and `objects/sort.h` templates whose `//// name` sections are instantiated per element type with `$name` values; `server/url.h` (percent decoding, query strings, cookies, route patterns) and `server/http_request.h`, `server/proxy.h`, `server/http.h` and `server/stream.h` (the parser of a request, the scheme and client a trusted proxy forwards, as uvicorn's `ProxyHeadersMiddleware` reads them, the HTTP/1.1 server on the event loop, and the head, chunks and end of an answer sent while its coroutine runs, with the watch for the client that leaves) are emitted, in that order after the loop, for a program that serves requests, before `server/form.h`, `server/web.h` and `server/webstream.h` (the futures that send the head, a chunk and the end); `text/regex.h` (the backtracking matcher of a pattern's words for `re`, which moves to the second program of a pattern when it has taken more steps than the text has states, and a matcher that follows every path at once for pydantic's `pattern`), `text/re_module.h` (the scan of a string that the `re` prelude calls), `text/re_run_time.h` (a scan with a pattern compiled at run time), and `text/regex_parse.h` and `text/regex_build.h` (the parser and the compiler of a pattern text at run time, which make the words `libraries/re/regex_compile.py` makes and give CPython's messages and positions, within limits on nesting, length and size); `server/weburl.h` parses pydantic's URL types as the `url` crate and pydantic-core do (normalization, punycode hosts, IPv4 and IPv6, pydantic-core's messages) and is emitted after `json/models.h`, only for a program that names a URL type | CPython `Include/`, `Objects/`; Cython `Utility/` |

### `lowering/`

Desugaring of the syntax tree before names are resolved (`rustc_ast_lowering`).

| module | stage | modeled on |
|---|---|---|
| `lowering/keywords.py` | the arguments of a call bound to a function's parameters by `syntax/arguments.py`, with the checker's error for each mismatch, and calls of a function with `**kwargs: T`: the keywords no parameter takes as one `dict[str, T]` argument, a `**d` argument merged into it with CPython's `TypeError` for a name given twice, `f(*pair)` of a tuple of known length as its parts and `f(*xs)` of a list as `tuple(xs)` | CPython `PyEval_EvalCode` argument binding |
| `lowering/lower.py` | desugaring before names are resolved: the order the rewrites of this package run in, over a module, a class or a function, with the small ones: `d.setdefault(k, v)` into the entry `d[k]` that adds `v` first, `a = b = v` into one temporary stored into each target, `pow(a, b)` into `a ** b`, and `@classmethod` into `@staticmethod` | `rustc_ast_lowering` |
| `lowering/constructors.py` | the `__init__` of a class as a function that builds the object: each `self.x = v` a local of its own, the object made from them at each end or before the first statement that uses it whole, and the fields that have no written type | `rustc_ast_lowering` |
| `lowering/lowered.py` | what the rewrites of a program share: `Scope`, the names and rewriters each function is lowered with, and `Lowered`, the tables they leave for the checker | `rustc_ast_lowering` `LoweringContext` |
| `lowering/map_calls.py` | a `map(f, xs)` or `filter(f, xs)` that a `for`, a comprehension or `list`, `sum` or `join` reads into the generator, loop or comprehension it means | `rustc_ast_lowering` |
| `lowering/iterables.py` | `list(x)`, `dict(x)`, `dict.fromkeys(xs, v)` and `yield from xs` into comprehensions and loops whose variables each record the code they stand for and whether it copies, hands out or reads the items, so the checker states a broken rule in the program's words, `(*xs, y)` into `tuple([*xs, y])` and `print(*xs)` into a `join` | `rustc_ast_lowering` |
| `lowering/async_loops.py` | each `async for` into a `while` that awaits `anext` and ends at `StopAsyncIteration`, dropping the iterator it made after the loop, and an async comprehension that is the whole value of an assignment, `return` or statement into that loop adding to a collection | `rustc_ast_lowering` |
| `lowering/builtin_lowering.py` | `format(x, spec)` into the f-string it means, the typed C functions that read a spec while the program runs, `ascii(x)` into a native call over `repr(x)`, `min` and `max` of three or more values into calls of two, and a set operation or comparison of `d.keys()` views into the same operation on `set(d)` | `rustc_ast_lowering` |
| `lowering/choices.py` | `a or b` outside a condition into `a if a else b`, with `a` kept in a temporary unless reading it twice is free and runs no code of the program | `rustc_ast_lowering` |
| `lowering/class_attributes.py` | each constant of a class body written as a `@property` that returns its value, before subclasses copy their base's methods, and each `Cls.NAME` read and each `self.NAME` read in `__init__` replaced by that value | `rustc_ast_lowering`, mypy `ClassVar` |
| `lowering/closures.py` | each nested `def` and lambda lifted into a function of its own that takes the variables it reads from the functions around it as its first parameters, its calls passing them and its other uses made into function values, as lambda lifting does, with the scopes of `syntax/scopes.py` | `rustc_ast_lowering` closures, Johnsson's lambda lifting |
| `lowering/contexts.py` | each `with` into the entry, a `try` that runs the exit on the exception path and a copy of the exit on every `return`, `break` and `continue` out of the body; the `__enter__` and `__exit__` of a class and each `@contextmanager` generator as plain functions; each `@asynccontextmanager` function written into the `async with` that enters it, around its body, and `aclosing(x)` as an `aclose` on exit | `rustc_mir_build::builder::scope` exit scopes, CPython `with` |
| `lowering/declared.py` | `x: T` without a value: the annotation moves to the first assignment of `x` that follows, so the borrow checker finds the paths that leave `x` unassigned | `rustc_ast_lowering` |
| `lowering/file_lowering.py` | `sys.stdin`, `sys.stdout`, `sys.stderr` and the `buffer` of each as hidden locals, `print(..., file=f)` and `f.writelines(xs)` as calls of `write`, and `for line in f` as a loop of `readline` | `rustc_ast_lowering` |
| `lowering/inherit.py` | each subclass given copies of its base's fields and methods, with the type arguments of a generic base in place of its type variables, each method compiled again for the subclass, `super().m()` turned into a hidden copy of the base's `m` and `super().__init__(...)` into the base's object unpacked into the subclass's fields | Rust's default trait methods, compiled for each implementing type; C++ class templates, whose member functions are instantiated only when used |
| `lowering/dataclass_init.py` | the `__init__` of a `@dataclass` that has a keyword-only field, a `default_factory` or a `__post_init__`, written from the fields, as the generated `__init__` of CPython's `dataclasses` | CPython `Lib/dataclasses.py` `_init_fn` |
| `lowering/key_arguments.py` | the `key=` of `sorted`, `min`, `max` and `list.sort` as a list comprehension of keys, a method such as `key=self.size` or `key=str.lower` as its call, and `key=d.get` over `d` as `d[k]` | `rustc_ast_lowering` |
| `lowering/patterns.py` | each `match` into an `if`/`elif` chain whose tests compare the subject or call `isinstance` and whose captures are assignments | `rustc_mir_build::builder::matches` |
| `lowering/stores.py` | `d[item.id] = item` with its key read first, and each statement that stores a name, `d[k] = item`, `self.last = item` or `xs.append(item)`, recorded with the place it stores into, so the error for a later use of the name writes the line that reads it back | `rustc_ast_lowering` |
| `lowering/templates.py` | each `str.format` and `str.format_map` call and `%` with a literal template rewritten into the f-string it means, its fields, and those inside a format spec, matched to its arguments or to the keys of one dict with CPython's messages, and a `*` width or precision as a field of the spec | CPython `Objects/stringlib/unicode_format.h`, `PyUnicode_Format` |
| `lowering/unpacking.py` | `a, *rest = xs` into one assignment per target, after a test that `xs` holds enough items, and `Reads`, which tells the rewrites here, in `lowering/choices.py`, `lowering/iterables.py`, `lowering/map_calls.py` and `lowering/stores.py` whether an expression may be written twice: not when it calls, reads a property or uses an operator that a class of the program defines as a method; and `JoinedLoops`, which reads `enumerate(zip(a, b))` and a `zip` of a `zip` as one loop over all their parts | `rustc_ast_lowering` destructuring assignment |
| `lowering/updates.py` | before inheritance: `__iadd__` and the other in-place operators of a class checked to return `self` at every end and written as methods that return nothing, with the mark that gives Python the object back | `rustc_ast_lowering`, Rust `AddAssign` |
| `lowering/walks.py` | a parameter that a function rebinds to a field or element of itself, as `node = node.after` while walking a structure, read through a local that borrows it, as `cur = node` first would, or for an `Any` through a copy that raises when it is changed in place | `rustc_ast_lowering` |

### `mir/`

MIR, its construction, the borrow checker and the passes over it (`rustc_mir_build`, `rustc_borrowck`, `rustc_mir_dataflow`, `rustc_mir_transform`).

| module | stage | modeled on |
|---|---|---|
| `mir/borrowck.py` | the borrow checker: walks each body with what `mir/moves.py` and `mir/reaching_loans.py` found at each point, and reports a use of a value that is moved or not assigned, a move out of a borrow, a change through a read-only borrow and an access that conflicts with a loan; the drop of an iterator whose generator has a `finally` or a `with` to run counts as a use of what it borrows, and a call that can enter an owned closure again is refused while a variable the closure captured and changes is borrowed | `rustc_borrowck/src/lib.rs`, its drop-liveness |
| `mir/reaching_loans.py` | which loans reach each point and which locals keep each of them: a forward dataflow where a local that takes a reference, an iterator or a lent result also keeps the loans behind it, and a loan ends when no live local keeps it | `rustc_borrowck/src/dataflow.rs` `Borrows` |
| `mir/moves.py` | which locals may be unassigned, moved or deleted at each point and which of their parts may be moved out: a forward dataflow that keeps the reason of each, with its note and fix, for the error at a later use | `rustc_mir_dataflow::impls` `MaybeUninitializedPlaces` |
| `mir/stoppers.py` | the borrow checker's errors that disappear when the calls of a `-> None` function that never returns end their path: the body is checked again with those calls cut, and the error gets the fix that annotates the function `-> NoReturn`; and the error for a function that can reach its end without a value | `rustc_borrowck` calls with `target: None` |
| `mir/module_changes.py` | the functions that change a module value, in place or through a local that borrows a part of it, without `global` in the function the program wrote, and the edit that declares every one a function leaves out in one line, `global A, B`; a value the program does not name itself, as a library's table, needs none | `rustc_borrowck` `static mut` checks |
| `mir/variants.py` | which optional, union, subclass and `Any` places may have changed since the program tested them: a forward dataflow that a test or an assignment of a known value clears and that a call, a drop, an `await` or a `yield` that may store another value sets, and the error for a use of the tested value after that | `rustc_borrowck` match guards |
| `mir/build.py` | typed AST → MIR: the locals a function starts with, its body from the first check to the last drop, `if`, `assert`, `return`, `yield` and expression statements, the two tables from each kind of statement and expression to its function, and the `Entries` that the modules below reach them by | `rustc_mir_build` |
| `mir/build_exprs.py` | the value of each kind of expression written into a place: constants, names, attributes, subscripts and slices, operators, comparisons, `and`, `or` and `if` expressions, and the name of a type | `rustc_mir_build::builder::expr::into` |
| `mir/build_assign.py` | assignments, swaps, `old, x.f = x.f, new`, which moves the old value out, tuple targets, `del` and augmented assignments | `rustc_mir_build::builder::expr::stmt` |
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
| `mir/check_bodies.py` | runs the borrow checker and the variant checker on each body, once over the program: `mir/changing.py` finds before it which lent values are changed, and the summaries are the same after it; where a borrow of an immutable value is in the way of a change, `mir/sharing.py` makes that variable a copy, and where a name must stand for a stored value or one still in use, `mir/pointers.py` makes it a pointer, and the body is checked with it | `rustc_borrowck::do_mir_borrowck` |
| `mir/changing.py` | a value a function lends that its caller changes: the arguments it may come from, and what those borrow from, borrowed to change it too, so the error for one that is read-only names it at the call | `rustc_hir_typeck` `convert_place_derefs_to_mutable` |
| `mir/rewrite.py` | a statement or terminator with some of its places or moves replaced: a local read through a pointer, renamed, or a move of another owner | `rustc_middle::mir::visit::MutVisitor` |
| `mir/pointers.py` | a local that is given a stored place, or a value whose first name is used again, as a pointer to that place; a new value it is also given lives in a hidden owner, and a move out of the name takes the value from its owner where a forward dataflow knows which one that is | rustc `ReferencePropagation` |
| `mir/sharing.py` | a local that only takes copies of stored immutable values, as `name = person.name` or a loop over texts does, reads them in place through a reference, so no text is copied while nothing changes it | rustc `ReferencePropagation` |
| `mir/copies.py` | a move of an immutable value that is borrowed, a field or element, or used again becomes a copy | Mojo implicit copies, moved on last use |
| `mir/drops.py` | each drop elaborated by what is initialized there: kept, removed, opened into fields or guarded by a flag; each edge into a cleanup block, an unwind or the end of a named handler that raised, pointed into a shared drop chain | `rustc_mir_transform::elaborate_drops`, `rustc_mir_build::builder::scope::DropTree` |
| `mir/summaries.py` | one summary of each function, for the facts that no signature states: which module values it reads and changes and which fields and module values it gives another value, through every call it makes, the functions its function values carry, the `__del__` its drops run and the `__str__` its f-strings run; which functions run as tasks, which generators run code when closed, which parameters are variables an owned closure captured, and whether another task can change a borrowed place while an `await` waits. The borrow checker only rejects with it | the summaries of Facebook Infer |
| `mir/chains.py` | the calls that lead from a statement to the function that changes a value, as notes of the error that a summary caused | `rustc_borrowck::diagnostics::explain_borrow` |
| `mir/lending.py` | where a lent result may come from: by the signature, every parameter and module value that can hold its type; by the body, the module value it is a part of, which needs `global` when a caller changes the result; and which locals of a body lead to its result | `rustc_borrowck` `universal_regions`, Rust lifetime elision |
| `mir/ranges.py` | deletes each `assert` of the MIR that a forward dataflow analysis proves: an `int` operation that cannot overflow, a divisor that is not zero, a list index that is in range because of a loop bound, a condition or an earlier check of the same index; a fact about `len(xs)` ends at anything that may change the list, and no fact is kept about a list that is a module value | rustc `ConstProp`, LLVM `CorrelatedValuePropagation` |
| `mir/bounds.py` | the facts `mir/ranges.py` keeps: sparse difference constraints `x - y <= c` over `int` locals, the `len` of a list and zero, searched for the tightest bound, eliminated when a variable changes, joined and widened at loop headers | Miné's octagon and difference-bound domains |
| `mir/dataflow.py` | forward and backward worklist solver, and liveness | `rustc_mir_dataflow` |
| `mir/conflicts.py` | the kinds of access the borrow checker tells apart, the message of each conflict with a borrow that is still used, and the edit for each: a key kept in a variable before its container is borrowed, a copy of an argument, a name read again after the statement in its way, or a field given its new value as its old one is taken out | `rustc_borrowck::diagnostics::conflict_errors` |
| `mir/origins.py` | whether a function that returns a part of a stored value may also return a new one: a walk back from its `return`s over the assignments that reach them, which picks between the fix `borrow[...]` and a copy | `rustc_mir_dataflow` reaching definitions |
| `mir/loans.py` | a loan and which places overlap it, which places each reference, iterator and closure may borrow from, and the order that drops an iterator before what it borrows | `rustc_borrowck::borrow_set`, `rustc_borrowck::places_conflict` |
| `mir/body.py` | places, operands, rvalues, statements, terminators, and what each reads, writes and moves | `rustc_middle::mir` |

### `resolve/`

Names, constants and the files of a program (`rustc_resolve`, `rustc_const_eval`, `ty_module_resolver`).

| module | stage | modeled on |
|---|---|---|
| `resolve/constant_arguments.py` | before the stages of the libraries that read a call at compile time: a module constant named in a call that a library's `literal_calls` picks, as `Field`, `Query` or `conint`, or as the default of a parameter or a class field, and operators over such constants, written as its value by `resolve/consteval.py`, so those stages read literals only; only for a program that imports a library with `literal_calls` | `rustc_const_eval` |
| `resolve/consteval.py` | module constants and default values, evaluated once at compile time | `rustc_const_eval` |
| `resolve/project.py` | the files of a program joined into one module before the front end reads it: each import of a project file read in CPython's import order, each file once, with the imports of other modules hoisted to the top, and a missing file, an import cycle that CPython breaks with `ImportError`, a name used in a file that does not define it and a type-only import used at run time rejected; `Project` holds the source and gives each run of the front end its joined tree | CPython `importlib` `_find_and_load`, rustc's module tree before name resolution |
| `resolve/decided.py` | the branches whose answer is known when a file is compiled, as each file is read: an `if` over `sys.version_info`, `sys.platform`, `sys.implementation.name`, `os.name` or a constant set from them keeps the branch that runs, a `try` that only imports keeps the imports typethon has or the body of its `except ImportError`, and the `else` of `if TYPE_CHECKING:` stands in its place | mypy `reachability.py` |
| `resolve/project_rename.py` | the walk over each file's statements that replaces a name imported from another file, and `mod.name` of an imported module, with the name of the definition, and gives a definition whose name another file also uses a name no source text uses, with the names each function, class and comprehension binds read from `syntax/scopes.py`; in the entry file, or a program of one file, a function, class or value named like a builtin gets such a name too, unless the name is a type or an exception, or the module reads it before the definition | `rustc_resolve` |
| `resolve/resolve.py` | which variable each name refers to: one walk over a stack of comprehension, handler, loop and branch scopes; a name used only inside one `if`, assigned first in each branch, is a variable of its own in each; a name of a tuple target that nothing reads, or that the same target stores again, as `_` in `for _, _, x in rows`, is one of its own at each place | `rustc_resolve` |

### `expand/`

Decorators and library forms expanded before validation (`rustc_expand`), and the libraries written in typethon added to the program (`rustc_builtin_macros`).

| module | stage | modeled on |
|---|---|---|
| `expand/library_definitions.py` | the libraries written in typethon added to the program: each `from itertools import chain` or `import itertools` is replaced by copies of the definitions the program names and those they use, renamed so none meets the program's names, with every position before line one so no message points into them | rustc's `std` crate, whose items a program reaches by `use` and which compiles with it |
| `expand/library_uses.py` | each use of a library name in the program written as the name of its definition: a call picks the definition for its arguments by the `overloads` of the library's record, and what the library's `Forms` make of a call, an annotation or a decorated function is written in its place; and `Names`, the name each definition gets | `rustc_builtin_macros` |
| `expand/library_imports.py` | which names of the program an import of a library written in typethon binds, and the errors for a name the library lacks and for one the program defines again | `rustc_resolve::imports` |
| `expand/library_source.py` | the `definitions.py` of a library read once: its imports, its definitions by name, the names a program may import, and the values it takes from the running CPython | `rustc_metadata::creader` |
| `expand/decorators.py` | before everything else: each decorator written in the program applied at compile time, the wrapper copied once per decorated function with `*args: P.args, **kwargs: P.kwargs` written as the function's own parameters and `func(*args, **kwargs)` as a direct call of the original, which is kept under a name of its own; a decorator's arguments, `nonlocal` variables and `func.__name__` become values written in place, `@functools.wraps(func)` and `ParamSpec` leave no trace, and a decorator that is only used this way is removed | C++ template instantiation, Rust `macro_rules!` expansion |
| `expand/enum_lower.py` | before the web stages: each method, `@property`, `@staticmethod` and `@classmethod` of an enum lifted into a function `Enum__name` after the class, `Enum.NAME = OTHER` aliases, the values of an enum with tuple, float or `__init__` values as one function per field that picks the member's constant, `len(Enum)`, `Enum["NAME"]` and `m in Enum` as constants and calls; a member stays a small integer | CPython `Lib/enum.py`, `rustc_ast_lowering` |
| `expand/flag_lower.py` | before the web stages: each `class P(Flag)` into a plain class that holds the int `value`, checks it as `Flag`'s default `STRICT` boundary does, has `|`, `&`, `^`, `~`, `in`, truth, `==`, iteration, `name`, `str` and `repr` as methods, each `P.NAME` read as `P(value)` and a loop over `P` as a list | CPython `Lib/enum.py` `Flag` |
| `expand/module_names.py` | before everything else: `import uuid`, `import typing as t` and `from datetime import datetime as dt` read as the names later stages know: each `uuid.uuid4` and `dt` in the program becomes the name `uuid4` or `datetime`, imported by `from`, and a name the program also defines is refused; `from time import sleep` of a library called through its module becomes `time.sleep`, and `import a, b` one import each | CPython `Python/compile.c` `compiler_from_import` |
| `expand/type_aliases.py` | after `expand/module_names.py`: a type alias of the module, `Kind = Literal["a", "b"]` or `Ids: TypeAlias = list[int]`, written out in each annotation that names it, so the library stages read the type itself; an alias of an `Annotated` stays, as its metadata belongs to a library; then a second name of a class, an exception or a tuple of them, `error = ParseError`, read as what it names wherever it is used | `rustc_hir_analysis` type alias expansion |
| `expand/typed_dicts.py` | before `collect_web`: each `class M(TypedDict)` into a `@dataclass(kw_only=True)` class with one field per key, a `NotRequired` key as `T | None`, a hidden `ttd_order` that holds which keys are present in the order they were set, and the methods that print, compare, count, iterate, read, set and remove them as a dict does; each site `Modes.keyed` names rewritten into a field, a call of one of those methods or a call of the class, and an `update` whose values are not free to work out late into a call of a method made for its keys | mypy `typeddict.py`, CPython `dict` |
| `expand/unused.py` | last of the stages before validation: the functions, classes and methods that a library added and nothing names, found by following names from the program's code, taken out, so no later stage works on them; `Expansion.called` holds the names that only the checker or the C of a library uses, and `Library.variants` the ones an argument picks | rustc's collection of mono items, `gcc -ffunction-sections` with `--gc-sections` |

### `validate/`

The shape of modules, classes and signatures (`rustc_ast_passes`).

| module | stage | modeled on |
|---|---|---|
| `validate/function_rules.py` | after `syntax.validate`: which functions may leave out the return annotation (`main` and `__init__` are given `-> None`, an extension module, a generator, a decorated, abstract or generic function keep the demand), and the `global NAME` statements of a function: checked, taken out and recorded for `resolve/resolve.py` | TypeScript return type inference, CPython `symtable` |
| `validate/syntax.py` | the order a module is validated in, which statements may stand at the top level and what each declares | CPython `Python/ast.c` |
| `validate/class_kinds.py` | what a top-level class is: an enum, an exception, a named tuple, a plain or a generic class, and the base it may have | CPython `Python/ast.c` |
| `validate/type_names.py` | the names a module gives to types: aliases, `NewType` and `TypeVar`, which functions are generic, and the protocols bound to type variables | `rustc_hir_analysis::collect` |
| `validate/constant_shape.py` | the values a constant of a module or a class may have, and which assignment builds a value when the module loads | `rustc_const_eval` |
| `validate/annotation_names.py` | the annotations of a module: the names of `typing` and `contextlib` that need an import, and a class named before its definition without `from __future__ import annotations` | CPython `Python/future.c` |
| `validate/raised_names.py` | the exception classes an `except` and a `raise` name | CPython `Python/ast.c` |
| `validate/library_constants.py` | each constant of a library's module, as `math.pi` or `sys.maxsize`, written as its value | `rustc_const_eval` |
| `validate/builtin_names.py` | the builtin names a program may use, and the error for a name that is not defined | CPython `Python/bltinmodule.c` |
| `validate/module.py` | `Module`, what validation read from the tree: its classes, functions, constants and values by name, and `settle`, which takes the failed items and the items that use them out of each of those tables | `rustc_resolve` module data, `rustc_errors` poisoned types (`ty::Error`) |
| `validate/generator_types.py` | the return annotation of a generator: `Generator[T]` and `AsyncGenerator[T]` read as `Iterator[T]` and `AsyncIterator[T]`, and the error with its fix for one annotated otherwise | CPython `Python/symtable.c` `ste_generator` |
| `validate/entry_guard.py` | the shape of the `if __name__ == "__main__"` guard: `main()` or `asyncio.run(main())`, once, at the end | |
| `validate/exception_classes.py` | an exception class with fields into a class whose objects a `raise` throws, with the text CPython keeps in `args` computed where the object is made, and in an extension module also the `repr` of `args`, from which Python gets the tuple | CPython `BaseException_new` |
| `validate/imports.py` | the modules and names a program may import, what to write for one typethon lacks, and the edit that moves an import out of a function to the top of the file | |
| `validate/markers.py` | the markers a class and its methods carry that only the checker of the source reads: `ABC`, `Protocol`, `@abstractmethod`, `@override` and `@name.setter` are erased, the abstract methods each class leaves are counted for the error at a call that builds it, a protocol becomes a type variable bound to it on each parameter that names it, and a setter becomes a method of its own | `abc`, `typing.Protocol`, mypy's protocol check |
| `validate/module_values.py` | module-level lists, dicts, sets and objects: which top-level assignments build a value when the module loads, `A, B = 1, 2` and `A = B = 0` as one assignment per name, the order they and what they call must be defined in, and the function that builds them all once before `main()`, whose locals become the static values every other function borrows read-only | CPython module execution; Rust `static` with a `LazyLock` |
| `validate/shared_attributes.py` | before `validate/syntax.py`: a class constant that code assigns through its class, `Counter.count += 1` or `cls.count += 1`, and one of a plain class whose value is computed, as `token = re.compile(...)` or `names = {}`, into a module value `Counter__count` the assigning function declares `global`, which the constant's property returns, or lends where the value is computed | CPython class attribute lookup |
| `validate/class_defaults.py` | in `validate/shared_attributes.py`, before those: a value in a class body that a method sets on `self`, refused with the edit that sets it in `__init__` | rustc's error for a field given a value in a `struct` |
| `validate/method_aliases.py` | in `validate/shared_attributes.py`: a second name of a method in its class body, `__repr__ = __str__`, as a copy of the method under that name, so a subclass that overrides one keeps the other | CPython class namespaces |
| `validate/exports.py` | `__all__`: its names read once, each checked to be bound by the file itself, as an imported module is, in a program that runs and to be one Python can take from an extension module, and the edit that takes a name out | CPython `import *` |
| `validate/class_shape.py` | class, enum, named tuple and exception shape: the fields, methods and decorators a class body may hold | CPython `Python/ast.c` |
| `validate/dataclass_shape.py` | the options of `@dataclass(...)`, each `field(...)` and the expression a `default_factory` makes | CPython `Lib/dataclasses.py` |
| `validate/special_methods.py` | what to write in place of each special method typethon does not have, the edit that deletes a `__ne__` that only negates `==`, and the three parameters of `__exit__` | CPython data model |
| `validate/spellings.py` | first of the package: forms with the same meaning written one way, so the later stages know one of them: `x.__class__` as `type(x)`, `super(C, self)` and, in a program without multiple inheritance, `Base.m(self)` as `super().m()`, and `-1` as one constant | `rustc_ast_lowering` |
| `validate/nested_classes.py` | before `validate/syntax.py`: each class or enum written in a class body moved before its outer class under its own name, and `Outer.Inner` read as `Inner` | CPython class namespaces |

### `middle/`

The typed program and the types and tables every later stage reads (`rustc_middle`).

| module | stage | modeled on |
|---|---|---|
| `middle/conversions.py` | builtin conversions such as `int`, `round` and `divmod`: the types each takes, the type it gives and the C that computes it, and `str` methods by name, read by the checker and the emitter | |
| `middle/contracts.py` | the fix that writes a contract into a signature: `inout[...]` or `own[...]` on a parameter its function changes or keeps, in every class that has the method, `borrow[...]` around a result that is a part of a parameter, and the type of a parameter, a result or a module table written without one | `rustc_borrowck::diagnostics::mutability_errors`, `rustc_hir_analysis` placeholder types |
| `middle/library.py` | what a library gives the compiler, as data: its typed C functions, the calls whose C it writes from their types, the functions, methods and types it adds, the distinct types it declares over a builtin type (`Distinct`), the names a program imports from it and how the program's uses of them are written alike, the constants, the rewrite of a function that uses it, the C headers it brings, in the order they are emitted, each a `Header` with the headers it needs, its link flags and the C that comes before it, the ones each of its types needs (`type_headers`), and the C its programs start with, the exceptions it adds and where they stand in the table (`Errors`), which classes of its source are handles shared freely or lend what they were given (`ClassRules`) and the types only its own source names; the `Stage`s it runs before validation, each in a `Phase`, over the `Expansion` they share, what it does after type checking, whether a program is one it serves, the modules whose imports its stages take out, the calls whose constants are written out (`LiteralCalls`) and what it adds to another library; for a module written in typethon, the file that holds its definitions, which definition a call picks for its arguments, the names that work in one form only and its `Forms`, which rewrite the program's calls, annotations and decorated functions through `Rewriting`; `Site`, what such a check may ask the checker; and `Libraries`, the table the driver hands to the checker and the emitter | mypy `plugin.py`, mypyc `irbuild/specialize.py` |
| `middle/natives.py` | typed C functions the compiler's own typethon source calls by name, with the types each takes and gives and the headers it needs, the indenting of its lines, and the parsing of that source into nodes placed at the code it stands for | `rustc_codegen_ssa::mir::intrinsic` |
| `middle/special.py` | the special methods a class may define, their parameter counts and result types, and which classes show, compare and order by a method of their own, read by the checker, the builder and the emitter | CPython data model |
| `middle/program.py` | the typed program: functions, classes and side tables, with the bindings `resolve/resolve.py` and the keys `lowering/lower.py` fill | `rustc_middle::ty` |
| `middle/format_spec.py` | f-string format specs written out in the code, parsed once for checking and emitting; `runtime/objects/format_spec.h` parses the others while the program runs | CPython `Python/formatter_unicode.c` |
| `middle/version.py` | the version of the running CPython as one number | |
| `middle/typed_keys.py` | the keys of a TypedDict and the names of the methods `expand/typed_dicts.py` writes for them | |
| `middle/types.py` | type model and the exception hierarchy; `LitT` and `NewT` are `Prim`s that compare equal to their base, so every stage below the checker sees `str` or `int`, `NeverT`, the result of a function that never returns, compares equal to `None` in the same way, and `refined_slot` is where the checker keeps the values and the distinct type; an `OpaqueT` is a type a library declares, whose `OpaqueRules` give its operators, comparisons, conversions, attributes, format spec, JSON, the base types a value stands for and the class of Python it crosses as (`PythonTwin`) as data; a `ClassT` carries the `ClassRules` its library gave it and a `CoroT` the C future it is, and `Exceptions` joins the exceptions of the language and the libraries with those of the program | TypeScript literal types, mypy `NewType` |

### `syntax/`

Helpers over the syntax tree (`rustc_ast`).

| module | stage | modeled on |
|---|---|---|
| `syntax/walk.py` | `walk`, `children`, `copied`, `Visitor` and `Transformer`: `ast.walk`, `ast.iter_child_nodes`, `copy.deepcopy`, `ast.NodeVisitor` and `ast.NodeTransformer` with the fields that hold nodes and the method of each node class looked up once per class; the nodes of a function without those of the functions inside it, and the parent of each node; `Written`, the mark of a node that stands for code of the program, which a copy shares | CPython `Lib/ast.py` |
| `syntax/scope_renames.py` | every use of a parameter or local in the written source, with the nested functions and comprehensions that read it and the calls that pass it by keyword, under a new name; it tells whether each such call was found | `rustc_resolve` ribs |
| `syntax/method_names.py` | the edit for a method kept in a variable that is only called, as `push = out.append` or `find = re.compile(p).match`: the method written at each call | clippy `redundant_closure`, the other way round |
| `syntax/unconditional.py` | whether a statement of the written source always reads a name or a field, not only on one side of an `and` or in a lambda, and the line `assert x is not None` to put before it | clippy `option_unwrap_used`, the other way round |
| `syntax/branches.py` | an `if` or `elif` of the written source whose test has one answer, replaced by the branch that runs, and a statement taken out of its block | clippy `needless_bool` |
| `syntax/rebinding.py` | which uses of a name in the written source read the value one assignment, `for` or `with` gives it, found in the source text because lowering has changed the tree, with the f-strings that hold it rewritten and compared as trees; no answer where a loop, a branch, a nested function or `global` reads both values; and a new name that neither the function, the module nor `builtins` has | `rustc_resolve` ribs |
| `syntax/scopes.py` | which names a function, lambda, class or comprehension binds and how (parameter, assignment, `:=` in a comprehension, `del`, handler, `match` capture, definition, loop target), as a table of scopes built in one walk; which scope a name read in one refers to; and the visitors that rename or hide names by scope | CPython `Python/symtable.c` |
| `syntax/contracts.py` | the contract written in an annotation, `inout[T]` or `own[T]` of a parameter and `borrow[T]` of a result, and the type inside it; the only reader of a written contract, which takes `borrow` off each result before the other stages read it | `rustc_ast::ast::BindingMode` |
| `syntax/annotation_parts.py` | the parts of a written annotation: the name a subscript is of, the type and the metadata inside `Annotated[...]`, which only this module unwraps, the members of a union and their source text in the order written, the type inside a quoted annotation, and the type arguments and type variables of a generic one | `rustc_ast::util` |
| `syntax/import_forms.py` | `from re import compile as rx` and `import re as regex` written as `re.compile` and `re` in every scope that does not define the name again, with a mark on each `re` it writes that keeps it apart from a variable of that name, and before that a mark on each name of the program that is spelled as a module it did not import whole, so `reads_module` tells a library which `random` is the module; over the table of `syntax/imports.py` | CPython `Python/compile.c` `compiler_from_import` |
| `syntax/imports.py` | the import table: each imported name with the name it binds, the module and member it stands for and its statement, the removal of names from their statements, and whether a module or a name is imported | `rustc_resolve::imports` |
| `syntax/substitution.py` | names replaced by the expressions they stand for, as the parameter of a `map` lambda, a decorator's variables, the `cls` of a class method, a capture in a `match` guard and a name of a nested comprehension target are, except where a comprehension, lambda or nested function binds the name again | `rustc_resolve` ribs |
| `syntax/compile_time.py` | an expression of literals, `str` methods and builtins evaluated when the program is compiled, for `generate_unique_id_function` and the default a `PlainSerializer` writes in a schema | `rustc_const_eval` |
| `syntax/arguments.py` | the parameters a function declares, with their defaults, and the one binder of a call: `bind` gives each parameter its argument, with what is left for `*args` and `**kwargs`, or says what does not fit (too many, missing, unknown name, given twice, a `**` nothing takes), and each caller words its own error; and a default written in place of each argument left out | CPython `Python/ceval.c` `initialize_locals` |
| `syntax/comprehensions.py` | the parts of a comprehension a stage writes: a loop that binds one name to each item, and a pair of names to bind | `rustc_ast::util` |
| `syntax/new_nodes.py` | the nodes the compiler writes, each placed at the code it stands for: a name read or stored, a call, an attribute, an assignment, a display of constants, an f-string and an import | `rustc_expand::build` |
| `syntax/flow.py` | whether control passes the end of a block, the loops that never end, the first `return` of a function, and the `yield`s that stand in a `try` with handlers | `rustc_passes::liveness` |
| `syntax/statements.py` | what a statement is and does: the names, places and value of an assignment, the call it makes, the item it yields, the classes a handler catches and the docstring of a body; the line of a module where new statements go; and a rewrite applied to each statement of a block | `rustc_ast::util` |
| `syntax/names.py` | the names a tree reads and stores, the attributes it names, the words in a text, and a name that is not taken yet | `rustc_ast::util` |
| `syntax/declarations.py` | the functions and classes a tree declares, by name and by decorator, and the annotated fields of a class | `rustc_ast::util` |
| `syntax/calls.py` | what a call calls, by name or by method, and the arguments it is given, by position and by keyword | `rustc_ast::util` |
| `syntax/expressions.py` | what one expression is, read from its shape alone: a literal and its value, a display and its items, a dotted name, an access path, a test, the branches of an `if` expression, and whether two expressions are the same | `rustc_ast::util` |
| `syntax/astutil.py` | where a node stands and the code it stands for: `placed` puts a node the compiler made at the code it replaces, `source_text` prints that code and `tree_text` the node itself; the order of nodes in the source; and the marks a node carries, as that of a coroutine. It is the only module that calls `ast.copy_location` and `ast.unparse` | `rustc_span` |

### `diagnostics/`

Errors, their codes and the explanation of each (`rustc_errors`, `rustc_error_codes`).

| module | stage | modeled on |
|---|---|---|
| `diagnostics/errors.py` | `CompileError` and its diagnostics: code, span, notes and fix, printed as text or JSON | `rustc_errors` |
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
   exception hierarchy in `middle/types.py`; `syntax/` holds the helpers over the syntax tree every stage reads. Rejections are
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
   `mir/dataflow.py`) and rejects use after a move, changes through a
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
   transform does; closing it jumps to that `yield`'s unwind edge with `GeneratorExit` raised, which no handler
   catches, so the drop tree drops what is initialized there, as CPython's `gen_close` does.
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
   methods, arithmetic, builtins, substring search, float formatting, `bytes` and files, then `core/extension_errors.h` and `core/extension.h` for extension modules
   and `objects/unicode.h` for the Unicode tables. `aio/tasks.h`, `aio/pool.h` and `aio/loop.h`, the single-threaded event loop, and
   `aio/coroutines.h`, the coroutines that run on it, are emitted only for a program with an `async def`: tasks, a first-in first-out ready queue, timers in a binary heap, `kqueue` or `epoll`
   readiness, SIGINT and SIGTERM through a self-pipe and a small thread pool for blocking calls, as asyncio's
   `_run_once` orders them. `aio/streams.h`, `aio/listen.h`, `aio/signals.h` and `aio/children.h` follow only where the generated C calls them. `objects/list.h`, `objects/set.h` and `objects/sort.h` hold the per-type list, set and sorting functions as C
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
   does not declare free-threading support, and a panic is taken out of the runtime before any Python code runs, so
   a call made from `sys.stdout.write` or from another thread never sees another call's panic.
7. `codegen/stub.py` writes `NAME.pyi` next to the module, as mypy's `stubgen` does: each public function and class with
   the types Python passes, without `inout` and `own`, so a type checker such as mypy, pyright or ty checks the caller.
8. A module with a FastAPI `app` becomes a server. `libraries/fastapi/collect.py` takes the app, its routers and decorators out of the module,
   and the other stages of `libraries/fastapi/` write ordinary typethon functions in their place before the module is validated: one
   per route, a copy of its handler, and the classes of `libraries/fastapi/prelude.py`. So the checker, the borrow checker and the drops
   treat a handler as any other `async def`. `libraries/fastapi/answers.py` gives each `$native_web_...` call its C, `runtime/server/web.h` holds the state of
   one request and `runtime/server/form.h` reads forms, and `server/http.h` runs each request's coroutine inside its connection's task. The answer of a route with a dependency that ends after it is sent before that end, and when the coroutine then waits, the socket moves to a new connection, so the client's next request does not wait for it. A `return StreamingResponse(...)` in a route function is not collected: `libraries/fastapi/stream.py` writes it into the handler as `await` of the head, of each chunk and of the end, so the connection sends each chunk as the generator makes it, and `server/stream.h` reads the socket meanwhile, so a client that leaves cancels the coroutine at its next `await` as Starlette's task group does. A route that yields is written the same way by `libraries/fastapi/generators.py`; for server-sent events `server/stream.h` also sends the keep-alive comment `: ping` after `ping_every` without a chunk, a timer on the connection's task that `runtime/server/sse.h` arms. A `StreamingResponse` anywhere else, or in a program with middleware, is still collected before it is sent.
9. `backend.py` is a PEP 517 build backend, as maturin is for PyO3: it compiles the files `[tool.typethon] modules`
   lists and packs them with the rest of their package into a wheel, or the sources into an sdist. `importer.py` builds the same
   files when Python imports them.
