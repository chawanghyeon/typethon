# The compiler in Rust

The plan that moves the compiler from Python to Rust and libraries out of the compiler, decided on 2026-12-31. The Concept in
`CLAUDE.md` holds the rules.

## Why

About 150,000 lines of the compiler are Python, and 61,000 of them serve single libraries such as FastAPI and pydantic. Measured on an
Apple M3 Pro: building `print(1)` takes 0.57 s, checking four real programs of about 1,000 lines 2.2 to 6.6 s, and the whole test suite 11.6
minutes. Of the time of the suite, 59 % was the compiler, 21 % running programs and 19 % the C compiler.

## Who writes what

| part | language |
|---|---|
| the compiler | Rust, with a parser of Python that exists, such as the one of ruff |
| lists, dicts, sets, texts, JSON, CSV, HTTP and the rest of the standard library | typethon |
| calls of the system, values that cross to Python, cryptography, the tests' own tools | Rust |

`list[T]` is typethon because its code is made for each `T`, which a compiled Rust library does not know. It needs commands that take, read,
write and free raw memory. Only the standard library may use them. Rust opens `unsafe` to every program; typethon does not, so a memory error
can only come from the standard library, the compiler or a called C extension. No C is written by hand. Stage 2 measures what makes machine code: Cranelift, LLVM, and C as text.

## Speed is part of the design

Each cause of today's slowness has one answer, and none of them is added later:

| cause today | answer |
|---|---|
| each program analyses its libraries again | a library is checked and compiled once and stored, as rustc's `rlib`; a generic function is stored as checked MIR |
| the compiler runs in Python | Rust, with trees in arenas named by numbers |
| each program compiles the text of the runtime | the runtime is compiled once and linked |
| a changed line compiles everything again | the code of a long program is cut into units stored apart; a caller reads only the signature of what it calls |
| the tests start one compiler for each program | one process checks all programs, and each test covers one rule |

A stage is not done while it misses its times. The times are measured at every stage and written here.

## Structure

One Cargo workspace. A crate uses only the crates named beside it; `cargo xtask check` compares each `Cargo.toml` with this table.

| crate | what it does | may use |
|---|---|---|
| `compiler/diagnostics` | errors, codes, fixes, places in the source | nothing |
| `compiler/syntax` | the parser, and trees in arenas named by numbers | diagnostics |
| `compiler/types` | types, signatures, the tables that later stages share | syntax |
| `compiler/resolve` | names and the files of a program | types |
| `compiler/declare` | what each file declares: classes, signatures, imports and written types | types, resolve |
| `compiler/check` | the type of every expression | types, resolve, declare |
| `compiler/mir` | the control-flow form, its construction and passes | types |
| `compiler/borrow` | ownership and borrows over that form | mir |
| `compiler/codegen` | machine code from that form | mir |
| `compiler/store` | the machine code of each unit, kept on disk | types, mir |
| `compiler/driver` | runs the stages in order | all above |
| `compiler/cli` | the command line | driver |
| `sys` | the system, the border to Python, cryptography; linked into programs | nothing |
| `xtask` | the checks of this page and the tests | driver |

`library/` holds the standard library in typethon, one folder for each module. `tests/` holds programs and their expected output.

## Limits that hold from the first commit

| limit | value | checked by |
|---|---|---|
| paths through a function | 10 | xtask |
| statements in a function, arguments, nested blocks | 50, 5, 4 | xtask, clippy |
| lines in a file | 500 | xtask |
| `unsafe` | only in `sys`, and raw memory only in `library/` | `forbid(unsafe_code)`, the compiler |
| `unwrap`, `expect`, `panic!`, `todo!`, a cast that may lose digits | none in `compiler/` | clippy, as errors |
| `#[allow]`, changeable globals | none | clippy, xtask |
| the name of a library or of a test in `compiler/` | none | xtask |
| the same piece of code twice, a public item nothing uses | none | xtask |
| a package from outside | only those of `deny.toml`, with the reason and license | `cargo deny` |
| the time of each step and of the tests | the tables below | xtask |

The limits stand in `limits.toml`, `clippy.toml`, `deny.toml` and the `[workspace.lints]` of `Cargo.toml`. Once stage 1 is done an agent does
not change them, nor the crate table: `.claude/settings.json` refuses the edit, and the check fails when a limit is looser than at the tag
`limits`. Code that breaks a limit is split. If that is impossible, the case is written under Questions and left to the user.

`cargo xtask check` is the one command, and the commit hook runs it. Every check runs on this machine and none on a server. Linux is checked in
the local container once at the end of each stage.

## The speed of development comes first

The time from an edit to its answer is a limit like the others: `cargo xtask check` prints the time of each part and fails when one is over.

- The crates are small and a change builds only the ones that use it. A crate that slows the build is split.
- One process runs all tests on four workers. A test reads its expected output from a file, and starts neither CPython nor a program where a
  check of the compiler is enough. Programs that run are linked into a few executables.
- A test that passed runs again only when something it read has changed.
- A test that covers nothing another one leaves out is not added.
- A commit runs every program. Those of `tests/new` are compiled as they are shipped, with `-O2`, and those of the older compiler with `-O0`,
  because three quarters of the time went to optimizing them. `cargo xtask tests` compiles all with `-O2` and runs before each push.

