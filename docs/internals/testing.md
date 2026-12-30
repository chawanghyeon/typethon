# Testing

## Kinds of tests

`tests/ui` and `tests/run` hold one folder per language area, as rustc's `tests/ui` does: `ownership`, `optionals`,
`classes`, `collections`, `strings`, `numbers`, `functions`, `control`, `exceptions`, `constants`, `modules`, and
`diagnostics` for error recovery or `programs` for whole programs. A case goes in the area of the rule it tests.
A program of several files is a folder `tests/run/projects/NAME/` or `tests/ui/projects/NAME/` with its `main.py` and
the files it imports, or a `.env` file it reads, beside it; `tests/suites/test_project.py` builds each `run` one natively and as an extension module and
compares its output with `python main.py`, and compares the errors of each `ui` one with `main.err`, which names the
file of each error; one whose folder starts with `extension_` is checked as an extension module. A web program of several files is a folder `tests/web/NAME/` holding a package `app/` with its
`main.py` and `main.http.json`; `tests/server/test_web.py` serves it as `uvicorn app.main:app` does and compares the answers.

- `tests/ui/AREA/NAME.py` with `NAME.err`: a rejected program and the errors `typethon check` prints for it; a
  `module_NAME.py` is checked as an extension module, as `typethon check --module` does. `pytest tests/suites/test_ui.py --bless`
  rewrites each `.err` with the errors the compiler gives, as rustc's compiletest `--bless` does; review the diff.
  `NAME.fixed` holds the source after `check --fix --unsafe-fixes`; the test applies the fixes round by round as the
  command does, checks after each round that every error it fixed is gone, compares, and, when nothing is left, runs the fixed program natively and under CPython and
  compares their output, a step past compiletest's `run-rustfix`, which only compiles the `.fixed` file.
  `tests/compiler/test_codes.py` fails on a code no error raises or no `.err` shows.
  `NAME.3.14.err` holds the error from CPython 3.14 on, when CPython changed the message it quotes or, as 3.12 did for
  f-string fields, the position the AST reports, as
  compiletest keeps `NAME.32bit.stderr` beside `NAME.64bit.stderr`.
- `tests/run/AREA/NAME.py`: a program whose native output must equal CPython's; `NAME.out` holds the output only when
  the language deliberately differs from CPython.
- `bench/NAME.py` with `bench/rust/src/bin/NAME.rs`: a benchmark and the same work in Rust, listed in `BENCHES` of `bench/run.py`,
  the one list both timing and the tests read. The Rust side may use the crates of `bench/rust/Cargo.toml`, as `serde_json` for JSON and
  `regex` for patterns, which typethon itself never depends on;
  its size variable stays small, `bench/run.py` raises it for timing, and the test
  suite compares its output with CPython's.
- `tests/web/NAME.py` with `NAME.http.json`: a FastAPI program and the requests sent to it, in order, as a list of
  `{"method", "path", "headers", "body" | "body_b64" | "json" | "form", "delay", "until"}`, where a request with `until` is
  asked again for up to 10 seconds until its body is that text, as a background task may end later on a busy machine. `tests/server/test_web.py` builds the program
  with the sanitizers and the allocation counter, starts the executable on a free port, sends the requests with
  `http.client`, does the same against CPython running the same file under FastAPI and uvicorn, together with the OpenAPI document
  and the documentation pages, and compares each
  status, body and header except `date`, `server` and `connection`, then stops both with SIGINT and fails on a
  sanitizer report, a leaked block or an exit code other than 0. The CPython side needs `fastapi`, `uvicorn` and
  `python-multipart` installed and skips the test with a message naming what is missing.
- `tests/web/NAME.ws.json`: websocket sessions of the same program, each a path and the frames to send (`text`, `bytes`,
  `ping`, `frag`, `raw_hex`, `close`), where `["read", n]` waits for `n` frames first, because uvicorn sends nothing after
  the client's close. `tests/server/test_stream.py` checks on a raw socket when each part of a streamed answer is sent.
