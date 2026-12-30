# The command line

`--sanitize` builds with AddressSanitizer and UBSan. The C compiler is `CC` if it is set, otherwise the one CPython was
built with (`sysconfig`'s `CC`), and `CFLAGS` is added after typethon's flags, as setuptools reads them; warnings stay
warnings, so a newer compiler's new warning does not stop an install, while the test suite adds `-Werror`. Two
warnings stay off. Unused functions and parameters: the runtime is emitted whole, whether or not the program calls each
of its functions, and each helper takes the source line whether or not it raises. The helpers of each list, dict, set,
tuple and optional type are emitted only when the program, the runtime or another emitted helper names them, as a
linker's `--gc-sections` keeps only reachable sections; that leaves a fifth less C and the same compile time, since
clang drops an unused static function cheaply. Uninitialized
reads: the borrow checker proves every read follows an assignment, clang's own analysis tripled its memory on long
functions, and `tests/compiler/test_emit.py` still runs it on every test program. `build` cuts the C into parts that
the C compiler reads four at a time: the runtime with the libraries, and the program in one to four parts. It keeps the
compiled parts in `~/.cache/typethon/objects` (`$XDG_CACHE_HOME` when set), at most 48 MiB, so a program that changed
compiles without its libraries; the whole C still stands beside the executable. `mir` prints each function's MIR
before the borrow check, as rustc's `-Zunpretty=mir` does, so a rejected program can be inspected. `build` refuses an output path that would write over the source file or its C, as gcc refuses an input that is
also its output. A rejected program reports every error that does not follow from another, as rustc does: the problems in the
top-level shape, in class fields and in signatures, every type error of each function (a statement that fails
does not hide the ones after it, and one that reads a variable the failed statement would have bound is skipped),
and the first borrow error of each function that type-checks. An item that fails, such as a class, a signature, a
route or a model, hides only the items that name it, so the others are still type-checked and borrow-checked in the same run. It prints each error with its code, its source line and a
mark under the span, as rustc does; `--format json` prints the same errors to stdout as a list of objects with
`code`, `message`, `file`, `start` and `end` (lines and columns from 1, columns in characters, the end exclusive, as
ruff's JSON output and LSP ranges count them), `notes` and `fix`. Each fix is `safe` when the fixed program
behaves under CPython as the original was meant to and there is one way to write it, `unsafe` when it may change
what CPython does or guesses one of several intents, and `display` when only a person can choose, as ruff
classifies its fixes; the help line names the kind. `check --fix` applies the safe fixes to the file and to the files of its project that it imports, names each file it changed, as in
`fixed 3 errors in app/main.py, app/util.py`, and reports
what is left, and `--unsafe-fixes` applies the unsafe ones too. A run that writes the type of a parameter or a field keeps each `isinstance` or `is None` test that this type would make
always true or always false, because such a test may show that the type is wrong: `kept 1 test that has one answer by a type written now: check that type first`. The project of a file is the nearest folder above it with a `pyproject.toml` or a `.git`,
and a link counts as the file it leads to. A file of another project, as one in a git submodule or a linked folder, keeps its errors and is
not changed, as `cargo fix` changes only the package it runs on: `not fixed: app/lib/tools.py belongs to another project`. Uncommitted changes do not stop
a fix, as with `ruff check --fix`. `check --module` checks an extension module
without building it. `check FOLDER` checks every file of a folder and prints each error once. In a project whose `pyproject.toml` has `[tool.typethon] modules`
it checks the listed modules as the build compiles them, and leaves the other files to Python. In any other folder it checks each file with a `__main__` guard or an `app`
as a program, with the files it imports, and then each file that no program imports, as part of a program; with `--module`, each file as an
extension module. It leaves out hidden folders, virtual environments, `node_modules` and `__init__.py` files that nothing imports, and `--fix` works on the whole folder. `typethon explain CODE` prints what a code means, with a rejected program and the accepted one,
as `rustc --explain` does, and `typethon explain` lists every code. C that the compiler rejects is a compiler bug: it is reported as an internal compiler error with exit code 101, as
rustc reports one, and so is an error that names a variable the compiler made rather than one in the program.

A program with a module-level `app = FastAPI(...)`, or `app = create_app()` of a function that makes one, is a server, and needs no `main` and no guard. `serve FILE
[--host H] [--port P] [--reload] [--no-access-log] [--timeout-graceful-shutdown SECONDS]` builds it into a temporary
folder and runs it as `uvicorn FILE:app` does, on `127.0.0.1:8000` unless told otherwise; `--reload` builds again and
restarts the server when a `.py` file in the folder the program's imports start from changes (the file's folder, or the folder above its package), as uvicorn's
`--reload` does, and reports a rejected program without stopping. `build`
and `run` make and run the same server executable, whose own command line takes `--host`, `--port`,
`--no-access-log` and `--timeout-graceful-shutdown`, so `uvicorn.run(app, host=..., port=...)` under the `__main__`
guard, or in functions it reaches that hold nothing else, is accepted, and its `host`, `port`, `log_level` and `access_log` are the defaults of that command line, `log_level` and `access_log` as literals, `host` and `port` also as an expression such as `int(os.getenv("PORT", "8000"))`, worked out when the server starts without that option; any other option of `uvicorn.run`,
an import string and a `reload=True` are rejected, because they would be ignored (`check --fix --unsafe-fixes` takes `reload` out, and writes `uvicorn.run(app)` and the import for `uvicorn.run("pkg.mod:app")`, except in a file that changes `os.environ`, which the import would run after the file of the app), while `reload=False` and `workers=1` ask for what the server does anyway. The server writes uvicorn's start-up and
shutdown lines to stderr, runs the app's `lifespan` or its `on_event` handlers before it accepts a connection and
after it is told to stop with SIGINT or SIGTERM, and exits with uvicorn's code 3 when
start-up raises or when it cannot bind its address, with the message
`[Errno N] error while attempting to bind on address ('H', P): address already in use`.

A guard that does more than call `uvicorn.run(app)` makes an ordinary program that starts its server itself: it may
parse its command line, print, or run another command, and `uvicorn.run(app, host=args.host, port=args.port)` stands in
any function. The built program then takes only the arguments it reads, and `typethon serve` refuses it. The four options
may be any expression there. The server runs until SIGINT, after which `uvicorn.run` returns and the program goes on, as
in CPython; SIGTERM ends the server and then the program by that signal, and a start-up or an address that fails ends the
program with code 3. What the top level puts into `app.state` is refused in such a program, and belongs in the `lifespan`.

A server that is told to stop takes no new connection and waits for the requests that run. As in uvicorn, that wait has no
end unless `--timeout-graceful-shutdown` gives it one, after which the running requests are cancelled and the app's
shutdown runs, and a second Ctrl+C cancels them at once and leaves the app's shutdown out; a second SIGTERM changes
nothing. As uvicorn does by default, the server believes `X-Forwarded-Proto` and `X-Forwarded-For` of a peer that
`FORWARDED_ALLOW_IPS` lists (addresses and networks separated by commas, or `*` for every peer; `127.0.0.1,::1` when it
is not set), so `request.url`, `request.client`, redirects and the access log show what the client of a proxy sent.
A log line that its reader does not take in time is dropped, so a full or closed pipe never holds a request; the
program's own `print` waits as in CPython. An exception that no handler takes is logged with its class and line, and
refused connections and failures to accept one at most once a second with their number.
