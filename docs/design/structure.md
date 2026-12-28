# Target structure

This is the plan that brings the compiler in line with the Concept in `CLAUDE.md`. It was read against commit `b6796428` and
merges three designs, the objections to each and six surveys. Paths without a leading folder of the repository are under the
package `typethon`. Counts are text matches by `rg`, `fd` and `wc`, or come from the surveys; "unchecked" marks what nobody has run.
The status column of section 6 is updated at each merge.

## 1. The decision

1. A function's first line becomes one frozen record, `Signature`. A body is checked against signatures alone, once.
2. The 28 tables of `middle/modes.py` leave the compile path. A missing contract is an error that carries its edit.
3. `check --fix` writes contracts from those errors in its own package, `fix/`. The compile path cannot import it.
4. Each library is one folder, `libraries/NAME/`: record, typethon source, C headers, hooks. Deleting it removes only that library.
5. The core receives libraries as data from one registry. `typeck`, `mir` and `codegen` name none of them.
6. A C function is declared as a typethon signature without a body, with the same `inout`, `own` and `borrow` as any function.
7. `Any`, its JSON text and `TypedDict` are language, by rule 4 and because they define types. The `json` module is a library.
8. `Checker` with its 26 mixins and the seven-class MIR builder become a state record and functions.
9. Runs that need no rule change go first, because every test pays for them. Then contracts and libraries go side by side.
10. A stage returns a new frozen record. No stage writes into the record of an earlier one, and `driver.py` has no loop.

## 2. Folders

A package imports only those below it in the target list. Names that already say what they hold are kept, so a rename that serves
no criterion is not done.

```
cli, backend, serve    entry points
fix/                   new: contracts and types written into the source; only cli.py imports it
driver.py, link.py     the stages in order; the C compiler with the flags the headers declare
libraries/             new: one folder per library, and registry()
typeck/                bodies: types and uses
declare/               new: classes, signatures and module names, before any body
codegen/  lowering/  mir/  resolve/  expand/  validate/
middle/                records between stages, types, the record types of a library
syntax/                tree helpers and the four shared tables: imports, scopes, arguments, contracts
diagnostics/
builtin/               new: typethon source of builtin types that need it: the class behind Any
runtime/               C of the language itself
```

| today | files, lines | target |
|---|---|---|
| `driver.py`, `items.py` | 2 | `driver.py` without loops; the C compiler call in `link.py`; `items.py` deleted |
| `middle/` | 16, 4,620 | `modes.py` deleted; `program.py` split into `signatures.py`, `typed_body.py`, `calls.py`; new `library.py`; `datetimes.py`, `decimals.py`, `fs.py`, `system.py`, `regex_compile.py`, `url_types.py`, `web_model.py` to their libraries |
| `typeck/` | 41, 13,250 | `collect.py` and the collecting half of `check.py` to `declare/`; `inferred_params.py` deleted; `any_values.py`, `any_copies.py` become `edge.py`; `typed_dict_calls.py` becomes `typed_dicts.py`; `web_calls`, `sqlite_calls`, `system_calls`, `fs_calls`, `native_calls`, `pattern_calls`, `math_calls`, `temporals`, `decimal_check`, `dataclass_calls`, `library_objects` leave for libraries; the rest become functions |
| `mir/` | 20, 7,604 | `build*.py` become `build/`, a state record and functions; new `locals.py`; `effects.py` shrinks to `summaries.py`; `borrowck.py` split into accesses, `moves.py` and `report.py` |
| `codegen/` | 35, 8,323 | `json.py`, `json_names.py` become `edge.py`, the text of builtin types and classes; new `natives.py`; `http`, `models`, `dump_specs`, `email`, `password`, `digest`, `re`, `regex`, `sync`, `sqlite`, `web`, `web_files`, `web_readers` to libraries |
| `lowering/` | 19, 4,621 | `system_rewrite.py` to `os`, `sys` and `logging`; `stores.py` and `walks.py` deleted; the rest stays |
| `resolve/` | 6, 1,460 | stays |
| `expand/` | 11, 2,735 | keeps `decorators.py`, `enum_lower.py`, `flag_lower.py`; new `run.py`; new `library_definitions.py`, `library_uses.py`, `library_imports.py` and `library_source.py`, which add the source of an imported library; `context_forms`, `struct_forms`, `fs_lower`, `total_ordering`, `dataclass_funcs`, `dataclass_tools` to libraries; `module_names.py` joins `syntax/imports.py` |
| `validate/` | 13, 3,236 | stays, without library names; `imports.py` asks the registry; `function_rules.py` keeps only `global` |
| `syntax/` | 8, 1,372 | `astutil.py` split by job; `import_forms.py` becomes `imports.py`; new `scopes.py`, `contracts.py`, `walk.py` |
| `stdlib/`, `library/` | 47, 13,128; 25, 6,477 | `libraries/`, one folder per Python module, as listed below |
| `web/`, `openapi/` | 35, 9,905; 7, 1,916 | `libraries/fastapi/`; `web/json_value.py` to `builtin/`; `openapi/schema.py` to `pydantic` |
| `models/` | 23, 5,275 | `libraries/pydantic/`; `settings.py` to `pydantic_settings`; `typed_dicts.py` into the checker |
| `runtime/` | 80 headers, 28,571 | keeps `core/`, `objects/`, `system/file.h`, the event loop with spawn and join, and `json/json.h`, `validate.h`; every other header moves to the library that declares it |

Library folders, with the libraries each one needs:

| folders | needs |
|---|---|
| `bisect`, `calendar`, `configparser`, `fnmatch`, `heapq`, `io`, `itertools`, `operator`, `string`, `textwrap`, `struct`, `contextlib`, `math`, `time`, `random`, `sys`, `logging`, `signal`, `argparse`, `uuid`, `decimal`, `datetime` (with `zoneinfo`), `collections`, `functools`, `re`, `asyncio`, `digest` (`hashlib`, `hmac`, `secrets`, `base64`), `passwords` (`bcrypt`, `pwdlib`, `passlib`), `sqlite3`, `json`, `dataclasses` (`replace`, `astuple`, `asdict`, `fields`), `filesystem` (natives only), `urllib_parse` | none known; the static check of section 8 finds a missing one |
| `os`, `pathlib`, `shutil`, `glob`, `tempfile`, `subprocess`, `gzip`, `zlib`, `platform`, `getpass`, `csv` | `filesystem` |
| `statistics`; `tomllib`; `anyio`; `jwt` | `math`; `json`; `asyncio`; `digest`, `json` |
| `http_client`; `httpx`, `requests`, `urllib_request` | `json`, `asyncio`; `http_client`, and `urllib_parse` for the last |
| `pydantic`; `pydantic_settings`; `sqlmodel` | `json`, `re`; `pydantic`; `pydantic`, `sqlite3` |
| `fastapi` (with `starlette`) | `pydantic`, `json`, `asyncio`, `digest`, `gzip`, `re` |

## 3. Data between stages

```
SourceFiles -> Joined -> Expanded -> Declarations -> TypedBody* -> MirBody* -> BorrowReport* -> CProgram
```

| record | made by | holds | replaces |
|---|---|---|---|
| `SourceFiles` | `resolve/project.py` | text and tree of each file, read once | reading files again on every run |
| `Joined` | `resolve/project.py` | one tree, files, renames | the same record, made once |
| `Expanded` | `expand/run.py` | items with their origin (program, library or generated), the libraries in use, one typed data object per library | the calls by hand in the driver, now `Expansion` in `middle/library.py`; the test `errors.shown` for "is this library code"; ten library fields of `Program` |
| `Declarations` | `declare/run.py` | class table in base order, `Signature` of each function, constants, module names, failed items | `Module` (35 fields), half of `Program` (62 fields), `Modes` |
| `TypedBody` | `typeck/body.py` | types, uses, calls and conversions of one function | side tables shared by all bodies; `mir/build.into_json`, which edits them while it reads |
| `MirBody` | `mir/build/` | today's `mir/body.py:Body` | unchanged |
| `BorrowReport` | `mir/borrowck.py` | copies to place, errors, missing contracts | `Wanted` (12 fields) |
| `CProgram` | `codegen/emit_program.py` | text, headers, link flags | the text searches in `driver.compile_c` |

```python
class Param:
    name: str
    type: Type
    mode: Mode
    kind: ParamKind
    default: ast.expr | None


class Signature:
    name: str
    params: tuple[Param, ...]
    result: Type
    lends: bool
    changes: frozenset[str]
    flavor: Flavor
    owner: str | None
    origin: Origin
    native: Native | None


class Missing:
    function: str
    subject: ParamSlot | ResultSlot | FieldSlot | ModuleSlot
    contract: Contract
    because: Span
    handed_from: tuple[ParamSlot, ...]
```

- `Signature` is read by one reader, `syntax/contracts.py`, the only file that names `inout`, `own` and `borrow`.
- A default is kept as an expression and typed later as a small body, so `declare/` never calls the checker.
- The module body is a body too, and is checked first. It gives the type of `NAME = Thing()`; an empty `{}` or `[]` states its type.
- Generic instances and library functions enter one queue when a body asks for them. Each name enters once.
- A failed class, signature or constant stays in `Declarations.failed`. A name that refers to it has the unknown type and gives no
  second message. Each hook and stage reports a failed item and goes on, which replaces 39 calls of `abort_if_errors`.
- Records about bodies hold no library field. A library's data is `Expanded.data[library]`, and only that library reads it.

The checker's state is one object, `FnCtxt`, and no method of it decides anything. It holds `declared`, `signature`, `body` (the output),
`flow` (narrowing, loops), `open_types` (types not known yet), `enter: Entries`, `libraries`, `instances` (a queue) and `errors`.

A rule is a function `infer_BinOp(cx, node)` in the file of its job, and one table maps node kinds to functions. A module imports
the modules below it; `Entries` holds the calls that lead back up: `expr`, `coerce`, `condition`, `stmt`, `call`, `invoke`,
`class_instance`, `check_aside`. The low modules `lineage`, `annotations`, `narrowing`, `variables`, `arguments` and `open_types` come
first, so every other call goes down. A lambda or nested function will get a child `FnCtxt`, which replaces `FnCtxt.aside`. The MIR
builder has the same shape with `BodyBuilder`.

## 4. The library extension point

`libraries/__init__.py:registry()` returns one `Library` per folder, and only `driver.py` calls it. `middle/library.py` holds the types,
all frozen data classes, as are the records of section 3. `Site`, `Unit`, `TypeFacts`, `Layout` and `TypedView` are protocols the core implements; `CText` is a call and its definitions.