## Stages

A stage starts when the one before it meets every point.

The Python compiler is read for what programs need, and never copied: each part is designed again for the structure of this page. A difference
from it is judged by the seven rules and by what CPython prints, not by what it did.

1. **The frame.** The workspace, the crates with their borders, every limit with a test that breaks it and is refused, and the hook. The
   Python compiler is frozen: only wrong results and memory errors are fixed.
2. **The smallest language.** Functions, `int`, `float`, `bool`, `if`, loops, `print`, a program and a module that Python imports. The way to
   machine code is chosen by its measured build and run time.
3. **The language.** Classes, `T | None`, unions, enums, `match`, ownership, borrows, generics, exceptions, generators, closures, `async`, and
   lists, dicts, sets and texts in `library/`. Errors need not be those of the older compiler: a program of `tests/ui` that is accepted must print what
   CPython prints, and one that is refused must break one of the seven rules, with an error that names the place and the cause, and with a fix,
   where it has one, whose program compiles and prints what CPython prints. The user decided this on 2027-01-01, because the design of this
   compiler refuses less and finds other causes, and matching old errors makes no program safer or faster.
4. **Python packages.** A module calls installed packages such as numpy, and checks each value that comes back.
5. **Libraries.** The standard modules that today's compiler has, in `library/`, the ones most programs use first. Writing code from a class, as
   pydantic and FastAPI need, changes the language: its design with examples goes under Questions, and the user decides before it is built.
6. **The end of the old one.** The tag `python-compiler` keeps it. Then the Python compiler, `runtime/`, and every test tool, benchmark tool and
   script in Python or C are deleted. What is left in Python syntax is typethon: `library/`, tests, benchmarks and examples. FastAPI and
   pydantic do not hold this stage up.

| point | today | stage 2 | stage 3 | stage 6 |
|---|---|---|---|---|
| build `print(1)` | 0.57 s | 0.15 s | 0.15 s | 0.15 s |
| check 1,000 lines | 2.2 to 6.6 s | 0.05 s | 0.1 s | 0.1 s |
| build after one function changed | 2.5 to 9.2 s | | 0.5 s | 0.5 s |
| the compiler built again after one edit | none | 3 s | 5 s | 5 s |
| the check of a commit | 0.7 to 7 min | 10 s | 15 s | 20 s |
| all tests, nothing kept | 11.6 min | 30 s | 60 s | 120 s |
| programs of `tests/run` and `tests/ui` in the stage's part that pass | | all | 95 % | 95 %, each other one with its reason |
| reports of the memory checkers | 0 | 0 | 0 | 0 |
| `bench/` against today's compiler | | | at most 5 % slower | at most 5 % slower |

The times are goals nobody has measured yet. Where the output of a program may differ by rule 6, its expected output is written again and the
difference is listed; no other expected output changes. The output of CPython is stored beside each program, so the tests do not start CPython.

## State

| stage | state | measured |
|---|---|---|
| 1 | done | the check of a commit 0.2 s with nothing changed, 2.4 s after an edit of `xtask`; 17 examples in `tests/limits`, each refused |
| 2 | done | an edit of the compiler and its build 0.64 s, a small program built 0.06 s, 1,000 lines checked 0.003 s, all tests 2.5 s, the check of a commit 1 to 3 s, build folder and cache 1.1 GB; `cargo xtask linux` passed |
| 3 | done | measured on 2027-01-02, see "Stage 3" |
| 4 | done | [package-calls.md](package-calls.md) lists what works. Measured on 2027-01-02: a small program built 0.11 s, 1,000 lines checked 0.03 s, a build after one edit 0.18 s, the compiler built again 1.5 to 2.5 s, the check of a commit 14 s, all tests 59.8 s with a busy machine and up to 64.7 s before, build folder and cache 2.1 GB after a cleanup. 19 of the 20 benchmarks take at most 1.03 times the older compiler by seven runs; `tree` gives 1.06, in its known spread. `cargo xtask linux` passed, with click, typer and numpy of Ubuntu |
| 5 | under way | see "Stage 5" |

### Stage 5