- `tests/packages/NAME.py`: a module that calls `tests/packages/tinypkg`, a small Python package without types, or
  `tests/packages/typedpkg`, one with stub files, or click, typer and mcp.
  `tests/output/test_packages.py` builds it with the sanitizers and compares what its `main()` prints, and how many objects stay
  alive, with CPython running the same file.
- `tests/packages/awaited/NAME.py` with `NAME.caller`: a module whose `async def` functions await `tests/packages/tinyaio`, a small
  asynchronous package, or are awaited, and the Python code that awaits them. `tests/output/test_awaited.py` runs that code with the
  module built with the sanitizers and with its source, and compares the output.
- `tests/compiler/test_operators.py`: every operator on every pair of sample values, several per type; whatever the checker
  accepts must compile and print what CPython prints, or stop with a panic where CPython raises or its `int` result
  leaves 64 bits, and whatever CPython rejects with `TypeError` must be rejected.
- The test modules are grouped by what they test: `tests/compiler/` the stages and their output, `tests/output/` the command
  line, extension modules, stubs and wheels, `tests/server/` web programs and the network and JSON runtime,
  `tests/suites/` the folders of programs, the benchmarks and the random programs, and `tests/repo/` the repository's own
  rules. `tests/support/native.py` (building and running a program natively and under CPython),
  `tests/support/sanitized_module.py` (an extension module built with the sanitizers and a Python that loads them),
  `tests/support/wheels.py` (a project packed into a wheel and unpacked),
  `tests/support/web_client.py` (starting servers and sending them requests),
  `tests/support/client_server.py` (the server that the HTTP clients are tested against),
  `tests/support/grouped.py` (one executable for several programs), `tests/support/joined.py` (their C as one text), `tests/support/http_harness.py` (the HTTP server of the runtime over a small C application),
  `tests/support/runtime_c.py` (the names each file of `runtime/` defines),
  `tests/support/c_calls.py` (the functions of `runtime/`, their parameters, and which of them reach a given C call),
  `tests/support/declared.py` (the calls that the tables of the libraries declare), `tests/fuzz/` and
  `tests/conftest.py` are the only helpers.
- `tests/repo/test_entrances.py`: every C function that a program calls is declared with what it does to its arguments, whether it waits and
  the range of each integer, and nothing reads a text of the system past the one check.
- `tests/compiler/test_bad_values.py`: reads the same declarations and calls each C function with a text that holds a NUL
  wherever a text goes to the system, and tries each declared range at and past its two ends, so a new declaration is tried
  without a test of its own.
- `tests/compiler/test_names_in_errors.py`: breaks a call, an attribute or the use of a result in a third of the programs of `tests/run`,
  and fails when the error shows a name that neither the program nor CPython has, such as a class the compiler wrote.
- `tests/compiler/test_one_pass.py`: each stage runs once for every program of `tests/ui`, apart from one with a web app, and
  the borrow checker passes over the program once.
- `tests/compiler/test_docs.py`: each `python` block of `docs/reference/language.md` and of the pages under `skills` is a
  whole program. One marked `reject=CODE` gives that code alone. The others pass the check, as an extension
  module when they have neither a `main` guard nor an `app`, and one that ends in the guard prints the same natively and
  under CPython.
- A bug fix starts with a failing `tests/ui` or `tests/run` case.

## Checks

```bash
scripts/check
scripts/check --all
scripts/check --quick
scripts/check-linux
uv run python tests/support/compare.py origin/main
uv run python bench/run.py
uv run python bench/run.py --write json_read regex_find
uv run python bench/web.py --seconds 3
uv run python tests/fuzz --count 1000
uv run python tests/fuzz --wild --count 1000
uv run python tests/fuzz --parsers --count 20000
```