```python
class Library:
    name: str
    modules: Mapping[str, str]
    needs: tuple[str, ...] = ()
    headers: tuple[Header, ...] = ()
    refused: Mapping[str, Refusal] = field(default_factory=dict)
    hooks: str | None = None


class Header:
    file: str
    needs: tuple[str, ...] = ()
    link: tuple[str, ...] = ()


class Hooks(Generic[D]):
    data: Callable[[], D]
    expand: tuple[Expand[D], ...] = ()
    call: Mapping[str, Callable[[Site, D], ast.expr | Refusal | None]] = field(default_factory=dict)
    derived: Mapping[str, Derived[D]] = field(default_factory=dict)
    codec: Mapping[str, Codec[D]] = field(default_factory=dict)
    finish: Callable[[TypedView, D, Diagnostics], None] | None = None
    tables: Mapping[str, Callable[[D], str]] = field(default_factory=dict)
    entry: Entry[D] | None = None


class Expand(Generic[D]):
    claims: tuple[str, ...]
    apply: Callable[[Unit, D], None]
    after: tuple[str, ...] = ()


class NativeCall:
    types: tuple[Type, ...]
    literals: tuple[object, ...]
    expected: Type | None


class Derived(Generic[D]):
    accepts: Callable[[NativeCall, D, TypeFacts], Refusal | None]
    emit: Callable[[Layout, NativeCall, D], CText]
    calls: Callable[[NativeCall, D], tuple[str, ...]]


class Entry(Generic[D]):
    source: Callable[[Unit, D], str]
    main: Callable[[Layout, D], CText]
    concurrent: bool
```

`modules` maps a Python module to the source file that defines its names. `hooks` names a module that is imported only when the
program uses the library. Most libraries have no hooks: their source and signatures are enough.

```python
@native("tt_sqlite_step", header="sqlite3.h")
def step(handle: inout[Handle]) -> bool: ...


@native(derived="row")
def row(handle: inout[Handle]) -> T: ...


@opaque("tt_Decimal", header="decimal.h", immutable=True, key=True, ordered=True, number=True)
class Decimal:
    @native("tt_dec_add")
    def __add__(self, other: Decimal | int) -> Decimal: ...
```

| point | rule |
|---|---|
| native | an ordinary signature, checked by the ordinary call path. `async def` with `future=` declares a C future. `raises=False` says it cannot fail |
| opaque type | `Decimal`, `UUID`, dates and handles keep today's C struct and C calls. Traits sit on the class, and `types.immutable`, `is_copy`, `hashable` and `ordered` read them in place of lists of names |
| only in library source | `@native`, `@opaque`, several definitions of one name, comparison with another type, a type variable that stands only in the result, an exception with two bases. The reader refuses each in a program, so no language rule is added |
| `expand` | runs before types and only when a claimed name is used, looked up in the import table. The library that writes code for another runs before it, so the order is the reverse of `needs`; `after` settles the rest. `apply` reports a failed item to `Unit` and goes on |
| `call` | keyed by qualified name, such as `sqlite3.Cursor.fetchone`; sees argument types and the expected type. It returns an expression of calls, names, constants, fields and conditionals, which the checker then checks. It cannot return a lambda or a comprehension, since lowering is over, and cannot write to a record |
| `derived` | C made per call. `literals` is part of the key, so two web parameters of one type get two readers. `accepts` refuses while typing, with the library's own fix. `calls` names the program functions the C calls back |
| `codec` | how an opaque type or a model class is read from and written as JSON text; `codegen/edge.py` holds builtin types and asks for the rest |
| `finish` | after types: pydantic builds its schemas and checks frozen models. It reads the program and may only add errors |
| `entry` | FastAPI's route table and `main`; `concurrent` says that every function may run during an `await` |
| data | `D` is a dataclass of the library. A library may import the modules of those it `needs`, and no other |

Language forms are not libraries. `expand/run.py` first runs decorators, enums and flags, then the libraries in use, then adds source.
`async def`, `await`, spawn, join and "wait until C says ready" are language. `create_task`, `gather` and `wait_for` are names of the
`asyncio` library over them.

## 5. Contracts

| written in the source | missing: the error's edit | kind |
|---|---|---|
| `x: inout[T]`, `self: inout[Self]` | wrap the annotation, or add one to a bare `self` | safe |
| `x: own[T]`, `own[Callable[...]]` | wrap the annotation | safe |
| `-> borrow[T]` for a part of a parameter | wrap the result | safe |
| `global NAME` in the function that changes the value, also in place | the line after the docstring, one for all the names a function leaves out; an existing `global` line gets them | safe |
| type of a parameter, result or field, `-> None` and `-> NoReturn` included | the type the check worked out, when it is one type | safe |
| type of an empty module table | the type of the first store | safe |
| `x: dict[str, Any] = {...}` for a display of mixed values | the annotation | safe |
| `item = d[k]` after `d[k] = item`, when `item` is used again | that line; the key goes into a variable first when it is not plain | safe |
| `.copy()` where a value is used after it was handed over | the copy | unsafe: CPython then holds two objects |
| result of a FastAPI route | `-> T`, and `response_model=None` when the decorator names no model, because FastAPI reads the annotation as the model | safe |
| type of a route parameter | the type `web/classify.py` picks today | unsafe: the OpenAPI document gains a type |

An edit adds the imports it needs, `from __future__ import annotations` included. A safe edit changes nothing CPython prints.

**What the compile path does.** It reads signatures, checks each body once and reports every `Missing` as an error. It holds no table of
what a body suggested about a signature. These readings of the six rules are decided:

- A contract is trusted as written. The result of a `borrow` function keeps every argument borrowed that can change and is not `own`.
- A lender reads what it is given, so it needs no `inout` for what its caller does later. The caller may change the lent part where it may
  change every argument the part may come from; otherwise the error asks for `inout` on its own parameter. The hidden `$change` copies are gone.
- A temporary may be given to `inout[T]`, written or not, since nothing else can see it.
- A new value for a parameter (`text = text.strip()`) needs no contract: it does not change what was given.
- An override writes its base's contract, and the definition is checked, since a call through the base trusts the base's line.
- Setters, `__setitem__` and `__delitem__` write `self: inout[Self]` (14 places in `tests/run`, `tests/ui` and the solutions).
  `__init__` and `__post_init__` do not: the object is being made, so no caller gave it.
- `main` and `__init__` write `-> None`; 15 definitions in the tests and solutions leave it out on one line.
- A field first set in `__init__` writes its type there: about 251 places in the task solutions and 259 in `tests/run`, an upper bound.
- `app.state.NAME` is a field and is typed where it is first set: 16 places in 8 files.
- A `re.Match` parameter gives `str | None` for each group. Which pattern it came from is followed inside one function only.
- A new list whose items belong to someone else has no written form, so it is rejected and the error shows the copy. This removes
  `viewing`: 1 of 87 solutions, 4 files of `tests/run/ownership`, and 43 `view_*` cases of `tests/ui/ownership` that change their error.
- A route function follows the same rules; `web/params.py` reads contracts through `syntax/contracts.py`.

**Inside one function** nothing is written and nothing is checked twice:

| today's table | one-pass form |
|---|---|
| `taking`, `lent` | an immutable value is copied where a borrow would conflict; the borrow report lists the copies, `mir/copies.py` places them |
| `borrowing`, `owning` | the checker records `Use.BIND`; `mir/pointers.py` picks the form of the local by the table below |
| `optional` | `x = None` opens a type that the next assignments settle before the first use; otherwise the error writes `x: T \| None = None` |
| `unstable` | a loop head drops the narrowing of each name the loop assigns |
| `computed` | an expression needed twice always goes through a temporary |
| `reshaped`, `keyed` | decided where the type is known: the writer of a route's answer, and `typeck/typed_dicts.py` |
| `shared` | a fixpoint inside `check_borrows`, by the answer to question 3 |

| values assigned to a local | form | changed through it | moved out of it |
|---|---|---|---|
| only places | a borrow | when each source may be changed | error, edit `.copy()` |
| only new values | an owner | yes | yes |
| both, immutable type | an owner; a place is copied | no change exists | copied |
| both, type that can change | a pointer to the place or to a hidden owner | when each place may be changed | where dataflow proves it owns; otherwise the error above |

**What `--fix` does.** It checks, closes the set of `Missing` over callers that hand a parameter on and over overrides, writes every
edit, and checks again until a round writes nothing. The limit of 10 rounds goes. Until the repository is converted, today's loop is kept as
`fix/learned.py`, a second engine. The two must propose the same edits on every source before the loop is deleted.

## 6. Steps

One row is one small PR, or one PR per item where it says "each". **(p)** marks steps that agents may do at the same time as the other
(p) steps of that part, on files that do not overlap. The coordinator alone runs programs and edits `driver.py`, `pyproject.toml`,
`docs/internals/architecture.md` and single lines in `typeck/callee.py`, which agents hand over as text.

"Same C" compares the C and the errors of programs before and after in a normal form: definitions sorted, numbered names replaced by their
content. A sample runs after each edit, all programs once per merge. Every step also passes `scripts/check --quick`; the full check runs
once before a merge to `main`, which may hold several steps.

### Part A: safety net

| step | files | deletes | verified by | status |
|---|---|---|---|---|
| A1 land `perf/next`: fast tree walk, result caches, commit check of changed parts; link this file from `README.md`, which a repository test demands | `syntax/walk.py`, `scripts/check`, `tests/support/native.py`, 127 files; `README.md` | `ast.walk` and visitor copies | full check, cold and warm | done: C of 1,861 programs unchanged, 436 s to 355 s of CPU; full check 11 min 12 s with an empty cache, 9 s with a full one |
| A2 comparison tool, and counters that may only fall: runs per program and the table that caused each, library names, abstract methods | `tests/support/`, `tests/repo/` | nothing | two runs on one commit are equal | done for the C: `tests/support/compare.py`; the counters are repository tests |
| A3 baselines: tests, `bench/run.py`, `bench/web.py`, 100 tasks, time per stage and of the C compiler | this file | nothing | numbers in section 10 | done, but the time per stage was read from profiles and not kept |
| A4 dead code and small copies; `web/collect.is_main_guard` ignores the operator, so a test comes first (p) | about 12 modules, 6 headers | about 130 lines | same C |done: same C for all 1,864 programs with the old headers |

### Part B: fewer runs, no new rule

B1 is first. B2 to B6 run together, where B2 leaves the files of B5 and B6 to those steps, then B7. B8 to B10 are one line of work, beside part C.