| module | what differs from CPython |
|---|---|
| `math` | an integer result past 64 bits raises `OverflowError`; `gamma` and `lgamma` may differ in the last digit, because the C compiler of CPython joins a product and a sum into one step on some processors |
| `itertools` | `tee` is refused, as its parts share one iterator; `starmap` takes pairs; `product`, `chain` and `zip_longest` take inputs of different types up to three or four, and more of one type; a group of `groupby` keeps its items after the next group is asked for; `count` stops at 64 bits |
| `heapq` | `merge` reads one item at a time from two inputs, and the whole of each from more, or with `key=` or `reverse=` |
| `statistics` | `mean`, `median`, `quantiles` and the variances of ints have the type `int \| float`; `geometric_mean`, `harmonic_mean`, `correlation`, `NormalDist` and weights are missing |
| `string` | `Formatter` is refused |
| `functools` | `cache` and `lru_cache` decorate a typed function of the top level; an argument given by position and the same one given by name are one key; `lru_cache` keeps only results that never change, and `cache` lends one that can; `typed=`, `cached_property` and `singledispatch` are missing; a `partial` of a builtin or a class binds by position only |
| `operator` | `itemgetter` and `attrgetter` take up to six names or positions, and stand where the type of the function is known, as in `key=` |
| `collections` | a `Counter`, `OrderedDict` or `defaultdict` does not stand where a `dict` is expected, as Rust keeps `BTreeMap` apart from `HashMap`, and `dict(x)` makes one; reading a missing key of a `defaultdict` changes it, so a parameter that is read by key is `inout`; a `defaultdict` prints the class of its values as its factory; `ChainMap` takes up to three tables and owns them, and `new_child` and `parents` take over the old one; `namedtuple`, `UserDict`, `UserList` and `UserString` are refused with what to write |
| `random` | the numbers are those of CPython for the same seed; a seed is an `int`; `SystemRandom`, `getstate` and a class that extends `Random` are missing |
| `sys`, `input` | `stdin`, `stdout` and `stderr` are read as handles of one shared buffer, as `std::io::stdout()` of Rust, so a program stores them and hands them over but never replaces them; `buffer` keeps the order of the program; `version_info` is that of CPython 3.14; `exc_info`, `modules`, `path`, `executable` and `setrecursionlimit` are missing |
| `time` | `struct_time` is a class of nine numbers, not a tuple, so it is read by name, position and loop and has no slices; `strptime` knows the directives of CPython 3.14; the clocks of `clock_gettime` are missing; `sleep` in an extension module holds the lock of the interpreter |
| `json` | a value that JSON has no form for is refused when the program is compiled, unless `default=` takes it; text read into a typed variable, also of a `TypedDict`, is checked as it is read, and the error lists every place that does not fit; `cls=` and `JSONEncoder` are refused with what to write; an integer past 64 bits raises `OverflowError`; `partial(json.dumps, ...)` is refused |
| `os`, `os.path` | `os.environ` is an object over the variables of the process, so a program changes it without `global`; in an extension module a change goes through the `os.environ` of the Python that imports it, which both then see; a path is a `str` or any object with `__fspath__`, which a class of the program may define and `os.PathLike[str]` names; `os.walk` lends the lists of a folder, so a loop prunes the walk by changing them and copies one that it keeps; a name that is not UTF-8 raises `OSError`; `os.fork`, `os.popen` and `os.spawnv` are refused with what to write |
| `pathlib` | `Path` and `PurePath` are two classes that share their methods, and neither is a base of the other, so a parameter for both is annotated `str \| os.PathLike[str]` and `PurePath(p)` makes one of the other; `p.walk()` lends the lists of a folder as `os.walk` does; `glob`, `rglob` and `iterdir` give their paths one at a time in the order of CPython 3.14; an extension module takes and gives a `Path` as the `Path` of Python, through the methods `sent_out`, `read_in` and `is_outside` that a class of the library writes for that; `copy`, `move` and `from_uri` are not there yet |
| `tempfile` | `NamedTemporaryFile` and `TemporaryFile` give the same `TextIO` or `BinaryIO` as `open`, which removes its file when it ends; a folder is removed without following a link, and one whose permissions stand in the way is opened up first, as in CPython; `mktemp` and `SpooledTemporaryFile` are refused with what to write |
| `shutil` | a function that gives back its `dst` gives the type it was given, or a text where it made the path; a folder is removed as CPython 3.14 removes it, with its errors; `onexc`, `onerror`, `dir_fd` and the archives are refused |
| `glob`, `fnmatch` | `iglob` reads each folder when the loop gets there, as in CPython; patterns and paths are `str` only; `translate` is refused, as its answer is the text of an expression |
| `io` | `StringIO` and `BytesIO` extend `TextIO` and `BinaryIO`, so a function that takes a file takes them too; `IO[str]` and `IO[bytes]` are those two types; `getbuffer` is missing, as there is no `memoryview` |
| `contextlib` | `redirect_stdout` takes a `StringIO` or a UTF-8 file, and what is printed stands in it at once; the buffer is read by its own name or the one after `as` inside the block; what `closing` is given is read by the name after `as` until the block ends; a module has no `redirect_stdout`, as its caller redirects it; `aclosing` and the base classes are missing |
| `csv` | a reader or a writer works on what it was given and only borrows it, so it stays in the variable it is given to, and the file is not read while the writer is used again below; `DictReader` gives `dict[str, str]`, so a row with more values than names, or with fewer and no `restval`, raises `csv.Error` with what to write; reading with `QUOTE_NONNUMERIC` raises `ValueError`; `Sniffer`, `QUOTE_STRINGS` and `QUOTE_NOTNULL` are refused |
| `datetime` | a `datetime` is no `date`: write `now.date()`, which `check --fix` does; `tzinfo` stands for `timezone \| ZoneInfo`, and a program does not extend it; `datetime`, `time` and `strptime` read and write what CPython 3.14 does; the local zone is that of the system |
| `re` | `m.group(1)` is a `str \| None`, and `m[1]` a `str` that raises where the group took no part: `check --fix` writes the one a place needs; the written type decides what `findall`, `split` and `m.groups()` give, as in `pairs: list[tuple[str, str]] = re.findall(...)`, and a pattern that does not fit it raises; a pattern without back references or look-around runs in linear time; `\N{...}`, `re.LOCALE` and `re.DEBUG` are refused |
| `decimal` | written in typethon over numbers of any length; a `Decimal` of up to 18 digits is computed with one `int`; compared with CPython over 30,000 random pairs, eight roundings and twelve precisions; `sum(prices)` needs its start, which `check --fix` writes; `exp`, `ln`, `log10`, a power that is no `int`, flags and traps are refused; each task of `asyncio` has a context of its own |
| `subprocess` | written in typethon over four natives: start a child, wait for it, ask which pipes are ready, and make one not block; `text=True`, `encoding=` or `errors=` written in the call makes it `Popen[str]` and `CompletedProcess[str]`, else `bytes`; `e.output` of a failed command is `str \| bytes \| None`; reading `stdout` that was not captured raises `ValueError` where CPython gives `None`, and `communicate()` gives an empty value for a stream without a pipe; a program whose own output has no reader any more ends by `SIGPIPE`, as before, while a closed pipe to a child raises `BrokenPipeError`; `preexec_fn` and `pass_fds` are not there yet |
| `argparse` | written in typethon over the one class `Namespace`, whose fields are `Any` and enter a typed variable, as `size: int = args.size`; what a library puts into an `Any` may be a value of any type, such as the `Path` of `type=Path` or the function of `set_defaults(func=...)`; a field that is used without a type gets a help that writes that line; help and errors have no colours; `FileType`, `parser_class=` and an `Action` class of the program are refused |
| `signal` | `signal.signal` takes `SIG_IGN` or `SIG_DFL` and no function, because a handler would change values that the code it interrupts holds; it returns the handler that was there |
| `KeyboardInterrupt` | a program that names it hears Ctrl-C: the handler only sets a flag, which each turn of a loop of the program and each call that waits for the system read, and the exception is raised there; `asyncio.run` cancels its main task first; a second Ctrl-C before the first one is heard ends the program, and one that no handler catches ends it by the signal after its traceback. A program that does not name it is ended by the system at once, as one in Rust is, so its `finally` blocks do not run. In an extension module Python hears Ctrl-C |
| `asyncio` streams, children and signals | `library/_loop.py` registers each file with `kqueue` or `epoll` once, for changes in both directions, as Go's netpoller and tokio's driver do, so a read or write that finds nothing costs no second call; a child's end (`pidfd`, `EVFILT_PROC`) and a signal (`signalfd`, `EVFILT_SIGNAL`) are files of the same kind, and names are looked up in a thread that writes its answer into a socket. `get_extra_info` takes its name written out, and gives `peername` and `sockname` as `(host, port)`. 40,000 echoed lines over 20 connections take 0.26 s where CPython 3.14 takes 0.52 s. An error of a task that nobody reads, and one of a connection's handler, are written to stderr. TLS of `open_connection(ssl=...)`, `shield`, `wait`, `as_completed`, `Future` and `to_thread` are refused with what to write; an extension module, which runs on Python's loop, has none of these streams yet |
| `importlib.metadata`, `importlib.resources` | in an extension module `version(name)` and `files(package)` ask the Python that imports it; a program runs without the packages of Python, so there they are refused with the constant or the `Path(__file__).parent` to write |
| exceptions of a library | one that leaves an extension module is an object of Python's own class, as `json.JSONDecodeError` or `urllib.error.HTTPError`, also where Python knows the class by an older name only, as `re.error`; a field that Python cannot be given, as the `headers` of an `HTTPError`, is left out of it |
| `fractions` | written in typethon over `int` of 64 bits; a class with `__floor__`, `__ceil__` or `__trunc__` is taken by `math.floor`, `math.ceil` and `math.trunc` |
| `tomllib` | written in typethon; the result is an `Any`, whose dates and times are values of `datetime` and enter a variable of that type |
| `configparser` | written in typethon; `fallback=` may be of any type, so the result is `str \| T`; a section read with `cfg["name"]` is a copy, and a change is written to the parser; `ExtendedInterpolation`, `converters=` and `allow_no_value=` are missing |
| `html`, `html.parser`, `shlex`, `stat`, `keyword`, `calendar` | written in typethon, with the tables of CPython 3.14 |
| `ipaddress` | written in typethon over four words of 32 bits; `int()` of an address above 64 bits raises `OverflowError`; `ip_network(...)` is `IPv4Network \| IPv6Network`, so `in` works on it and a loop over its hosts needs the class by name |
| `difflib` | written in typethon; `HtmlDiff` and `diff_bytes` are missing |
| `hashlib`, `hmac`, `secrets` | the digests are plain Rust in `sys/src/digests/`, with the SHA-256 instructions of arm64; a hash keeps its state, not the data it was fed; `scrypt` and `secrets.SystemRandom` are missing |
| `binascii`, `base64` | written in typethon, as CPython 3.14.8 reads padding; `uu` and quoted-printable are missing |
| `uuid` | written in typethon over four words of 32 bits; `.int` raises `OverflowError` above 63 bits; `uuid1` and `uuid6` use a random node |
| `struct` | written in typethon; a format may be any text, and its layout is kept as CPython keeps it; the written type decides what `unpack` gives, as `row: tuple[int, bytes] = struct.unpack("<I4s", data)`, and without one each value is an `Any`; an unsigned number above 63 bits raises `OverflowError` |
| `zlib`, `gzip` | over the zlib of the system, which every program links and only those that use it load; a file is a counted stream, so `GzipFile(fileobj=buffer)` shares the buffer as CPython does, and a gzip file is read and written in pieces; `io.TextIOWrapper` takes any binary file |
| `zipfile`, `shutil` archives | written in typethon; stored and deflated members; a class cannot extend `ZipFile` with its public signature; `Path` and `PyZipFile` are missing |
| `tarfile` | written in typethon; plain and gzip archives, read and written in pieces; `members=` takes a list; bzip2, xz and zstd raise `NotImplementedError` |
| `warnings` | written in typethon; a warning names the line of the program that called `warn`, as Rust's `#[track_caller]` does; `stacklevel` is 1 or 2; in an extension module each warning goes to Python's own `warnings`, whose filters the caller sets |
| `traceback` | `format_exc`, `print_exc`, `format_exception`, `print_exception` and `format_exception_only`; a program that imports it, or `logging`, keeps with each exception it catches the file, line and function of up to 32 calls, and any other program pays nothing for it; the lines of source and the `^^^` marks are left out |
| `logging`, `logging.handlers` | written in typethon; the compiler checks a template such as `"%d items"` against its arguments and works the message out only where the level of the logger lets it through; a handler or filter of the program is a class of its own or a function; `logging.exception` and `exc_info=True` stand in the `except` block whose exception they show; in an extension module each record goes to Python's own `logging`, which the caller sets up |
| `pprint` | written in typethon over the walk that `json.dumps` uses, so the layout is picked by the type of each value; keys of several types are ordered by type and then by value; a dataclass with a subclass in the program is shown by its `repr`, on one line; a value cannot hold itself, so `isrecursive` is always False |
| `errno` | the numbers of macOS and of Linux as constants; `errorcode` lists them by number, where CPython lists them in the order of its source |
| `socket` | written in typethon over the calls of the system, one native each; a deadline is kept with `poll`, as CPython keeps it; `accept`, `getsockname`, `getpeername` and `recvfrom` give `(host, port)` and raise `NotImplementedError` for a socket that is not `AF_INET`, as their result has one type; `getaddrinfo` gives a union of both shapes, whose items are read as `address[0]`; a host name must be ASCII |
| `contextvars` | a variable keeps values that never change, as each task is given them; a task shares the values of the one that starts it and copies none before it sets one; the context of `decimal` is one of these values, as in CPython |
| `atexit` | `register` binds its arguments as `partial` does; the calls run after the traceback is printed and before the module values end; `unregister`, `@atexit.register` and the use in an extension module are refused with what to write |
| `urllib.parse` | written in typethon after the newest CPython, where an empty query or host that is written stays apart from one that is missing; addresses given as `bytes` are refused with the `decode` to write; the value a field of `urlencode` holds is taken apart by its type |
| `mimetypes` | the tables of CPython; the module's own tables, as `types_map`, are asked through its functions, and a `MimeTypes` holds tables of its own |
| `platform`, `getpass`, `inspect`, `webbrowser` | `platform` asks the system and names CPython as the implementation; `inspect` has `cleandoc` alone, as the types of a program are known when it is compiled; `webbrowser` starts the commands of `BROWSER` or the one of the system |
| `codecs`, encodings | utf-8, utf-8-sig, utf-16, utf-32, ascii, latin-1 and cp1252, under every name CPython has for them, also for `open`; any other name raises `LookupError`; a reader or writer over a file is `io.TextIOWrapper` |
| `http`, `http.client`, `ssl` | plain and TLS connections, tunnels, kept connections, chunked and counted bodies read whole, by size or by line, with CPython's errors; a body to send is a text, bytes or a binary file; TLS is the client's side only, over the system's library, and checks the certificate and the name unless the program turns that off |
| `http.server` | `BaseHTTPRequestHandler`, `SimpleHTTPRequestHandler` and `HTTPServer`, one request at a time; a method that answers writes `self: inout[Self]`; `HTTPServer` is shared freely and has no subclass, so what a handler needs is given by `partial(Handler, name=value)` |
| `urllib.request`, `urllib.error`, `urllib.robotparser` | `urlopen`, `Request`, `build_opener`, redirects, proxies, `urlretrieve`; http and https only; cookies and logins are headers the program sends, and the handlers for them are refused with that advice |
| `sqlite3` | written in typethon over the system's library, which the program loads when it connects; a row goes into the tuple type written for it and is checked against it, as `one: tuple[int, str] \| None = cur.fetchone()`, and is otherwise a `Row`, which behaves as a tuple until `row_factory = sqlite3.Row` is set; other factories, adapters, converters, `detect_types`, `autocommit=` and functions of the program in SQL are missing |
| `ast` | `literal_eval` alone, whose result is an `Any`, so a set, a complex number and a key that is no text are refused when they are read |
| `locale` | the `C` locale, as a program keeps it until it calls `setlocale`; any other raises `locale.Error` |
| `email` | messages are written and not read: `EmailMessage`, the classes of `email.mime`, `Header`, `email.utils` and `email.encoders`; a part is read by its number, as `msg.get_payload(0)`; there is no `policy=` and no parser |
| `smtplib` | `SMTP` and `SMTP_SSL` over `socket` and `ssl`, with CPython's commands, logins and exceptions; no `LMTP` |
| `unicodedata` | the tables of Unicode 16, which the newest CPython has, kept as text in `library/_ucd_*.py`, made from that CPython's own `unicodedata` and read when the program first asks; the names of sequences and the aliases are those that Unicode 13 had |
| `xml.etree.ElementTree`, `xml.sax.saxutils` | the parser is written in typethon after expat, with its errors and positions; an `Element` is shared as CPython shares it, and `copy.deepcopy` makes another tree; `attrib` is a view of the element, not a `dict`; after `if item.text is not None` the text is a `str` until something may change it |
| `zoneinfo` | zones are read from `PYTHONTZPATH` or the system, not from the package `tzdata`; `ZoneInfo.from_file`, `no_cache`, `clear_cache` and `reset_tzpath` are missing |
| all | where versions of CPython differ, as `textwrap` with a width of one letter and `quantiles` of one point, a library does what the newest does |

