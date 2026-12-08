# typethon

`scripts/check` must pass before every commit; the pre-commit hook runs it on the staged files alone, which
`scripts/export-index` copies to `~/.cache/typethon/staged`, so a commit of part of the work tree is checked as
committed, as the pre-commit framework stashes what is unstaged. While editing, run `scripts/check --quick`:
the same lint, type and import checks, the duplicate, layout and `tests/ui` tests, and the `tests/run` and `bench`
programs that changed, in about two seconds. Run `git config core.hooksPath .githooks` once per clone.
`scripts/check-linux` runs it in an Ubuntu container with CPython 3.14, where macOS runs the 3.11 of `.python-version`,
so each commit is checked on both ends of `requires-python`. colima provides `docker` on this machine; the script starts
colima when docker is down and stops it afterward, so the 4 GiB VM does not stay running.

## Compiler stages

Each stage is one module in `src/typethon/`, and a module imports only the modules below it. The front end, `check.py` down to `syntax.py`, fills `program.py`; the middle and back end read `program.py`, `types.py` and `astutil.py` and never a front-end module, as `rustc_codegen_ssa` depends on `rustc_middle` and not on `rustc_hir_typeck`. `driver.front_end` runs the front end as stages, each taking the output of the one before: `syntax.validate`, `lower.lower_module`, `resolve.resolve_module`, `check.check_types`, as `rustc_interface` runs lowering, resolution and type checking in turn. `lint-imports` fails
on any other import, and `tests/test_layout.py` fails on a module missing from the `layers` list in `pyproject.toml`.

| module | stage | modeled on |
|---|---|---|
| `cli.py` | command line | |
| `backend.py` | the PEP 517 build backend: wheels and sdists of a project with typethon modules | maturin |
| `driver.py` | runs the stages with one `Diagnostics` that collects each stage's errors and skips a function that failed, calls the C compiler `CC` names | `rustc_interface`, `rustc_errors::DiagCtxt`, setuptools |
| `stub.py` | the `.pyi` stub of a module: the types Python callers see, without `inout` and `own` | mypy `stubgen` |
| `extension.py` | an extension module: argument binding and conversions at the Python boundary, with `extension.h` | mypyc, PyO3 |
| `emit_c.py` | MIR → C, one label per basic block | |
| `dicts.py` | each dict type's entries in insertion order and an index into them probed linearly, as CPython's compact dict keeps entries apart from its index | CPython `Objects/dictobject.c` |
| `sets.py` | each set type's open-addressing table, probed, grown and copied as CPython's `setobject.c` does, so a set prints in CPython's order | CPython `Objects/setobject.c` |
| `c_types.py` | C structs and the helper functions each list, dict, tuple, optional and class type needs | |
| `unicode.py` | Unicode property tables read from the running CPython, emitted before the C of `unicode.h` that reads them | |
| `headers.py` | the C headers of `runtime/`, one per concern, read by name in the order they are emitted, and the `list.h` and `set.h` templates whose `//// name` sections are instantiated per element type with `$name` values | CPython `Include/`, `Objects/`; Cython `Utility/` |
| `drops.py` | each drop elaborated by what is initialized there: kept, removed, opened into fields or guarded by a flag; each unwind edge pointed into a shared drop chain | `rustc_mir_transform::elaborate_drops`, `rustc_mir_build::builder::scope::DropTree` |
| `borrowck.py` | moves, initialization, borrow conflicts | `rustc_borrowck` |
| `copies.py` | a move of an immutable value that is borrowed, a field or element, or used again becomes a copy | Mojo implicit copies, moved on last use |
| `dataflow.py` | forward and backward worklist solver, and liveness | `rustc_mir_dataflow` |
| `build.py` | typed AST → MIR | `rustc_mir_build` |
| `build_loops.py` | the builder's blocks, locals and temporaries, and `for` and `while` as counted loops | `rustc_mir_build::builder` |
| `mir.py` | places, operands, rvalues, statements, terminators, and what each reads, writes and moves | `rustc_middle::mir` |
| `check.py` | types and use modes as side tables | `rustc_hir_typeck` |
| `statements.py` | assignments, `if`, `while`, `try`, `return`, `del` and the other statements, mixed into the checker | `rustc_hir_typeck::fn_ctxt::checks` `check_stmt` |
| `displays.py` | list, set, dict and tuple displays and comprehensions, mixed into the checker | `rustc_hir_typeck::expr` `check_expr_array` |
| `narrow.py` | which optional variables a condition narrows to their inner type, and which assignments end that, mixed into the checker | mypy `binder.py` |
| `loops.py` | `for` loops: what each iterable yields and how the loop variables bind | |
| `collect.py` | class fields and function signatures, before any body is checked | `rustc_hir_analysis::collect` |
| `operators.py` | operators, comparisons and `in`, mixed into the checker | `rustc_hir_typeck::op` |
| `callee.py` | calls, builtins and methods, mixed into the checker | `rustc_hir_typeck::callee` |
| `context.py` | the checker state and methods each mixin reads, declared once so every mixin type-checks | `rustc_hir_typeck::FnCtxt` |
| `lower.py` | desugaring before names are resolved: each `key=` into a list comprehension of keys, `list(x)` and `dict(x)` into comprehensions, `a = b = v` into one temporary stored into each target, `@classmethod` into `@staticmethod` and each property read into a call | `rustc_ast_lowering` |
| `resolve.py` | which variable each name refers to: one walk over a stack of comprehension, handler and loop scopes | `rustc_resolve` |
| `consteval.py` | module constants and default values, evaluated once at compile time | `rustc_const_eval` |
| `syntax.py` | top-level, class and signature shape, and the builtin and imported names a program may use | CPython `Python/ast.c` |
| `conversions.py` | builtin conversions such as `int`, `round` and `divmod`: the types each takes, the type it gives and the C that computes it, and the `math` functions and `str` methods by name, read by the checker and the emitter | |
| `program.py` | the typed program: functions, classes and side tables, with the bindings `resolve.py` and the keys `lower.py` fill | `rustc_middle::ty` |
| `format_spec.py` | f-string format specs, parsed once for checking and emitting | CPython `Python/formatter_unicode.c` |
| `types.py` | type model and the exception hierarchy | |
| `astutil.py` | shape helpers on Python AST nodes every stage reads: call arguments, access paths, structural equality | `rustc_ast::util` |
| `errors.py` | `CompileError` and its diagnostics: code, span, notes and fix, printed as text or JSON | `rustc_errors` |
| `codes.py` | the error codes, one kebab-case name per rule, each explained in `explain/CODE.md` with a rejected and an accepted program that `tests/test_codes.py` compiles | ty and mypy error codes, `rustc_error_codes` |