| step | files | deletes | verified by | status |
|---|---|---|---|---|
| B1 a written `inout` takes a temporary; a walked parameter may have a mode | `typeck/callee.py`, `typeck/check.py`, `lowering/walks.py` | `Param.inferred` in `passed` | `tests/ui/ownership`, new run case | done: a written `inout` takes a new value; walking a linked structure while changing it compiles |
| B2 contracts by hand in the compiler's own typethon source, `inout` and `own` (p, four agents) | `library/`; preludes in `stdlib/`; those in `web/` and `models/`; generators such as `models/source.py` | nothing | same C; no learned mode for a library name | done: C of 1,852 of 1,861 programs unchanged, the rest differ in line numbers, one copy less and the order of temporaries |
| B3 `shared` settled in the borrow checker (p) | `mir/borrowck.py`, `mir/effects.py` | `shared` | same C, run count | done: same C |
| B4 temporaries for repeated reads (p) | `lowering/unpacking.py`, `choices.py`, `lower.py`, `stores.py` | `computed`, `Lowered.doubled` | `tests/run`, `bench/run.py` | done without a temporary for every repeated read: only where a class of the program defines the operator, so C is unchanged |
| B5 a route's writer chosen after types (p) | `web/handlers.py`, `collect.py`, `program.py`, `typeck/web_calls.py` | `reshaped` | `tests/web` | done |
| B6 `TypedDict` in the checker, `update` as field stores (p) | `typeck/typed_dict_calls.py`, `models/typed_dicts.py`, `middle/typed_keys.py` | `keyed`, its rewrite before types | 17 files that use it | done |
| B7 parse and join once | `driver.py`, `resolve/project.py` | file reads inside the loops | same C, time | done: `Project` in `resolve/project.py` joins; a run reads the files again, because a kept copy of the tree costs 12% more memory in every program and only a rerun, which E11 removes, uses it |
| B8 `optional` and `unstable` in one pass | new `typeck/choices.py`; `typeck/assignments.py`, `typeck/narrow.py` | 4 tables | `tests/run/optionals`, `tests/ui/optionals` | done: `optional`, `unstable`, `loose` and `strict` live in `typeck/choices.py`, and one that grows checks that function again, not the program |
| B9 an immutable value is a copy to the checker and a reference in MIR where nothing changes it | `typeck/assignments.py`, `loops.py`, new `mir/sharing.py`, `mir/check_bodies.py` | `taking`, `lent`, `LoopKind.COPIED`, `own_copies` | `tests/run/ownership`, sanitizers, `bench/run.py` | done: 272 s of CPU for all programs instead of 295 s, no text copied that was not before; a body whose borrow is in the way of a change is borrow-checked again, without the front end |
| B10 borrow or own by the table of section 5, and the edit for a use after a store | new `mir/pointers.py`; `mir/check_bodies.py`, `lowering/stores.py`, `mir/conflicts.py`, `typeck/assignments.py` | `borrowing`, `owning`, `moved`, `reread` | the same, and `tests/fuzz` | done: decided for each function in MIR without another front-end run; `print([ys])` after `ys = xs` with `xs` still used is now an error, as `print([xs])` is |

### Part C: shared tables and the interface

C1 to C4 run together. C5 to C8 follow in this order, C6 after B8 and B10, which edit the same files; C9 runs beside them after B10.

| step | files | deletes | verified by | status |
|---|---|---|---|---|
| C1 one import table (p) | `syntax/imports.py`, `expand/module_names.py`, core readers of `asname` | scans in the core | same C, `tests/run/modules` |done for the core; readers in `stdlib/`, `web/` and `models/` move with their library in part D |
| C2 one scope table (p) | `syntax/scopes.py`, `lowering/closures.py`, `resolve/resolve.py`, `project_rename.py` | about 10 other answers | same C; a run case for each difference |done for closures, substitution, the project renamer and the helpers of `astutil`; `Resolver` keeps its ribs for loops and branches; copies in `stdlib/`, `web/` and `validate/` move in part D |
| C3 one argument binder (p) | `syntax/arguments.py`, `typeck/callee.py`, `lowering/keywords.py` | copies in the core | same C, `tests/ui/functions` |done: same C |
| C4 one contract reader and one annotation reader (p) | `syntax/contracts.py`, `syntax/annotation_parts.py`, `typeck/collect.py` | `moded`, `is_moded` | same C |done: same C |
| C5 union and number conversions out of `WebSite` | `typeck/dispatch.py`, `codegen/web.py`, `codegen/models.py` | `HELD` | same C | done; `codegen/unions.py` |
| C6 `FnCtxt`, `Entries`, `Site` and the five low modules, over today's `Checker` | `typeck/context.py`, `callee.py`, `narrow.py`, `places.py` | about 70 declarations | same C, `lint-imports` | done with F1: `typeck/state.py` holds `FnCtxt` and `Entries`, `typeck/native_calls.py` the `Site` a library's check gets |
| C7 `Library`, `Hooks`, `registry()`, `expand/run.py`; today's calls become entries in their present order; repository tests read headers and modules from the registry | `middle/library.py`, `libraries/__init__.py`, `driver.py`, `tests/repo/test_layout.py`, `tests/repo/test_duplicates.py` | the order by hand | same C | done, in `driver.expand` without `expand/run.py`: `Library.stages`, `finish` and `serves` replace the calls by hand, in the nine phases of `Phase`; the order is below |
| C8 `@native` and `@opaque`; headers and link flags by declaration; first users `digest`, `passwords`, `signal` | `typeck/native_calls.py`, `codegen/natives.py`, `codegen/headers.py`, `link.py` | text searches for prefixes, `codegen/digest.py`, `password.py` | same C, header order as a set | headers and link flags done, as data: `Library.headers` lists each `Header` with its needs and flags, a native, a type and a `CText` name the files they need, and `tests/repo/test_declared_headers.py` refuses a search for a C name and a header whose `needs` leave out one whose names it uses; `@native` and `@opaque` in typethon source are not needed: the data already names the types, the C, the headers and the flags of a native in one place, and the two decorators would be syntax only the compiler could use |
| C9 the MIR builder as state and functions | `mir/build*.py` | seven chained classes, 23 abstract methods | same C | done; `mir/build_state.py` holds the state |

The order C7 found, each read from what a stage looks for and writes:

- `pydantic` names are read before module names; constants are written out after them and before the dataclasses of routes, which read `Field`.
- Decorators are applied after the dataclasses of routes, which are decorators too, and before every other library.
- Forms of `contextlib`, `anyio`, `struct`, `pathlib`, `csv`, `functools`, `argparse`, `random`, `os`, `signal` and the HTTP client write names of
  libraries in typethon, so they run before `include_library`. The digest, JWT and password functions run after it.
- `CORSMiddleware(allow_origin_regex=...)` writes a call of `re`, so it runs before the patterns are compiled; it stands between the digest and the JWT functions, so an
  error of each still shows in one run.
- `fields` and `astuple` are written between flags and enums; patterns, URL types and `asyncio` after enums.
- `TypedDict` classes exist before a model that is one is refused, and that refusal ends the run before the web stages.
- `sqlmodel` writes calls of `sqlite3` and models; `fastapi` writes models, and tells `pydantic` whether an answer needs the fields that were given.
- `Any` comes last, because models, `asdict`, `fastapi`, the JWT functions and the HTTP client ask for it.
- After type checking `pydantic` finishes the models before `fastapi` checks their schema names.

### Part D: libraries

D1 to D4 prove the interface, in order, and it may change only there. D5 to D11 then run together, one agent per folder. D12 to D15 are in order.

| step | files | deletes from the core | verified by | status |
|---|---|---|---|---|
| D1 `sqlite3`: derived `row`, `pack` | its folder | `typeck/sqlite_calls.py`, `codegen/sqlite.py`, 5 intrinsics | its tests, leaks | done: the core holds no name of `sqlite3`; the queue of `asyncio` uses the same interface |
| D2 `edge`: `Any` and the text of builtin types are core; `codec` hook; as a trial, one web parameter reader and one model with a validator | `typeck/any_*.py`, `codegen/json.py`, `web/json_value.py`, `mir/build.py` | `into_json` editing the program, `PRELUDES`, `EXTERNAL` | `tests/web`, `tests/server/test_json_runtime.py` | done otherwise: `Any` is core, and its C and the reader and writer of every type are `libraries/json/`, which a call reaches through what it `asks`; `libraries/json/crossing.py` holds how a class crosses |
| D3 `uuid`, then `decimal`, as opaque types with a codec | their folders | `decimal_check.py`, `decimals.py`, about 20 intrinsics | `tests/run`, `tests/web`, `tests/compiler/test_operators.py`, `bench/run.py` | done: `OpaqueT` with `OpaqueRules` in `middle/types.py`, and its exceptions as `Errors` of its record |
| D4 `asyncio`: names over spawn and join; queue; one awaitable native of `http_client` | `typeck/awaits.py`, `mir/build_await.py`, `codegen/coroutines.py` | names in the core, `codegen/sync.py`, `FUTURES` | `tests/run/functions`, `tests/server` | done: the names of `asyncio` are in `libraries/asyncio/calls.py` over spawn, join and the built-in futures, and a `CoroT` carries the C future it is |
| D5 the files of `library/` that no row below names, as folders; `resolve/library.py` (p) | `library/`, `stdlib/library.py`, `forms.py`, `factories.py` | `MODULES`, `OVERLOADS`, `library_objects.py` | same C | done: each is `libraries/NAME/definitions.py`, named by its record; the mechanism alone is `expand/library_definitions.py` and the three `expand/library_*.py` modules below it, and `typeck/library_objects.py` stays without a library name |
| D6 `math`; `time`; `random`; `os`; `sys` with `logging`, each (p) | their folders | `math_calls.py`, `system_calls.py`, `middle/system.py`, `system_rewrite.py`, `SystemFn` | `tests/run/modules`, `bench/run.py` | done |
| D7 `filesystem`, `pathlib`, `csv`, `io` (p) | their folders | `fs_calls.py`, `middle/fs.py`, `fs_lower.py` | `tests/run/modules` | done; `Path` is a `Distinct` type a library declares over `str`, checked by `typeck/distinct.py` |
| D8 `datetime` (p) | its folder | `temporals.py`, `datetimes.py`, 8 `NamedT` | `tests/run`, `tests/web`, `bench/run.py` | done: with `zoneinfo` |
| D9 `re` (p) | its folder | `pattern_calls.py`, `codegen/re.py`, `regex.py`, `regex_compile.py` | `tests/compiler/test_regex.py` | done: `libraries/re/` holds its forms, its C, the pattern compiler and the matcher's tables |
| D10 `http_client`, `httpx`, `requests`, `urllib_request`, `jwt`, `anyio` (p) | their folders | `codegen/http.py`, `CLIENT_VALUES`, `HEADER_READS` | `tests/server/test_client.py` | done: `libraries/http/`, `libraries/auth/`, `libraries/anyio/` |
| D11 `struct`, `contextlib`, `argparse`, `dataclasses`, `functools`, `collections` (p) | their folders | `dataclass_calls.py`, five modules of `expand/` | same C | done |
| D12 `pydantic`: move; codec and validators; `finish`, each | its folder | `codegen/models.py`, `dump_specs.py`, `email.py`, `url_types.py`, `Effects.hooks` | `tests/run/models`, `tests/web` | done: `libraries/pydantic/` holds its stages, forms and tables |
| D13 `pydantic_settings`, `sqlmodel` (p) | their folders | two calls in `driver.py` | their tests | done: `pydantic_settings` adds a `ModelKind` to `pydantic` through `extends` |
| D14 `fastapi`: move; readers and writers; `entry`, each | its folder | `web_calls.py`, `codegen/web*.py`, `web_model.py`, `Program.web` | `tests/web`, `bench/web.py` | done: `libraries/fastapi/` holds its stages, calls, C, `main` and data; the core knows only `Program.serves` |
| D15 the empty packages go; the name counter becomes a rule at zero | `pyproject.toml`, documents | `stdlib/`, `library/`, `web/`, `models/`, `openapi/` | section 8 | done: the five packages are gone, and what `stdlib/` held is in `expand/`, because it runs between two expansion stages; `tests/repo/test_core_names.py` fails on a library name in a core package |