### Stage 3

| point | limit | measured |
|---|---|---|
| build `print(1)` | 0.15 s | 0.092 s |
| check 1,000 lines | 0.1 s | 0.026 s |
| build after one function of 1,000 lines changed | 0.5 s | 0.16 s |
| the compiler built again after one edit | 5 s | 1.3 to 2.1 s |
| the check of a commit | 15 s | 9 to 10 s; 23 to 33 s the first time after a change of the compiler, when no result is kept |
| all tests, nothing kept | 60 s | 49 s |
| build folder and cache | 3 GB | 2.6 GB; it grows over the limit in about a day of work, and `cargo clean --profile dev` brings it back |
| programs of `tests/run` that print what CPython prints | 95 % | 1002 of 1045, 95.9 %, over the programs that import no module of stage 5. 5 of them print a set in another order, which rule 6 allows, or show a change through `inout` that CPython does not make |
| programs of `tests/ui` that meet the criterion of stage 3 | 95 % | 1089 of 1145, 95.1 %. 32 are refused because a feature is missing, and in 24 a fix leads to an error that was not there before |
| reports of the memory checkers | 0 | 0 in the 1,140 programs that compile, with AddressSanitizer and the count of blocks |
| `bench/` against the older compiler | 1.05 | at most 1.044 in all 20 that compile; 10 programs need libraries of stage 5 |