`bench/web.py` measures one FastAPI file, `bench/web/app.py` by default, as a typethon server and as FastAPI under
uvicorn, one server at a time: for each route that `bench/web/app.bench.json` lists (plain JSON, path and query
parameters, a JSON body with a model, a list of 100 models, an `await asyncio.sleep(0)`) it prints requests per second,
the p50 and p99 latency and their ratio, then the build time, the time until the port listens, and the resident memory
of each server idle and after the load. The load comes from `bench/web/load.c`, which the tool compiles with `CC`: one
thread over `poll` keeps `--connections` (8) keep-alive connections each with one request in flight, so the client
costs a few microseconds per request where a Python client would take more time than typethon takes to answer.
`--seconds` (3) sets the time per route after `--warmup` (0.5) seconds that are not counted, and `--only typethon` or
`--only fastapi` measures one server. Both servers log nothing per request; uvicorn uses `uvloop` and `httptools` when
installed, and the tool prints which. The exit code is 1 when a response has a status other than the one the scenario
expects.

`tests/support/compare.py COMMIT` compiles every program of `tests/run`, `tests/ui`, `tests/web` and `bench` to C with the
compiler of that commit and with the one of the work tree, prints the lines that only one of them writes, and the CPU time
of each: a change of structure leaves no line. The order of lines is not compared, because moving a stage reorders
definitions. `tests/repo/test_unused.py` fails on a function, class, constant, method or field that nothing names,
and `tests/repo/test_unused_runtime.py` on a function or macro of `runtime/` that neither the compiler nor the runtime
reaches. `tests/repo/test_declared_headers.py` fails when the compiler decides by a C name in a text, when no library lists
a header, and when a header or a native uses a name of a header that its `needs` or `includes` do not lead to.

The program tests build with AddressSanitizer, UBSan and an allocation counter that fails the run if any block is
still allocated at exit. `tests/fuzz/parsers.py` gives damaged texts, archives and encoded bytes, which
`tests/fuzz/inputs.py` makes from good samples, to the programs of `tests/fuzz/readers`, which read each with a parser of a
library, and compares every value and every error with CPython's; it lists each difference that is allowed.
`tests/server/test_failures.py` makes one call of the system after another fail, `malloc` among them, and the program must end with
an exception or a panic. `tests/suites/test_bombs.py` reads small archives and documents that grow far when they are unpacked, and measures the memory of the program.
`tests/server/test_line_breaks.py` puts a line break into every text that an HTTP client takes.
`tests/server/test_damaged.py` sends damaged requests to a server and damaged answers to the HTTP clients, which must end without
a report of the sanitizers. `tests/fuzz` also generates random programs over ints, strings, lists, dicts, a class and a class with a subclass,
 generic functions and a generic class with a generic subclass, optionals, a generator, lambdas and `try`