### Part E: contracts, beside part D

E1 needs C4 and B10. E2 to E4 run together. From E5 on the order is fixed, and E8 is one PR per kind. E9 needs E5 and D9; D14 starts after E3 and E9.

| step | files | deletes | verified by | status |
|---|---|---|---|---|
| E1 `Signature` split from `Func`; `declare/`; the module body checked first | `middle/program.py`, `typeck/collect.py`, `check.py` | `collect_items`, 5 stops | same C, `tests/ui` | done without the new record: `typeck/collect.py` reads every signature before any body, the module body is checked first, and `test_one_pass` checks the bodies last first and gets the same errors. `Func` keeps a function's locals beside its signature, since two records read by the same 40 modules would only add a name |
| E2 `borrow[T]` accepted and checked for parts of parameters; loans from the signature (p) | `__init__.py`, `syntax/contracts.py`, `typeck/statements.py`, `mir/borrowck.py`, `codegen/vtables.py`, an explanation page | the `$change` copies, `RefMode`, the tables `inferred`, `changing` and `fixed` | new run and ui cases; one web case for the OpenAPI document | done: a function that returns a part of a parameter without `borrow[T]` gets `move-out-of-borrow` with the edit, the loans of a written lender come from its signature, and a caller that changes the lent part needs the right to change every argument it may come from; a part of a module value is written the same way (E11) |
| E3 contracts on route functions; the route edit with `response_model=None` (p) | `web/params.py`, `classify.py`, `handlers.py`, `rewrite.py` | `handler_annotation` | the fixed program's `/openapi.json` equals the original's | done for `inout` and `own`: a route parameter may carry a contract, the web stages write `inout` on every request they pass on, and a handler takes one request; a route may leave its types out, as `docs/reference/language.md` says, so no error asks for a result type and the edit with `response_model=None` is not needed |
| E4 `global` for a change in place: error and edit (p) | `mir/module_changes.py`, `validate/function_rules.py` | the refusal beside a nested reader | `tests/ui/constants` | done: the function that makes the change writes it, also for a nested function or lambda in it, and a caller writes nothing, by the answer to question 2; the refusal beside a nested reader stays only where the function gives the name a new value |
| E5 `Missing`, `fix/`: closure, edits, `fix/learned.py` as second engine | new `fix/`; `cli.py`, `mir/conflicts.py` | the unsafe `inout_fix` | `.fixed` files; both engines agree on every source | not needed: each contract became an error with its edit in turn (E8), so the old loop never had to run beside a new one, and `inout_fix` is gone; `check --fix` applies the edits of a check and checks again |
| E6 rewrite `tests/run`, `tests/web`, `bench`, `examples`, `docs` with it, one folder per PR (p, agents review) | sources only | nothing | output equal to before | done for `inout` and `own` (87 files) and for types (153 files, 412 edits), and for `borrow` (27 files), each by `--fix`; `global` too, where the function makes the change or lends what its caller changes |
| E7 rewrite `tests/ui` with reviewed `.err`; by hand the programs in test strings (19 files) and `tests/fuzz` | those tests | nothing | each `.err` keeps its code | done for `inout` and `own` (32 programs) and for types (62), and for `borrow` (12), each `.err` keeps its code and message; `global` and lenders of module values done, in `tests/fuzz` too |
| E8 a missing contract is an error: result; parameter type; field; module table; `inout`, `own`; mixed display; use after a store; list of borrows; `borrow` after question 1; `global` after question 2 | `declare/`, `typeck/statements.py`, `mir/borrowck.py` | the kind's tables; `inferred_params.py`, `constructor_fields`, `stores.py`, `walks.py` | a ui case with `.fixed` for each; 100 tasks after `--fix` | result, parameter type, field and module table done: `typeck/inferred_params.py` reports each and writes the type where there is one answer, and the three `Modes` tables that learned them are gone; `inout`, `own` and `borrow` of a parameter done: `middle/contracts.py` writes the edit; a returned list of borrows done: the error writes the copy, and `viewing` is gone; the rename for `xs = sorted(xs)` and for a value of another type done: `typeck/renames.py` writes it with `syntax/rebinding.py`; `borrow` and `global` of a lender of a module value done |
| E9 guesses of libraries: `web/state.py`, `web/classify.py`, `stdlib/re/flow.py` across functions | their folders | `match_shapes` over callers; `guessed` moves to `fix/` | `tests/web`, 8 functions that take a match | done: a match a function is given may lack any group, as its signature says. `state.py` and `classify.py` read only the value assigned, signatures and defaults, which FastAPI itself defines, so they guess nothing across functions and stay |
| E10 `effects.py` becomes `summaries.py`, after questions 2 and 3 | `mir/effects.py`, `variants.py`, `borrowck.py` | `lent_from`, `Roots`, `Signature`'s facts | `tests/ui/ownership`, `tests/fuzz`, sanitizers | done: `mir/summaries.py` holds the facts that have no written form, `mir/lending.py` the loans a signature gives, and `mir/chains.py` the calls an error names |
| E11 delete the loop | `driver.py` | `modes.py`, `Wanted`, `checked_bodies`, `add_copies`, `fix/learned.py` | one run per program | done: `middle/modes.py` and `checked_bodies` are gone, and `test_one_pass` fails when a stage runs twice for a program without a web app. The borrow checker passes over a program once too: `mir/changing.py` finds before it which lent values are changed. Inside one function a check still starts again when it learns something about a local, 44 times for 13,815 functions, and a body is borrow-checked again after `mir/sharing.py` or `mir/pointers.py` gives it another form, 37 times for 12,380 bodies |
| E12 one front-end run for a rejected program | `driver.py`, `items.py`, `diagnostics/errors.py`, new `validate/module.py`, each stage | `Items.doomed`, `Diagnostics.restart` | `tests/ui/diagnostics`, `tests/compiler/test_one_pass.py` | done but for web programs: each stage records the error of an item, and `errors.settle` takes the item and its users out there; `items.py` stays as the one place that knows which item an error belongs to. The loop in `front_end` stays for a program with a web app, because `libraries/fastapi/` writes routes, dependencies and state of many items into shared functions, and for a stage that raises instead of recording |

### Part F: functions, documents, Python boundary

| step | files | deletes | verified by | status |
|---|---|---|---|---|
| F1 each remaining mixin to functions, lowest first, about 12 PRs | `typeck/` | `context.py` (820 lines), `Checker`, 212 abstract methods | same C, `ty check`, `lint-imports` | done in one step: 56 modules in one order, each importing only those below it |
| F2 split files that only the line limit divided (p, one agent per file) | `callee.py`, `borrowck.py`, `c_types.py`, `validate/syntax.py`, `lower.py`, `astutil.py` | nothing | same C | `validate/syntax.py` and `lowering/lower.py` done: 9 and 5 modules, one job each, every definition moved unchanged; `typeck/callee.py` (5 modules), `mir/borrowck.py` (3) and `codegen/c_types.py` (15) done the same way; `syntax/astutil.py` done: seven new modules of `syntax/`, and four that took what was theirs |
| F3 language guide from the six rules; `docs/internals/architecture.md` with one row per library; "one method per kind" in `CLAUDE.md` reads "one function" (p) | `docs/`, `CLAUDE.md` | paragraphs about guessing | examples run as tests | done: 695 lines and `skills/typethon/`; the word in `CLAUDE.md` is left to its owner |
| F4 `inout[list[T]]` for Python callers | `codegen/extension.py`, `exports.py` | its refusal | `tests/output/test_extension.py` | done: a list, dict or set whose items never change is written back into the caller's object; a list of lists is still refused, as writing it back would replace the inner lists the caller holds |
| F5 a changed module is built when Python imports it | `importer.py`, `manifest.py` | nothing | `tests/output/test_importer.py` | done: `typethon.importer.install()` builds a module listed in `[tool.typethon] modules` when Python imports it, keyed by its sources and the compiler |
| F6 part 2 of the plan: old tasks, 50 new tasks, 20 ordinary Python programs | outside the package | nothing | numbers in section 10 | done |

## 7. What is deleted

- **Guessing:** `middle/modes.py` with its 28 tables, `Wanted`, `Modes.add_copies` and the `$change` copies, `RefMode`, `Func.viewing`,
  `typeck/inferred_params.py`, `check.constructor_fields`, `statements.infer_return` and its family, `lowering/stores.py` (key first
  moves to `mir/build/`), `lowering/walks.py`, `class_shape.changes_self`, `known_modes`, and the 18 empty `CompileError`s that ask for a new run.
- **Loops:** `driver.checked_bodies`, and the loop of `driver.front_end`, which only web programs still need. `Items.doomed` and `Diagnostics.restart` are gone.
- **Library knowledge in the core:** 11 modules of `typeck/`, 13 modules of `codegen/`, 7 of `middle/`, `Extern`, `SystemFn`, `NATIVES` tables,
  `SYNC_CLASSES`, `CLIENT_VALUES`, `LENDING_CLASSES`, `HIDDEN_TYPES`, `MODULE_CALLS`, and each text search that picks a header.
- **Declarations without logic:** `typeck/context.py`, `BuildContext`, 26 mixins, seven chained builder classes.
- **Second answers:** copies of import tables (`asname` is read in 21 files), scope analysis (11), argument binding (10) and annotation reading (2).
- **Dead code:** `loop_ref`, `Signature.packed`, `NATIVE_VALUES`, `MARKER`, the `URLLIB_` names, `VIEWS`, six unused abstract methods, `tt_timeout`
  and its helpers, `tt_loop_stop`, `tt_loop_signal`, `tt_block_on_thread`, `tt_dec_copy_abs`, `tt_dec_copy_negate`, the `TT_HAS_FD_FORGET` branch,
  `TT_LIST_INDEX`, `tt_cookies_parse`, `tt_dt_put_text`.
- **By the answer to question 4:** `libraries/asyncio/shared_locals.py` (813 lines).

No test is dropped. A program the rules forbid becomes a run case with its edit and a ui case with its error, and the PR lists both.

## 8. Tests that hold the finish criteria

The new tests go in `tests/repo` unless a folder is named. Each starts as a count that may only fall and ends as a rule.