Time against the older compiler, by the least cycles of seven runs: `dict_text` 0.59, `matrix` 0.72, `generators` 0.86, `sort_key` 0.86, `scan` 0.90,
`tokenizer` 0.91, `text_methods` 0.94, `split_join` 0.97, `objects` 0.97, `words` 0.97, `sort_records` 0.98, `closures` 0.99, `format_numbers` 1.00,
`set_ops` 1.00, `sort` 1.01, `async_tasks` 1.02, `concat` 1.03, `dict_ints` 1.03, `bytes_scan` 1.03. `tree` mostly waits for memory, and seven runs
give 1.03 to 1.07 for the same program, so it is measured by three rounds of 25 runs: 1.025, 1.039 and 1.044. The run on Linux passed.

The 43 programs of `tests/run` that do not pass yet:

| what is missing | programs |
|---|---|
| streams of `asyncio` | 5 |
| `closing`, `aclosing` and `nullcontext` of `contextlib` | 5 |
| an import inside a function or a branch, and definitions under `TYPE_CHECKING` | 6 |
| semaphores that a subclass extends, `gather` with exceptions as results, futures of `wait_for` | 4 |
| a group of exceptions as a value, an interrupt in a group, a copied exception | 3 |
| a function that ends with a `with` whose exit swallows the exception | 3 |
| another moment at which an object ends | 2 |
| a form of its own | 15 |