blocks that catch an exception raised at a random point, and functions that take apart an object they own, which may be None or of
two classes, change it, hand its parts on and leave in the middle: by default they follow the ownership rules
and must compile, stay memory clean and print what CPython prints; with `--wild` they break the rules at random,
every one the compiler accepts must stay memory clean, and every one it rejects must name only variables of the
program and have fixes that leave code Python parses. `bench/run.py` times the same programs in typethon, Rust and
CPython and fails if their outputs differ, or if a program takes over 1.15 times the share of the time of Rust that the table of
`README.md` holds, which `--write` updates; names after it time those programs alone; the test suite also runs each benchmark at a small size against CPython,
and the Rust version too when `cargo` is installed.
`tests/support/cache.py` keeps what a test computed in `~/.cache/typethon/tests`, under a hash of everything it was
computed from: the C of a program by the compiler's source, the installed packages and the program, the errors of a program
by the same without `runtime/`, which a check never reads, an executable by its C, the flags and the C compiler, the output of a
run by the executable's inputs and the host, and a passed test by every file of the repository but the other cases of
`tests/run`, `tests/ui` and `tests/web`. A failed test stores no output, so it runs again.
Where a test runs what the C does, the C stands in that hash without the `static` functions the program never reaches,
which `tests/support/reached.py` leaves out, so a change to one function of `runtime/` builds only the programs that use it.
The whole C is still what is compiled.
The folder takes at most 4 GiB of the disk, looked at every half hour: what was read longest ago is deleted first, and
anything after three days. The copies of staged files that no commit used for two days are deleted at the next commit, and
`tests/support/compare.py` keeps the tree of the last commit it compared with.
`TYPETHON_TEST_CACHE=DIR` uses another folder, which must be new or a cache of the tests, because old
files in it are deleted. A new one gives the time without a cache.
`tests/support/grouped.py` links up to 32 neighbouring programs, or modules, into one file that starts the program it is
named for, because macOS scans each new executable for a quarter of a second at its first start. `tests/support/joined.py`
first joins their C into one text, where each definition the programs share stands once, because three quarters of the C of
a program is the runtime. A name that means something else in one of them, or that one of them lacks, gets a number per
meaning, so no program sees a definition of its neighbour, and a joined text the C compiler refuses fails the test when it
accepts each program alone. A program whose neighbours are up to date, or that does not compile, is built alone, so its test
shows its own error.
The fixed programs of `tests/ui` are built in the same groups, and `tests/compiler/test_emit.py` looks for a local read
before it is assigned in the joined C of a group first; where the compiler warns, each program of it is compiled alone, so
the warning names the program.
The sanitized programs and the extension modules are compiled with `-O0`, which takes a quarter of the time of `-O3` or less. The
programs of `tests/support/representatives.txt` are also built as they are shipped, as programs and as modules with `-O3`; with
`scripts/check --all` every program is. The benchmarks, the programs
that hash passwords and the random patterns of `tests/compiler/test_regex.py` run long loops, so they are compiled with
`SANITIZED_BUSY` of `tests/support/native.py`, which has `-O1`.
`scripts/check` runs the tests in parallel with pytest-xdist and fails if `uv.lock` is out of date. It uses four workers at a
lower priority, so the machine stays usable; `PYTEST_XDIST_AUTO_NUM_WORKERS=12 scripts/check` uses more. It leaves out
the programs of `tests/support/covered.txt`, which are most of `tests/run` and a third of `tests/ui`: each line and branch of the
compiler and each function of `runtime/` that one of them reaches, a program that stays reaches too. A program that is not in the
list runs, so a new one needs no entry. `tests/support/coverage.py` writes the list again: it compiles every program as a program and
as a module, or checks it, with `sys.monitoring` of CPython 3.14, and picks the fewest seconds that reach all.
`scripts/check --all` runs every program. `TYPETHON_TEST_SCOPE` holds that choice; `pytest` alone runs every program too, so `-k NAME`
finds each. `scripts/check --quick`
takes about a minute and is what a commit must pass: `tests/support/chosen.py` names the test modules, and pytest keeps the
programs that `--changed=FILE` asks for: a program that changed, up to 24 programs that import a library whose folder changed,
and, when the compiler changed, the 53 of `tests/support/representatives.txt` and the errors of all of `tests/ui`. Two of them are about `yield from`, whose values the compiler hands on without a call of its own, and one about `ipaddress`, whose hash only the C calls. The other 50 were picked
one after another by how many functions of the compiler and of `runtime/` each reaches that the ones before it do not, for the
size of its C. `scripts/check-linux`
runs it on the working tree inside an Ubuntu 26.04 container with CPython 3.14, where macOS runs 3.11; `scripts/check-linux.Dockerfile` keeps gcc, clang, uv and the locked dependencies in
cached image layers, so only a change to `uv.lock` reinstalls them. It runs as a user that is not root, whom a folder without write
permission refuses, with one worker per CPU of the VM and at most four, because the VM has 4 GiB of memory. The suite builds with clang there as on macOS, and
also builds each program and module with gcc without a warning and checks its output; sanitized builds stay on clang,
because gcc takes over five minutes to instrument the largest generated function, where clang takes seconds.