| criterion | test |
|---|---|
| no rerun | `test_one_pass`: the front end runs once per program, accepted or rejected, and each expression, body and borrow check is done once per name; a layout test finds no import of `fix` outside `cli.py` |
| no guess table | `test_layout`: no `Modes`, no empty `CompileError` that asks for a run; `inout`, `own` and `borrow` as text only in `syntax/contracts.py`; `--fix` proposes nothing for any library source |
| a body reads only signatures | bodies checked in reverse order give the same errors and the same C in normal form |
| no library name in the core | words come from each `Library`: modules, exported names, opaque types, C prefixes; none occurs in `typeck`, `mir`, `codegen` or `middle`. Ordinary words count only as whole strings and imports. `lint-imports` forbids the core to import `libraries` |
| one folder, one library | for each library: the registry without it loads, a program that imports it is refused, and one small program generates C, which needs no C compiler; a static check finds each C name and import that `needs` does not list |
| no duplicate code | `tests/repo/test_duplicates.py` as today, and one owner each for `asname`, `Annotated`, stored names and argument binding |
| no unused code | each top-level name, method and runtime function is used in `src`, with hook and table names read from the tables: `test_unused` and `test_unused_runtime` |
| a rejection has its edit | `tests/repo/test_fixes.py`: each contract has a `.fixed` file that writes it; `tests/suites/test_ui.py`: a second `--fix` of each `.fixed` file changes nothing |
| state and functions | `tests/repo/test_layout.py`: no abstract method and no inherited class in `typeck` and `mir`, except data classes |
| tasks, edits per 100 lines | the grading script; not a repository test; results in section 10 |
| run speed, compile time at most half | `bench/run.py`, `bench/web.py`; compile time is `typethon check` on the 100 tasks, with the full build beside it |
| full check within 3 minutes, no failure | `scripts/check` prints its time and fails above the limit, cold cache measured separately |

## 9. Whose design each choice follows

Read by an earlier survey at the commits of 2026-12-22 and 2026-12-23.

| choice | source |
|---|---|
| signatures first, then each body once, from signatures only | rustc `rustc_middle/src/queries.rs` (`fn_sig` and `mir_borrowck` are separate), `rustc_borrowck/src/type_check/mod.rs` |
| guessing only on the error path, to print an edit | rustc `rustc_hir_analysis/src/collect.rs:recover_infer_ret_ty`; Mojo removed inferred argument modes in 2025 because a body must not change its signature |
| safe and unsafe edits | rustc `MachineApplicable` and `MaybeIncorrect` |
| failed items stay | rustc `ty::Error` |
| one state object, functions, a table without logic | mypyc `irbuild/builder.py`, `expression.py`, `visitor.py`; rustc `FnCtxt` and `TypeckResults` |
| libraries leave the checker first, smallest first | Clang's split of `Sema`, which began with OpenACC in llvm-project#84184 |
| natives as signatures without a body | rustc `library/core/src/intrinsics/mod.rs`; fields for failure, ownership and headers from mypyc `ir/ops.py:PrimitiveDescription` |
| methods of opaque types declared in library source | rustc, which declares the methods of its primitive types in `library/core` (from memory, unchecked) |
| `expand` by claimed name; `call` by qualified name after types | rustc `rustc_builtin_macros/src/lib.rs`; mypy `plugin.py` and mypyc `irbuild/specialize.py` |
| one folder per library, found through a table | CPython `Modules/` and `config.c.in`; not ty, where 13 core files import `types/dedicated/` |
| one scope table | CPython `Python/symtable.c` |

## 10. Baseline and results

Three commits are compared: `b6796428`, where the work started, `dfe4f952`, where the answers of section 11 were given, and the commit
that holds this table. All with four workers on the same machine, which other programs shared, so CPU time stands beside the wall time.

| measure | `b6796428` | `dfe4f952` | now |
|---|---|---|---|
| tables of guesses in `middle/modes.py` | 28 | 3 | 0, the file is gone |
| programs of 819 whose front end or borrow check runs twice | | the loop stood | 0; a program with a web app and an error still starts again |
| `typethon check` on the programs of `tests/run` and `tests/web` that `b6796428` accepts too | 21.3 s | | 8.4 s |
| the same for those `dfe4f952` accepts | | 11.5 s | 11.2 s |
| 100 old tasks whose output equals CPython's, the edits written by `--fix` | 54 | 96 | 94, and 6 that rule 3 rejects because tasks share a local |
| those 6, solved from the errors alone | | | 5 after one round, 1 after two; one of them found a bug of the compiler, a dataclass with a task in it |
| new tasks, solved from the skill and the errors within three rounds | | 48 of 50 | 49 of 50 other ones, no memory error; the last exports an async method, which an extension module cannot |
| unseen Python programs ported, same output and no sanitizer report | | 20 of 20 | 20 of 20 other ones, 18,634 lines |
| their changed lines that `--fix` wrote | | 6 of 24.3 in 100 | 243 of 6,799, 3.6 %; the goal was half |

The last row counts other programs in each column, so the two numbers do not show a trend.

Why the other lines of the 20 unseen programs changed, as the agents that read each change sorted them (6,610 by their count):

| cause | lines |
|---|---|
| a feature typethon does not have | 1,959 |
| values whose type is known only at run time | 1,001 |
| types with more than one answer | 882 |
| objects shared between owners | 859 |
| classes made or changed at run time | 633 |
| ownership with more than one answer | 525 |
| a caller that follows a changed function | 284 |
| a feature left out | 201 |
| a `None` the program never tests | 169 |
| code that needs no replacement | 97 |

1,317 of those lines, 20 %, have one answer, so a `--fix` that wrote every one of them would reach 23 %. The rest needs a decision, a feature
or another design. 97 features were left out; the ones that came up most are `%` and `str.format` with a template built at run time, a bound method kept in a
variable, `MutableMapping` and `Sequence` as bases, `binascii`, `bytearray`, `warnings`, `pickle`, `re` over `bytes`, a `struct` format built at run time,
and `next` of an object with `__next__`.

The full check, wall time and CPU time:

| case | before (`ff161b01`) | now |
|---|---|---|
| the compiler changed and the C did not | 168 s | 129 s, 196 s with other programs on half of the cores |
| an empty cache | 550 s, 1,856 s of CPU | 506 s, 1,509 s of CPU |
| all the C changed | 552 s | 410 s, 1,165 s of CPU, with other programs on half of the cores |

The goal of three minutes with all the C changed is missed. Of the 1,165 seconds, the C compiler takes 466 (the optimized modules 180, the optimized
programs 155, the sanitized programs 131), this compiler 374 (writing C 240, extension modules 88, checking 46), joining and reducing the C 52,
the cache 35, and running the programs, the servers and pytest the other 238. The same work took 976 seconds of CPU and 309 seconds in the quietest
run, before the last savings of about 140 seconds, so about 840 seconds of CPU, 210 seconds with four workers, is the least this suite can take
on a machine that does nothing else. Three minutes need 720. What is left to take out is the `-O3` of the programs and modules that
users get, which would test other code than they run, or a compiler that is faster than one written in Python.

Run time of `bench/run.py`, the median CPU time of runs in turn, and requests per second of `bench/web.py --only typethon`:

| program | `b6796428` | `dfe4f952` | now |
|---|---|---|---|
| nbody | 0.117 s | 0.117 s | 0.118 s |
| sort | 0.647 s | 0.638 s | 0.633 s |
| words | 0.266 s | 0.266 s | 0.268 s; the machine code of its hot loop is that of `b6796428`, and two copies of one file differ as much |
| scan | 0.696 s | 0.699 s | 0.699 s |
| plain JSON | | 201,579 | 202,059 |
| path and query | | 185,897 | 186,926 |
| JSON body, one model | | 171,423 | 170,249 |
| list of 100 models | | 58,108 | 57,706 |
| `await sleep(0)` | | 193,901 | 192,769 |

The best of three runs in turn stands for each route, and the differences are within 1 %.

### Speed and missing features, from `11b41f2e` on

**The language.** Each of these was refused at `11b41f2e` and now prints what CPython prints, with a program in `tests/run`:

- a template that only the running program knows, `fmt % (a, b)` and `fmt.format(a, b)`, with CPython's exception for a wrong one
- `Mapping`, `MutableMapping`, `Sequence`, `Set`, `Iterable` and `Iterator` as bases, which give the methods the class leaves out
- `next(obj)` and `for` over a class with `__next__`, and `it = iter(xs)` kept in a local
- `__iadd__`, `__ior__` and the other in-place operators, with `self: inout[Self]`
- a `Protocol` as the type of a list item, a field or a result
- a task kept in a field and awaited there, `asyncio.TaskGroup`, `ExceptionGroup` and `except*`
- the value a generator returns, `x = yield from g()` and `stop.value`
- `float("inf")` as a default, an alias of a whole JSON value that names itself, and an encoding name held in a variable

**The library.** Added: `ast.literal_eval`, `atexit`, `binascii`, `bytearray`, `codecs`, `contextvars`, `difflib`, `dotenv`, `errno`, `html`,
`html.parser`, `http`, `http.client`, `http.server`, `ipaddress`, `mimetypes`, `pprint`, `shlex`, `unicodedata`, `warnings`, `webbrowser` and
`zipfile`. Filled in: `re` over `bytes`, `time` with `struct_time`, `copy.copy`, `tempfile.NamedTemporaryFile`, `logging` with handlers and
formatters, `hashlib.blake2b`, `itertools.tee`, `islice` of an iterator, `decimal.localcontext`, `subprocess.Popen` and `requests`, `httpx` and
`urllib.request` with files, sessions and proxies.

**Errors.** `tests/compiler/test_names_in_errors.py` breaks calls in a third of the programs of `tests/run` and fails when an error shows a name
that neither the program nor CPython has. An extension module gives Python its generators as iterators.

**Speed.** `bench/run.py` grew from 4 programs to 30, each with a Rust version, and fails when a ratio is over 1.15 times the one in
`README.md`. The time of typethon and its ratio to Rust, the same 30 programs with the compiler of `11b41f2e` and now:

| program | `11b41f2e` | now |
|---|---|---|
| nbody | 0.113 s, 0.95x | 0.113 s, 0.96x |
| sort | 0.587 s, 1.17x | 0.580 s, 1.23x |
| words | 0.259 s, 1.38x | 0.148 s, 0.81x |
| scan | 0.681 s, 1.40x | 0.407 s, 0.89x |
| sort_key | 0.324 s, 1.90x | 0.134 s, 0.84x |
| sort_records | 0.230 s, 1.71x | 0.066 s, 0.51x |
| dict_text | 0.220 s, 1.11x | 0.153 s, 0.95x |
| dict_ints | 0.132 s, 1.04x | 0.127 s, 1.05x |
| set_ops | 0.142 s, 0.49x | 0.138 s, 0.51x |
| objects | 0.388 s, 1.00x | 0.343 s, 0.94x |
| text_methods | 0.755 s, 1.71x | 0.193 s, 0.45x |
| matrix | 0.208 s, 1.71x | 0.140 s, 1.16x |
| format_numbers | 0.424 s, 1.64x | 0.086 s, 0.35x |
| concat | 0.874 s, 2.37x | 0.221 s, 0.61x |
| split_join | 0.803 s, 1.88x | 0.333 s, 0.98x |
| json_read | 1.434 s, 4.48x | 0.236 s, 0.70x |
| json_typed | 0.430 s, 2.46x | 0.214 s, 1.27x |
| json_write | 0.572 s, 2.97x | 0.228 s, 1.19x |
| regex_find | 0.667 s, 3.08x | 0.154 s, 0.69x |
| regex_sub | 0.633 s, 3.00x | 0.171 s, 0.80x |
| file_read | 0.430 s, 1.73x | 0.239 s, 0.98x |
| closures | 0.135 s, 1.22x | 0.140 s, 1.25x |
| generators | 0.489 s, 1.91x | 0.331 s, 1.32x |
| async_tasks | 1.466 s, 7.93x | 0.075 s, 0.40x |
| datetimes | 0.550 s, 1.41x | 0.199 s, 0.50x |
| decimals | 0.711 s, 1.94x | 0.438 s, 1.18x |
| graph | 0.158 s, 1.50x | 0.135 s, 1.29x |
| bytes_scan | 0.410 s, 2.25x | 0.182 s, 1.00x |
| tree | 0.206 s, 1.30x | 0.214 s, 1.28x |
| tokenizer | 0.544 s, 3.18x | 0.223 s, 1.28x |

The slowest is 1.32 times Rust, 20 of 30 are within 1.1 times, and none is slower than CPython. What made the difference:

- an `Any` holds the tree of its JSON value, where it held the text and read it again at each `d["k"]`. Reading 3,000 items took 763 ms and
  takes 0.4 ms; 30,000 take 3 ms
- values of up to 1,024 bytes come from pages of one size, and a text that grows keeps the room of its block
- a sort orders by a number read from each item first
- a pattern skips the places where no match can start
- a float with a fixed number of digits is rounded in 128-bit integers, where `snprintf` ran three times for each one

`bench/web.py --only typethon`, requests per second, the best of three runs in turn:

| route | `11b41f2e` | now |
|---|---|---|
| plain JSON | 198,864 | 203,765 |
| path and query | 179,418 | 193,909 |
| JSON body, one model | 164,438 | 171,468 |
| list of 100 models | 54,974 | 77,340 |
| `await sleep(0)` | 194,292 | 199,698 |

### Twenty unseen programs

**How they were chosen.** Names of PyPI were drawn at random with a fixed seed for each of five kinds: command-line tools, data processing,
bots, small web servers and scripts that call an API. A package stayed when its licence is MIT, BSD, Apache, ISC, Unlicense or CC0, it was
uploaded since 2022, it has an entry point and 200 to 2,000 lines in at most 14 files, and it needs only libraries typethon knows. The odd ones
of each list served to improve the compiler, and the first four even ones of each kind were opened only after the compiler was frozen at
`f651344e`. One package without a working entry point was replaced by the next even one. Agents that knew only the skill ported them, and other
agents gave each changed line its cause.

**What changed.** 1,736 of 14,037 lines, 12.4 in 100. `--fix` wrote 413 lines, of which 263 are still in the ports.

| cause | lines | share |
|---|---|---|
| a type that is not written | 540 | 31.1 % |
| classes and attributes made at run time | 402 | 23.2 % |
| ownership | 262 | 15.1 % |
| a feature typethon does not have | 197 | 11.3 %; the goal was at most 10 % |
| values whose type is known only at run time | 186 | 10.7 % |
| code that needs no replacement | 91 | 5.2 % |
| no cause, a feature left out, a caller, sharing | 58 | 3.3 % |

836 of those lines have one answer and `--fix` wrote 263 of them, 31.5 %. The goal was 70 %. Of the 551 that
the first `--fix` output does not hold word for word, 224 write only a type, 103 only a contract or a copy, 70 both, and 154 have other causes.

The missing features that cost the most lines: a function value that changes or keeps its argument (55, added since), `signal.signal` with a
function (14), `C(**d)` of a dict (13), a method of an object as a decorator (12), `getpass.getpass` (12), an import inside a function (14),
`smtplib` (8) and `__name__` of a function value (8).

**What they do.** All 20 build without a memory error and print the same under CPython. The native output is the same for 18: `cli04` does not
read `REQUESTS_CA_BUNDLE`, and one message of `data04` for a wrong JSON input has other words. Two are ported in part, as a child `python3` runs
what is left: `bot08` (`importlib`, `inspect`, threads) and `data02` (`unittest`, a replaced `sys.stdout`). Left out elsewhere: `smtplib` and
traceback logging in `bot02`, a watcher thread and `ThreadingHTTPServer` in `web08`.

| program | lines changed | in 100 | times as fast as CPython |
|---|---|---|---|
| api02 arkforge-trustlayer-client | 46 | 6.1 | 9.5 |
| api04 jaguardb-http-client | 79 | 5.4 | 9.4 |
| api06 downloads-sorter | 34 | 6.8 | 4.2 |
| api08 jisho-scraper | 83 | 25.5 | 12.3 |
| bot02 bot-chassis | 269 | 24.2 | 6.3 |
| bot04 shopbot-shield | 148 | 23.0 | 3.1 |
| bot08 dogbot | 178 | 54.3 | 1.6 |
| bot10 telegram-stars-tracker | 183 | 10.0 | 5.9 |
| cli02 qc-lab-tools | 33 | 1.7 | 2.2 |
| cli04 oauth-cli-tool | 19 | 6.6 | 7.8 |
| cli06 startagent-cli | 29 | 2.4 | 4.7 |
| cli08 intent-hub-cli | 9 | 3.5 | 10.5 |
| data02 json-test-runner | 244 | 69.7 | 1.0, the child process |
| data04 chronically-needs-csv | 9 | 3.8 | 2.3 |
| data06 csv-fix | 32 | 11.6 | 3.1 |
| data08 csv2md | 28 | 10.3 | 2.9 |
| web02 itf-tennis-api | 53 | 23.9 | 4.8 |
| web04 pritunl-webclient | 38 | 10.2 | 17.2 |
| web06 war-dashboard-data | 4 | 1.2 | 4.4 |
| web08 ai-office-dashboard | 218 | 16.6 | 5.1 |

The times are of whole runs of a few milliseconds to seconds, so the start of CPython is part of them.

The compiler was improved with these programs afterwards. `--fix` then writes 42.5 % of the same one-answer lines, which says nothing about
other programs, so it does not count as a result.

### Twenty more unseen programs

After the round above, the compiler was improved for its two unmet goals and frozen at `c830f754`. Twenty other programs were then chosen in the
same way, with another seed. Three of the first choices, whose entry runs none of the program's own code, were replaced by the next even ones
before any compiler result was seen.

**What changed.** 1,436 of 12,614 lines, 11.4 in 100.

| cause | lines | share |
|---|---|---|
| a feature typethon does not have | 609 | 42.4 %; the goal was at most 10 % |
| a type that is not written | 379 | 26.4 % |
| ownership | 214 | 14.9 % |
| classes and attributes made at run time | 110 | 7.7 % |
| values whose type is known only at run time | 74 | 5.2 % |
| a test for `None`, a caller, a feature left out, no cause | 50 | 3.5 % |

641 of those lines have one answer. The first `--fix` wrote 334 of them, 52.1 %, where it wrote 31.5 % in the round above, and repeating it added
none. Run again on the ports between the rounds of porting, as a user would, it wrote 386, 60.1 %. The goal was 70 %.

**Why the missing features cost so much more.** The programs changed, not only the compiler: two of them held a stand-in for a whole class,
`urllib.robotparser` (123 lines in `api12`) and `requests.auth.HTTPDigestAuth` (88 in `web04`). Without those two features the share is 32.5 % of
the other 1,225 lines, so the goal is missed without them too. The share of a single program goes from 0 to 81 %, 27 % in the middle. A round of
twenty programs therefore says how often a feature is missing at all better than it says the exact share.

The 58 missing features that were named cost, after those two: a coroutine function passed as a value (55), `asdict` of a dataclass with enum or
tuple fields (53), `build_opener` and the handlers of `urllib.request` (52), an import inside a function of a file that computes values when it
loads (30), `partial` of a library function (22), `__eq__` whose `isinstance` test has an `else` (18), pydantic's `validator` (17), a function
nested in the one that builds an `argparse` parser (17), an `argparse` epilog made by a call (12) and `subparsers.choices` (12). Small ones that
ordinary programs use: a `for` over a generator expression, `n in range(a, b)`, `any` of values that are not `bool`, `isinstance(x, A) or
isinstance(x, B)`, `x is False`, `datetime.utcnow`, `json.dumps` of a dict with `int` keys and of a `TypedDict`, `urlopen(context=)` and
`read(n)` of its response.

**What they do.** All 20 build without a memory error, and print the same under CPython. The native output is the same in every run for 16. The
others: `api02` words two connection errors otherwise, `bot10` writes its help at 80 columns whatever `COLUMNS` says, `data06` reads the version
of a package when it is compiled, and `web06` sent a header CPython refuses, which is fixed since. The runs of `bot04` and `bot10` reach little
more than their command line. The ports lost behaviour: `web06` can no longer refuse a redirect, which may then get the API key; `web08` ignores
`verify_ssl=False` and always checks the certificate; `web08` and `cli06` do one after another what a thread pool did.

**Bugs found and fixed.** Porting stopped at three, which were fixed after the freeze, and no other change was made for these programs: a function
without a result type whose `return x if c else None` was taken for one that returns nothing, a union with a `Path` that did not compile beside
one without, and an `Any` made from a union that may hold an object, which raised also for a text.

| program | lines changed | in 100 | for a missing feature | times as fast as CPython |
|---|---|---|---|---|
| api02 spliit-client | 17 | 3.6 | 0 | 4.4 |
| api04 stealth-scraper-benchmark | 45 | 11.3 | 27 | 3.7 |
| api10 cloudflare-stream-downloader | 15 | 3.6 | 4 | 2.1 |
| api12 scrapp-taxonomy | 221 | 18.4 | 180 | 4.5 |
| bot04 tvmazetgbot | 91 | 18.3 | 21 | 2.0 |
| bot06 purposebot-mcp | 60 | 24.3 | 31 | 3.0 |
| bot08 robot-recovery-bench | 9 | 3.4 | 1 | 5.8 |
| bot10 py-discord-hook | 237 | 29.5 | 102 | 10.8 |
| cli02 specgate-cli | 50 | 5.4 | 32 | 0.9, child processes; 3.3 alone |
| cli04 read-write-edit-tools | 17 | 3.8 | 1 | 2.7 |
| cli06 threatpulse-cli | 94 | 6.7 | 9 | 5.0 |
| cli08 aishwarya-task-manager-cli | 21 | 10.0 | 11 | 3.5 |
| data02 aif-parser | 42 | 6.0 | 4 | 3.5 |
| data04 report-volo | 82 | 19.8 | 22 | 8.3 |
| data06 clw-csv | 11 | 4.2 | 2 | 4.7 |
| data08 decision-log | 43 | 10.5 | 17 | 1.2, child processes; 3.3 alone |
| web02 pc28-api | 65 | 8.1 | 31 | 4.3 |
| web04 fronius-web-api | 143 | 24.3 | 92 | 17.3 |
| web06 parlay-api | 60 | 5.1 | 16 | 4.5 |
| web08 web-check-mcp | 113 | 11.2 | 6 | 4.8 |