The 32 programs of `tests/ui` that need a missing feature: `Sequence`, `Mapping` and `Iterable` as types, values that a module cannot hand to Python
yet, calls of `asyncio` with threads, streams or `shield`, a method or a class as a value, and forms used by one program each, as two `**` in one
call or a name bound in a pattern with `|`.

The 24 programs whose fix leads to a new error: in about 7 the program breaks another rule that only a later stage sees, as a task that borrows a
list. In the others the edit is wrong or incomplete, mostly the type of a table that starts empty inside another one, and of a number that is an `int`
in one call and a `float` in another.

## How the frame measures

- `xtask` reads Rust with `syn`, as rustc's own `tidy` reads its tree by a tool of the repository. It counts a `match` whose every arm is one
  expression as one path, because such a table has no steps to follow; any other `match` counts each arm, as McCabe's measure does.
- The same piece of code is 40 tokens or more, with local names renamed.
- `cargo deny` lists every package of the lock file by name, also those that a package brings, so a new one stops the check.
- The commit hook refuses to run while the work tree holds a change that is not staged, because Cargo builds the work tree.
- `CARGO_TARGET_DIR` of the shell is not used: `cargo xtask` builds into `target/`, whose size can then be held under its limit.

A review of the frame found these gaps, which stand until they are closed: `macro_rules!`, `include!` and `#[path]` hide code from the
checks; a global whose own type holds a `Mutex` in a field is not seen; copied methods shorter than 40 tokens each are not seen; a second
`clippy.toml` in a crate is not refused; a public type that another crate uses only through a result has to be named there.