A new language feature touches the stages in this order: `check.py` types it, `build.py` lowers it to existing MIR
constructs, `borrowck.py` learns a rule only if the feature adds a new kind of access, and `emit_c.py` prints it.
A new stage is a new module added to the `layers` list at its place in the pipeline.

## Tests

`tests/ui` and `tests/run` hold one folder per language area, as rustc's `tests/ui` does: `ownership`, `optionals`,
`classes`, `collections`, `strings`, `numbers`, `functions`, `control`, `exceptions`, `constants`, `modules`, and
`diagnostics` for error recovery or `programs` for whole programs. A case goes in the area of the rule it tests.

- `tests/ui/AREA/NAME.py` with `NAME.err`: a rejected program and the errors `typethon check` prints for it; a
  `module_NAME.py` is checked as an extension module, as `typethon check --module` does. `pytest tests/test_ui.py --bless`
  rewrites each `.err` with the errors the compiler gives, as rustc's compiletest `--bless` does; review the diff.
  `NAME.fixed` holds the source with every fix applied, safe and unsafe; the test applies the fixes, compares, checks
  that no fixed error comes back, and, when nothing is left, runs the fixed program natively and under CPython and
  compares their output, a step past compiletest's `run-rustfix`, which only compiles the `.fixed` file.
  `tests/test_codes.py` fails on a code no error raises or no `.err` shows.
  `NAME.3.14.err` holds the error from CPython 3.14 on, when CPython changed the message it quotes or, as 3.12 did for
  f-string fields, the position the AST reports, as
  compiletest keeps `NAME.32bit.stderr` beside `NAME.64bit.stderr`.
- `tests/run/AREA/NAME.py`: a program whose native output must equal CPython's; `NAME.out` holds the output only when
  the language deliberately differs from CPython.
- `bench/NAME.py`: a benchmark listed in `BENCHES` of `bench/run.py`, the one list both timing and the tests read;
  its size variable stays small, `bench/run.py` raises it for timing, and the test
  suite compares its output with CPython's.
- `tests/test_operators.py`: every operator on every pair of sample values, several per type; whatever the checker
  accepts must compile and print what CPython prints, or stop with a panic where CPython raises or its `int` result
  leaves 64 bits, and whatever CPython rejects with `TypeError` must be rejected.
- `tests/test_*.py`: test modules. `tests/fuzz.py`, `tests/native.py` (building and running a program natively and under CPython) and
  `tests/conftest.py` are the only helpers.
- A bug fix starts with a failing `tests/ui` or `tests/run` case.

## Enforced rules

- Cyclomatic complexity 10, at most 6 returns, 12 branches, 50 statements and 5 arguments per function (ruff).
- Every parameter and return value is annotated (ruff `ANN`), and `ty check` passes.
- No `_name` functions, methods or classes; a module boundary is the unit of privacy.
- No comments or docstrings, except `# noqa` and `# type: ignore`.
- At most 1000 lines per file.
- Dispatch on AST node kinds with one method per kind (`stmt_If`, `into_BinOp`), as `ast.NodeVisitor` does.
- One implementation lives in one place: `tests/test_duplicates.py` fails when a function fragment of 20 or more AST
  nodes, with local names renamed, appears twice in `src`, `tests` or `bench/run.py`, or when a `runtime/` header line of
  40 or more characters appears twice, or when a string of 40 or more characters between `;`, `{` and `}` in `src`
  (generated C or a message) appears twice or repeats a `runtime/` header line.