### What blocks 144 programs, counted

The 58 missing features of the round above came from one program each, so filling that list would not help the next twenty. From
`ee12ecb9` on, the errors were counted over many programs first, and the features and fixes that several of them need were made first.

**How the programs were chosen.** Pure wheels of PyPI uploaded since 2022 with a licence that allows use, an entry point, 200 to 2,000 lines in at
most 14 files, and imports that typethon knows, picked at random with a fixed seed from the names that look like a command line tool, a data
tool, a bot, a web server or an API client. 174 were found: every bot name there is was tried and only 14 fit. None was run; only the output of
`check` and `check --fix` was read. 20 of them and 10 reserves, picked by another seed, were locked before the first compile: `spade-client`,
`temuploader`, `vac-client`, `pwhl-client`, `telegram-messager`, `gh2discord`, `kicad-bot`, `DingtalkChatbot`, `dotguard-cli`,
`ic-test-socket-engineering-tools`, `writefreely-cli`, `was-cli`, `json2toon`, `json-glance`, `seclog-lite`, `donelogger`, `prompt-mcp-server`,
`webhook-replay`, `tria-hr-api` and `qblox-remote-server`. The other 144 are the programs the compiler was improved with, so their numbers
show where the work went, not that the goals are met.

**What was left after `--fix --unsafe-fixes`, as programs and errors.** An error can hide another, so the count was repeated.

| error | first count | after two rounds |
|---|---|---|
| one answer, or several: a parameter without a type | 31, 310 | 20, 143 |
| a method typethon does not have, or a wrong receiver type | 13, 61 | 7, 185; two programs hold most of them |
| an attribute the class does not declare | 13, 23 | 6, 15 |
| a value `argparse` needs when the program is compiled | 11, 16 | 2, 2 |
| a module typethon does not have | 10, 10 | 0, 0 |
| a name its module lacks | 22, 53 | 10, 28 |
| `getattr` and `setattr` by a computed name | 9, 11 | 5, 5 |
| a value that may be `None` | 9, 11 | 2, 2 |
| a blocking socket call | 8, 20 | 0, 0 |
| an `Any` used where a `str` is needed, or ordered | 15, 27 | 0, 0 |
| the type of a variable that cannot be told | 9, 20 | 9, 20 |
| a use of the object before `__init__` has set every field | 7, 7 | 3, 3 |

Between the first count and the second the errors of the 135 programs that compile in both fell from 1,497 to 1,120, and between the second and
the third those of 142 from 1,249 to 1,087. Most parameters that are still without a type have several answers, as one that is only
tested with `not x` or shown with `%s`, and the rest wait for another error of the program.

**What `--fix` no longer hides.** `verify=False` and a refused redirect, which two ports of the round above lost, work as in CPython or are an
error. An option of `requests`, `httpx` or `urllib.request` that typethon cannot keep is refused by name. Four edits or conversions that changed
what a program does without a word were found on the way and fixed: a type written from the wrong call, a test of a value that is always `None`
taken out with the wrong branch, an `Any` that was read as the type of the value beside it, and a client that answered for a closed one.

### Twenty programs that stayed locked

The 20 of the 174 programs below that were set aside by lot were not opened or compiled until the compiler was frozen at `6a1730d7`. One of the twenty, `api03`, only printed its usage, and the next in the list took its place before
any was compiled. The features and fixes above were made from the other programs, so only this section says how a program that nobody looked at fares.

**What changed.** 2,661 of 18,965 lines, 14.0 in 100; 12.0 for the program in the middle.

| cause | lines | share |
|---|---|---|
| a feature typethon does not have | 915 | 34.4 %; the goal was at most 10 % |
| a type that is not written | 686 | 25.8 % |
| refused on purpose, 209 of them in `web04`, mostly the bodies of `with self._lock:` | 523 | 19.7 % |
| ownership | 415 | 15.6 % |
| values whose type is known only at run time | 52 | 2.0 % |
| a caller, needless code, no cause | 70 | 2.6 % |

A missing feature changed 4.8 lines in 100, as in the round before; for the program in the middle it is 1.8 in 100 and 22 % of its changed lines.
So the goal is missed, and the measure of 100 lines did not move: half of the programs meet few missing features, and three (`web04`, `api01`,
`apir1`) hold 626 of the 915 lines.

1,265 lines have one answer. The first `--fix` wrote 408 of them, 32.3 %, and repeating it added none; run again between the rounds of porting it wrote
482, 37.8 %. The goal was 70 %. `web04` holds 223 of the 1,265 and got none: two errors about where the app is made stop the program before its other
errors are looked for, and most of its lines are the bodies of `with self._lock:`, which move to the left when the lock goes. `api04` and `data04` got none
either. Without `web04` the first run wrote 39.2 %.

**After an app no longer hides the other errors.** On `main` as it stood before, the first `--fix` wrote 413 of 1,264 lines, 32.7 %; now it
writes 555, 43.9 %. The programs, the ports and the count are the same, but these fixes were made after looking at the programs, so the number no
longer says how a program that nobody looked at fares. `web04` went from none to 119 of 223 and `data04` from none to 23 of 50; the other 18 are
unchanged. Three things did it: an app made in a function, a refused option of an app or a guard that does more is one error beside the others; the
fix for `threading` takes out each `with` over a needless lock and keeps its body; and an `Iterable[T]` that `__init__` takes is written `list[T]`.
Of the lines of `web04` that are left, most are ownership. One wrong edit was found and fixed: a variable that is tested for `None` was typed
without its `None`.

**The features that cost most.** An app made in a function, `create_app()` (181 lines), `choices=` of `argparse` known only at run time (135),
`json.loads` with `object_pairs_hook`, `parse_float` and `parse_constant` (78), the `idna` codec (65), an `int` above 64 bits (49), a parser kept in the
namespace by `set_defaults(parser=p)` (41), a logging handler asked for its file and formatter (39), `None == x` as a test of `None` (32),
`xml.dom.minidom` (29), `parents=` of `argparse` from a parameter (35), an `argparse.Action` class (29) and `argparse.FileType` (15). 59 were named, 56 of them in one
program only and three in two, so filling a list from some programs does not empty the list of the next ones.

**What they do.** All 20 pass, build without a memory error and print the same under CPython. The native output of the frozen compiler was the same in
every run for 13. With the errors fixed that these runs showed, it is the same for 17. The other three,
`api04`, `bot04` and `web03`, word the error of a failed connection of `requests` without its `HTTPSConnectionPool(...)`, and `web03` ends with code 101
and another layout where nothing catches an exception.

The ports lost behaviour. Safety: `api01` no longer shows its client certificate; `web02` answers one request at a time and keeps the default
backlog, so a slow sender holds up the others; `cli04` no longer locks its history file; the lock of the `LeaseManager` of `web04` is gone, and nothing but the one
thread protects it; `apir1` stops with `OverflowError` at an integer above 64 bits and reads domains by a looser rule than the `idna` codec. `web01`
looks for changed files only when a line arrives.

One loss was an error of `--fix` itself: in `apir1` it took out `isinstance(tokens, bool)` of an `Any`, so `tokens: true` passed. When the compiler
checked a function a second time it had forgotten which names it reads as an `Any`. It is fixed on `main`, and the test stays.

**Bugs found and fixed.** Porting stopped at five, whose fixes were put into the frozen compiler: a condition over an item of a dict that may be `None` recursed
without end, a dict of `Any` made twice did not compile, `difflib` beside `subprocess` was refused, the field of a file was taken for a method of a
request handler, and the `timeout` of a handler could not be `None`. The runs showed four more, fixed on `main` only: an `Any` looked up in a set stopped the program,
`2**63 - 1` as a module constant did too, `urlopen` accepted a space in a URL, and `requests` sent a stray percent sign as it was and ignored
`REQUESTS_CA_BUNDLE`.

| program | lines changed | in 100 | for a missing feature | times as fast as CPython |
|---|---|---|---|---|
| api01 spade-client | 484 | 33.6 | 240 | 10.3 |
| api02 temuploader | 63 | 6.7 | 3 | 1.2, network calls |
| api04 pwhl-client | 16 | 4.1 | 6 | 11.2 |
| apir1 aifeed | 360 | 19.2 | 190 | 3.4 |
| bot01 telegram-messager | 62 | 18.6 | 31 | 11.7 |
| bot02 gh2discord | 82 | 10.0 | 7 | 4.9 |
| bot03 kicad-bot | 31 | 2.6 | 19 | 3.9 |
| bot04 DingtalkChatbot | 109 | 14.1 | 15 | 10.0 |
| cli01 dotguard-cli | 25 | 2.5 | 3 | 4.6 |
| cli02 ic-test-socket-engineering-tools | 3 | 0.2 | 0 | 3.4 |
| cli03 writefreely-cli | 128 | 11.4 | 45 | 4.4 |
| cli04 was-cli | 80 | 10.0 | 17 | 3.8 |
| data01 json2toon | 44 | 3.4 | 3 | 3.8 |
| data02 json-glance | 138 | 17.2 | 12 | 3.9 |
| data03 seclog-lite | 47 | 12.6 | 11 | 3.2 |
| data04 donelogger | 119 | 53.1 | 46 | 1.1, pauses |
| web01 prompt-mcp-server | 137 | 12.9 | 2 | 2.0, child processes |
| web02 webhook-replay | 204 | 12.9 | 68 | 5.4 |
| web03 tria-hr-api | 31 | 8.2 | 1 | 10.9 |
| web04 qblox-remote-server | 498 | 63.6 | 196 | 1.0, starts uvicorn |

### Twenty other locked programs

Twenty more programs stayed locked until the compiler was frozen at `1d40b40a`: the first four of each kind (API clients, command line, data, web) and one
reserve of each. All twenty were ported.

`web02` and `datar1` gave their places to the next reserve before any port, as the originals do not run under CPython 3.11. For `api01` the first `--fix` wrote
nothing, because of an error of the compiler that is fixed on `main` since; it stays in the count with none of its lines written.

**What changed.** 3,573 of 17,762 lines, 20.1 in 100. One program, `data04`, which reads a binary format, holds 1,208 of them, so both counts are given.

| cause | lines | share | without `data04` | share |
|---|---|---|---|---|
| a feature typethon does not have | 1,328 | 37.2 % | 891 | 37.7 % |
| a type that is not written | 1,068 | 29.9 % | 884 | 37.4 % |
| ownership | 500 | 14.0 % | 449 | 19.0 % |
| attributes made at run time | 251 | 7.0 % | 92 | 3.9 % |
| values whose type is known only at run time | 208 | 5.8 % | 22 | 0.9 % |
| objects shared between owners | 191 | 5.3 % | 0 | |
| left out or moved | 15 | 0.4 % | 15 | 0.6 % |
| a `None` the program never tests | 12 | 0.3 % | 12 | 0.5 % |