## How the parts are built

**Machine code is LLVM's, handed over as text to `clang`.** Measured in stage 2 on an Apple M3 Pro, for one function of 40 lines and its run:

| way | compile | link | `fib(40)` | Collatz | Mandelbrot |
|---|---|---|---|---|---|
| Cranelift 0.138 | 0.001 s | 0.02 s | 0.37 s | 0.53 s | 0.069 s |
| LLVM text, `clang -O2` | 0.02 s | 0.02 s | 0.35 s | 0.67 s, without the attributes C gives | 0.055 s |
| C text, `clang -O2` | 0.02 s | 0.02 s | 0.33 s | 0.34 s | 0.054 s |

Cranelift builds soonest but its loops run up to 1.6 times as long, and Rust's speed is the aim. LLVM and C give the same machine code. LLVM text
is chosen over C because an overflow check, a wrapping addition and the order of evaluation have one meaning in it, where C leaves them to
rules that the old compiler had to work around. Text, and not the library of LLVM, because linking LLVM into the compiler would take the
time of its own build past the limit.

- **An exception is a flag beside the result**, `{ i1, T }`, which each call tests, as Swift returns an error in a register. Tables of unwinding,
  as Rust and C++ use them, make a raise far slower than a return, and Python programs raise in ordinary work.
- **Everything a running program keeps stands in one block, `@tt_state`, which the program owns and hands to `sys`**: the text not yet written, the
  raised exception and the end of the stack. So `sys` has no changeable global, and two modules in one Python share nothing.
- **A function of `library/` whose body is `...` is one of `sys` or one instruction**, as Rust's `core::intrinsics` are declared without a body. Every
  other operation of a number that has a rule of its own, as `//` of two floats or `round`, is typethon in `library/builtins`.
- **The recursion check reads the address of the frame** and stands only in functions that can reach themselves, as Go checks the stack at the
  start of a function that may need more.
- **A function value is an object of a class of its own**, below the library class `Callable[F]`, whose fields are the variables it keeps, as Rust
  makes a type for each closure and calls it through a table when it is a `dyn Fn`. A nested function that is only called gets the variables it
  reads as parameters, so it costs no object. A kept function that a call can enter again is refused where a borrow of its variables is alive.
- **A function of more than 1000 blocks is optimized for size**, because the time `clang -O2` takes grows with the square of its length: a program
  with one function of 1200 lines took 8.9 s to build and takes 3.3 s.
- **A generator is a coroutine of LLVM**, as in Swift and C++: LLVM works out which locals live across a `yield`, so a loop over a generator
  that is inlined costs no allocation and the compiler writes no state machine of its own. Closing one resumes it with a mark, and its cleanup runs.
- **Maps and sets are ordered**, so one program gives one text at every run. rustc bans the order of a hash map for the same reason. Before this,
  the kept objects never fitted and every check compiled all programs again: 10.9 s, now 4 s.
- **The object of a unit is kept by a hash of its LLVM text**, the options and the compiler, as `ccache` does. A program of less than 700 kB of
  text is one unit. A longer one is cut as rustc cuts a crate into codegen units: module values and tables, the functions of the
  library, and the functions of the program in finer units. A function of less than 9 kB stands in each unit that calls it, as Rust's
  `#[inline]` ones do. With 1.5 kB `sort` and `matrix` took 1.5 times as long when cut; with 9 kB the five benchmarks that had slowed run as before.
  After an edit of one function, a program of 1,000 lines that holds functions of every kind takes 0.35 to 0.5 s to build, and 1 to 1.3 s where a
  long function shares the unit; whole it took 2.7 s. The name of a function, a type or a table comes from a hash of what it is and not from a count, and
  the lines of tracebacks stand apart, so an edit leaves the text of every other unit as it was. Four compile at a time.
- **The cleanup after an error is shared from its end**: each call that may fail leads to the first drop of what is alive there, and two calls share
  every drop that follows, as rustc's `DropTree` does, so most drops need no flag that tells whether the value is alive.
- **`clang` orders instructions among 32 candidates and not 256**: all tests went from 64 to 60 s, and no benchmark slowed.
- **Checking is not stored.** 1,000 lines take 0.03 s to check, less than reading and proving a stored result would save.
- **Programs of the tests are joined into one text**, 16 at a time, where each definition they share stands once. Two definitions are the same
  when they and all they name are the same, found by splitting classes of equal ones until nothing splits, as an automaton is made minimal.
- **The table of a class holds only the methods that are called through a base**, each at the lowest place free in every class that has it, as
  selector colouring does. One numbering for the whole program made each table as long as all such methods together.