**What `--fix` wrote.** The goal was 70 %.

| | lines with one answer | the first `--fix` | run again between the rounds of porting |
|---|---|---|---|
| the twenty | 1,417 | 782, 55.2 % | 1,073, 75.7 % |
| without `data04` | 1,182 | 752, 63.6 % | 925, 78.3 % |
| the twenty locked programs above | 1,265 | 408, 32.3 % | 482, 37.8 % |

So the first run misses the goal. The programs differ from those above, so the rows do not show how much the compiler gained. `api03` and `data03` were ported in one go, without
`--fix` between the rounds, so the last column counts only the first run for them. `--fix` alone made none of the twenty acceptable: each needed an edit by hand.
The agent that ported the programs also gave each line its cause, without a second reader; the lines of `data04` were sorted in part by a script.

**Wrong guesses.** `--fix --unsafe-fixes` also wrote types that had to be taken back: `TextIO` and `str` for a file read as bytes (`data04`, where
only 30 lines of the first run stayed), `str` for a value of any kind (`data01`) and for an amount that is a `float` (`cli01`), `float` for a count (`webr1`), `bool` for an
amount and the class of the ledger for the headers of a request (`data03`), and in `web03`, `datar2` and `data03` it took out `isinstance` tests after it had guessed the type
that they test for.

**The features that cost most.** The table `locale.windows_locale` (412 lines, all in `data04`), threads (216), a class given as a value whose fields are read with
`get_type_hints` (214, all in `data02`), `uvicorn.Server` beside other work (121, all in `api03`), whole numbers over 64 bits (62), `typing.overload` with one method for an index and a slice (45),
`asyncio.open_unix_connection` (33), a deadline for a whole request of `http.server` (33), `MutableSequence` over a list that is lent (21), `uuid.UUID(bytes_le=)` (16),
functions in a tuple or dict beside other values (14) and `**kwargs` handed on to a library call with typed keywords (13).

**What they do.** All twenty build, and 319 cases print the same as the original under CPython. The native output is the same but for two cases of
`cli01`, where CPython warns once per place that a password is shown and typethon at every call. The cases of `data04` read files made for the
test, and `data01` got a small `rules.json`, because the package lacks its own. The commands of `api01` and `data02` only print a version, so a small program that
calls their classes was also run with the original and with the port, and printed the same. The classes of `api04` that save objects are compiled but no case
runs them. The ports lost behaviour:

- Work done in threads runs in order. `data03` serves one request at a time and has no deadline while it reads the head of one, and `api03` serves in the foreground, so its
  other commands can no longer run beside the server in the same process.
- The asynchronous client of `api01` waits on its socket without letting other tasks run, and its `generate` is a static method that takes the path and the number of the request.
- `data02` is given functions that read and write a row and set the times, in place of the class, and gives out copies of its items; it finds a wrong name of the primary key at the first item.
- In `api04` each object has a client of its own with the same settings, and the collections take no slice, have no `remove` and are looped over through `items()`.
- `webr1` no longer checks two lengths that are known only when it starts, and its `reload=` is gone.

Three errors of the compiler showed up and are fixed on `main`, after the freeze: a parser
argument with the name of a function imported from a library, the import that the edit for `bytearray` wrote, and an edit of `uvicorn.run` that could change what the program reads from `os.environ`.

| program | lines changed | in 100 | for a missing feature |
|---|---|---|---|
| api01 mlx-kv-client | 107 | 13.7 | 36 |
| api02 adam-network-client | 83 | 10.2 | 44 |
| api03 feedloop | 202 | 23.0 | 156 |
| api04 hse-sampletracker-client | 297 | 15.5 | 81 |
| apir1 reuters-scraper | 44 | 8.4 | 0 |
| cli01 personal-finance-cli | 86 | 9.2 | 0 |
| cli02 verbump-cli | 57 | 5.9 | 12 |
| cli03 contentrx-cli | 29 | 2.3 | 7 |
| cli04 coglog-cli | 18 | 7.3 | 2 |
| clir1 git-unmerged | 13 | 4.6 | 2 |
| data01 fpml-convert | 43 | 8.7 | 0 |
| data02 typed-json-db | 311 | 52.6 | 217 |
| data03 nano-receipt-ledger | 420 | 25.8 | 209 |
| data04 pyonenote-parser | 1,208 | 86.5 | 437 |
| datar2 auditclean | 52 | 13.0 | 0 |
| web01 forge-server-doctor | 102 | 14.0 | 6 |
| web03 agent-tasker-mcp-server | 324 | 19.5 | 91 |
| web04 markdown-mcp-server | 36 | 8.0 | 10 |
| webr1 cathedral-server | 71 | 8.0 | 4 |
| webr2 openai-responses-server | 70 | 7.7 | 14 |

### What must not get worse

| measure | `11b41f2e` | now |
|---|---|---|
| 100 old tasks that print what CPython prints after `--fix --unsafe-fixes` | 94 | 94 |
| their `typethon check` time, summed | 351 s | 323 s |
| 50 newer tasks as they are | 48 | 48; the edit of `--fix` makes one more pass, and one exports an `async` method |
| their `typethon check` time, summed | 65.8 s | 60.6 s |
| 366 examples of the FastAPI documentation accepted after `--fix` | 337 | 340 |

After the second round of unseen programs the counts are the same: 94, 48 and 340. The summed check times were 372 s and 67 s, with other work
on the machine. Run in turn with the compiler of `29055671`, which gave the "now" column, on 24 files of the 100 tasks, the check takes 41.3 s of
processor time against 40.0 s, 3.4 % more.

After the twenty locked programs the counts are again 94, 48 and 340. The check of the same 24 files takes 17.6 s of processor time against 17.1 s with
the compiler of `ee12ecb9`, 2.9 % more.

`bench/run.py` reported one program over its limit, `tokenizer` at 1.50 times Rust where the README has 1.28, while other programs used the machine. In
15 runs in turn with `ee12ecb9`, by processor time, it is 1.27, and its C differs only by a function it never calls and an error number. `json_typed`, `generators`, `tree`,
`graph` and `closures` are within 2.5 %. `json_write` was 5 % slower, because `json.dumps` copied each value to see whether it stands for
another; without that copy it is 3 % slower, 1.25 times Rust where the README has 1.19.

After an app no longer hides the other errors the counts are again 94, 48 and 340, and the summed check times are 338 s and 48 s.

`bench/web.py --only typethon`, requests per second, the best of eight runs in turn:

| route | `ee12ecb9` | now |
|---|---|---|
| plain JSON | 263,461 | 264,236 |
| path and query | 249,145 | 249,161 |
| JSON body, one model | 227,079 | 227,095 |
| list of 100 models | 89,817 | 85,904 |
| `await sleep(0)` | 249,833 | 246,859 |

The list of models is 4 % lower. The C that writes it did not change and the machine was in use, so the cause is not known.

### Linux, once at the end

The whole suite ran on Ubuntu 26.04 with CPython 3.14 and two workers: 15,873 tests passed and 393 failed. The causes, all fixed, and the
failed tests passed when they ran again:

| failed | cause | done |
|---|---|---|
| 354 | gcc 15 warned about C that part 1 had made faster: two statements on one line, and lengths whose range it could not see | each statement on its line, and `TT_KNOWN` states the range |
| 9 | the gcc test wanted nothing on stderr from programs that write a usage or a warning there | the test compares stderr with that of CPython |
| 18 | CPython 3.14 words the errors of unpacking, `dict`, `translate`, `literal_eval` and blake2 differently | the messages follow the running CPython, but `literal_eval` names only the kind of a node |
| 8 | errors that quote CPython 3.12 or later, and one case that needs a file | a `.3.12.err` for each, and the case is a project |
| 2 | Ctrl-C that comes together with the end of standard input was taken for the end | the signal is looked at first |
| 1 | `http.server` answers a broken request line otherwise since 3.13 | it answers as the running CPython does |
| 1 | the 4 GB of the machine ran out while a module was tested | nothing to fix; the test passes alone |

The whole suite on macOS with CPython 3.11 afterwards: 15,223 passed, 0 failed.

After the second round of unseen programs both suites ran once more. macOS: 16,189 passed, 0 failed. Linux: 17,296 passed and 16 failed. After the
fixes those 16 ran again, with 61 of the same or nearby programs, and all 77 passed; the rest of the Linux suite did not run on the fixed compiler:

| failed | cause | done |
|---|---|---|
| 8 | CPython 3.13 leaves comments out of `itertext`, and names the file, not the path below it, when `tarfile` extracts there | both follow the running CPython |
| 4 | CPython 3.12 added `typing.override` and moved the position of an f-string field | a `.3.12.err` for each |
| 2 | gcc 15 warned about a read of eight bytes near the end of the pool of literals, on a path no text takes | sixteen zero bytes follow the pool |
| 2 | the test worker died without a message; the cause is not known, and the second run found no sign of too little memory | nothing changed; both passed in the second run |

After the twenty locked programs both suites ran in full. macOS at `5b2c1847`: 17,310 passed and 6 failed, all of them one program that looks up `None` in a
set, which passed once fixed. Linux at `a1fcb8c1`, two workers: 18,532 passed and 3 failed; the 3 and all of `test_emit.py` and `test_memory.py`, 2,520 tests,
passed on `9329d1bf`. Both suites then ran once more in full on the last code, `72041600`: macOS 17,322 passed, Linux 18,542 passed, none failed, and
no test process died. What had failed on Linux:

| failed | cause | done |
|---|---|---|
| 2 | the test process died, as it had before without a known cause: the kernel stopped it because the 4 GB ran out. `tests/support/joined.py` kept every definition of every program it had joined, and the process grew to 2.3 GB | it forgets them after each group; the process stays under 400 MB |
| 1 | gcc 15 warned about `a = b = true` in the C of `asdict` | two statements |

## 11. Questions for the user, answered

| # | question | answer | done in |
|---|---|---|---|
| 1 | May `-> borrow[T]` lend a part of a **module value**? | Yes. While the result lives, every module value that can hold a `T` is lent, and the caller may change it only when the lender names that value in `global` | E8, E11 |
| 2 | Must a function that only **calls** one that changes a module value also write `global`? | No | E4, E6 to E8 |
| 3 | May the safety check read other bodies for facts that have **no written form**? They are: module values read, fields and parameters given another value, captured variables changed, and code run by `__del__`, `__str__` or a closing generator | Yes, only to reject, and the error names the chain of calls | E10 |
| 4 | May tasks change a **local** they share? | No. The error says to make it a module value or to hand it over with `own` | `shared_locals.py` deleted; the 5 programs that needed it are now a `task_shares_*` case of `tests/ui/functions` each, and a fixed program in `tests/run/functions` |