- **A part of an object is lent as an address, `To(T)`**, so a name that stands for a stored value, or a result `borrow[T | None]`, copies nothing.
- **A field that is only read by a call is read in place**, without counting a holder, when no parameter of the call changes anything and none of
  its arguments can run code of the program that reaches the field. A shared value moves at its last use, as in Swift and Perceus.
- **A parameter that is `inout` is `noalias`**, as `&mut` is in Rust, because the borrow checker proved that no other name reaches it.
- **Benchmarks are measured with the release build of the compiler** and programs of `-O2`, as they are shipped.
- **The objects take at most 256 MiB**, trimmed once when the store opens, the ones unused longest first. With 64 MiB the
  programs of one check pushed each other out, and a commit check took 18 s in place of 6 s.
- **The values of a `Literal` and a `NewType` are known to the checker alone** and are taken off before MIR, as rustc erases
  regions, so a list of literals and a list of texts share one copy of the library's code.
- **What a test showed is proved again on MIR** for unions and objects of open classes. The checker follows the source, where a
  property, an operator or the end of an object hides a call; MIR shows each call, so a part read after one that may have
  changed the value is refused there.
- **A small block comes from a page of blocks of its size**, in one reserved range of addresses, so freeing finds the size from the address,
  as in Go and mimalloc. The `free` of macOS took most of the time of programs that build texts. Small pages are not given back to the
  system. `TYPETHON_MALLOC=1` takes every block from `malloc`, so AddressSanitizer sees each one.
- **A list is sorted by two numbers read from each item**, which keep its order, and whole items are compared only where both numbers
  are equal. Merging compared items through the list and missed the cache at each step.
- **An object of a protocol carries a table** with its methods and the offset of each field the protocol names, as Go's interfaces and Swift's
  witness tables do, so one copy of a function serves every class.
- **A module of Python is a table that `sys` reads**: each function with its parameters, defaults and types. One function of `sys` converts the
  arguments of all, where the old compiler wrote C for each. It asks CPython's stable functions only, declared by hand, so no package is needed.
- **The tree of a stage is an arena with numbers for names**, as rustc's MIR and Zig's AIR are, so a tree is freed at once and copied never.

`tests/new/` holds the tests written for this compiler: `ui` with the errors in `.err`, `run` with CPython's output in `.out`, or in `.own` where
rule 6 lets the two differ, and `module` with the Python code that imports it in `.caller`. `tests/new/old.txt` lists the programs of `tests/ui` and
`tests/run` that the finished stages cover, and `tests/new/old/` holds the output of those, because beside them `.out` means a difference from CPython. `cargo xtask bless [NAME]` writes the expected outputs and `cargo xtask times` measures the times.

## Known gaps

- A `str` of a module that a function gives another value is refused in an extension module until texts have owners, because Python
  owns the text of an argument only during the call.
- `range` with a step of the smallest 64-bit int, `range` over more than half of all ints, and `pow` with the smallest int as modulus stop
  with `OverflowError` where CPython goes on.
- An object given away at its last use may end there, where CPython ends it with the function that gave it, so its `__del__` may print earlier.
  Values of a module end from the last to the first.
- What a module cannot give Python yet stands at the end of [package-calls.md](package-calls.md).
- An exception raised in a `finally` block has no `__context__`.
- A task that borrows a module value which gets another value meanwhile is refused also where the two cannot meet.
- A text formatted to a width of many gigabytes ends the program when memory is gone, without an exception.

A review of the structure at the end of stage 3 found these points, which cost clearness and no wrong result: a variant of a library function is chosen by a
name joined from two others; `borrow` and the ownership part of `check` know some functions of `library/` by name; ownership is worked out once to
propose a fix and once to prove it; some numbers, as the depth at which a display is
no longer inlined, stand without their reason; and `unused.rs` of `xtask` counts a word in a text as a use.

## Questions

1. **Files that a module shares with Python.** A class in a file that two extension modules use, or that Python also imports, must exist once, so
   that `except Missing` catches what the module raises. Before: `shop/store.py` imports `Missing` from `shop/errors.py`, and the build stops with "this
   module would hold a `Missing` of its own". After: `typethon build --module shop/errors.py shop/store.py` makes one extension that
   holds both files, and Python finds each under its own name. Stage 4 did not plan this, and today's compiler has it for the files that
   `[tool.typethon] modules` lists.
2. **Wheels and the import hook.** `typethon.backend` (wheels) and `typethon.importer` (build on import) are written in Python and call the
   older compiler, so stage 6 deletes them, and no stage says what takes their place. Before: `uv build` packs the modules that
   `pyproject.toml` lists. After, by the plan as it stands: only `typethon build --module FILE` is left.
3. **Folders in the tests.** `cargo xtask` runs each program of `tests/new` as one file, so the 50 programs of several files are compared
   with CPython by a script outside the repository. May `xtask` also run a folder with a `main.py`?

The user decided on 2027-01-02 that the Linux container has click, typer and numpy, and that all tests may take 90 s in
stage 5, between the 60 s of stage 3 and the 120 s of stage 6. `limits.toml`, which only the user changes, has no table for stage 5 yet.
