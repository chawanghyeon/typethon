# The compiler in Rust

Which file does what, and where a new feature goes. The plan, the limits and the measured times stand in
[rust-compiler.md](../design/rust-compiler.md). `architecture.md` describes the compiler in Python that this one replaces.

## From source to program

| step | crate | takes | gives |
|---|---|---|---|
| parse | `compiler/syntax` | text | a tree in arenas, with forms of one meaning written one way |
| resolve | `compiler/resolve` | the trees of all files | which definition each name of a module stands for, constants as values, the order files load in |
| declare | `compiler/declare` | trees and names | classes, signatures and written types; it reads no function body except to see what a name is given |
| check | `compiler/check` | `World` of `declare` | a typed tree for each function, and errors with their fixes |
| mir | `compiler/mir` | typed trees | basic blocks with borrows, moves and drops |
| borrow | `compiler/borrow` | blocks | errors of ownership; it changes nothing |
| codegen | `compiler/codegen` | blocks | the text of LLVM, one for each unit, which clang compiles |
| store, driver, cli | `compiler/...` | units | machine code kept by content, linked with `sys` |

`library/` is the standard library in typethon. Its units are number 1 and up, the program is unit 0, and code asks which of the
two it has by `in_program`, never by the number.

## Where a new thing goes

| what is added | where |
|---|---|
| a module of the standard library | `library/NAME.py`. The compiler learns no name of it |
| a method of `list`, `str` and the like | `library/builtins/` |
| a call of the system | `sys`, as a function `tt_...`, and a function with the body `...` in `library/` that names it |
| a function of `library/` that the compiler calls itself | its name in `declare/src/name/names.rs`. Every check fails when `library/` lacks a name of that table |
| a new kind of statement or expression | `syntax`, then a function in `check/src/stmt` or `check/src/expr`, then existing forms of `mir` |
| a new kind of value, as an object of a Python package | one file in `check/src/expr` that answers a read, a call, an operator, a loop and a test of that value, and the one place in each of those that asks it first |
| a new rule about a class or a signature | `declare/src/class` or `declare/src/func` |
| a new rule about ownership | `borrow`, and the fix it offers there. `check/src/own` only decides what is lent, moved or copied |
| a new error | its code in `diagnostics/src/code.rs`, the text where the rule is checked |
| code written from a class, as a model of pydantic | not decided: stage 5 of the plan |

A file of a folder offers a function to the other folders with `pub(crate)` and to its own folder with `pub(super)`. Use the
smallest that compiles.

## `compiler/syntax`

`imported.rs` reads an imported form by its own name, so the later steps know one spelling: `enum.Enum` as a base,
`typing.Optional`, `collections.abc.Callable` and `dc` of `from dataclasses import dataclass as dc` each become the name of the
form, with the import that binds it. A name the file also gives to something else keeps the module in front, as `enum.Enum`.

`decided.rs` runs before that on the tree of the program alone: an `if` whose test is known when the file is compiled, as
`sys.version_info >= (3, 11)`, `sys.platform == "win32"` or a constant made of them, is replaced by the branch that runs, so the
other one may name what typethon lacks. The values come from the `__facts__` of the library module, each a text that holds a
literal, `platform@macos` only on that system. The imports under `if TYPE_CHECKING:` stand in its place, and a `try` that only
imports what typethon has loses its `except ImportError`. Rust decides the same by `#[cfg]`, before names are resolved.

A program of several files is one unit, as all files of a Rust crate are. `driver/src/project.rs` finds a file where CPython would, and
`syntax/src/files.rs` puts the text of each file that an import reaches before the line that imports it, which is the order CPython loads them in.
`diagnostics/src/parts.rs` keeps which part of the joined text came from which file, so an error, a fix and a traceback name the real one.
`files/linked.rs` then gives each name of another file its module, as `shop.store` and `add` joined by a letter no program can write, and takes the
imports of project files out. What one joined program cannot do as CPython does is refused in `files/refused.rs`: a name imported with `from` that
its own file gives another value, a cycle that reaches a name too early, and a file that only an import inside a function loads and whose
loading could be noticed (`files/quiet.rs`). An extension module is refused where another file holds a class or a value that a function gives
again, because Python would have a second one. `hoisted.rs` lifts the imports of the library inside functions to the top of the file under a name of
their own, and `declared.rs` gives the annotation of `version: str` to the assignment that follows.

`templates.rs` runs next and applies each decorator of the program whose types use a `ParamSpec`. For `@timed` above
`def add(a: int, b: int = 2) -> int` it writes four things in place of the function: `add$of`, which is the function with plain
positional parameters; `timed$add`, a copy of the decorator in which `P` is `[int, int]` and `func(*args, **kwargs)` is
`func(a$, b$)`; the value `add$by = timed$add(add$of)`, made when the module loads; and `add` with its written signature,
which returns `add$by(a, b)`. So defaults, keywords and `inout` work as written, and every later step sees plain functions. Of a
method, the copy and the value stand below the class. The names with `$` are not offered to Python. C++ makes a template into code
per use in the same way. A wrapper that reads `args` itself is refused, because the copy has no such tuple.

A module of `library/` whose name starts with `_` is shared by others, as `_days.py` (dates as numbers of days), `_clock.py` (the
clocks and zones of the system) and `_strptime.py` are by `time`.

A function of a module of `library/` with `@property` at the top level is called where its name is read, as `sys.stdout`.

## `compiler/declare`

`world.rs` holds `World`, the tables of the whole program, which every later step reads. It checks a body only through the one
function that `check` gives it, when a class or a result needs the body's answer.

### `class/`: what a class holds

| file | what it does |
|---|---|
| `classes.rs` | a class made for its type arguments: fields, bases, shown name |
| `setters.rs` | a class as written, and its methods by name, a setter as `name=` |
| `class_values.rs`, `body_values.rs` | constants of a class body, and fields that the body gives a start |
| `fields.rs`, `open_fields.rs`, `unset.rs` | fields that `__init__` sets, those without a type, and those a method reads before they are set |
| `bases.rs`, `base_parts.rs`, `supers.rs` | the bases of a class, and what the `__init__` of a base reads of the whole object |
| `mixins.rs`, `protocols.rs`, `overrides.rs` | a base that reads what only its subclasses have, protocols, and methods that replace another |
| `method_rules.rs`, `refused_methods.rs`, `crossing.rs` | the shape of special methods, those that are refused, and names that a class may not take |
| `data.rs`, `data_rules.rs`, `makers.rs` | `@dataclass` and its options, and the call that a class without `__init__` takes |
| `enums.rs`, `enum_parts.rs`, `flags.rs`, `records.rs`, `keyed.rs` | `Enum`, `Flag`, `NamedTuple` and `TypedDict` |
| `equals.rs`, `ordering.rs`, `shown.rs`, `members.rs` | whether objects can be compared, ordered and printed, and when a list fits a looser list |

### `func/`: what a signature says

| file | what it does |
|---|---|
| `funcs.rs` | `Func` and `Scope`, and when the body of a function is checked |
| `signatures.rs`, `functions.rs`, `values.rs` | parameters, defaults and results, the type of a function value, and values of a module |
| `owning.rs`, `parted.rs`, `parts.rs`, `paired.rs`, `lent.rs` | contracts that a function lacks: what it keeps, and what part of a parameter it returns |
| `declares.rs`, `goes.rs` | `global` statements, and whether control passes the end of a body |
| `generators.rs`, `iterators.rs`, `awaits.rs`, `withs.rs` | functions that yield, wait or serve a `with` |
| `infer.rs`, `method_read.rs`, `nested.rs`, `places.rs` | type variables bound from arguments, methods read as values, nested functions, properties |

### `kind/`: what a written type means

`kinds.rs` reads an annotation, `aliases.rs` a name for a type, `refined.rs` `Literal` and `NewType`, `any.rs` `Any`. `fit.rs` says
whether a value of one type fits another, `joined_types.rs` the one type of several values, `erased.rs` types without their
refinements, `narrow.rs` the places a test can tell something about, `open.rs` a container whose items are not known yet.
`errors.rs` and `chains.rs` hold what exceptions need.

### `name/`: what a name stands for

`names.rs` is the table of every name that the compiler takes from `library/`. `builtins.rs` lists the builtin names, `imports.rs`
and `import_fixes.rs` check imports, `absent.rs` and `near.rs` word the error for an unknown name, `renamed.rs` writes the edit that
gives a value a name of its own, `loading.rs` finds a name read before the module made it, `reach.rs` what a function may change,
and `unused.rs` takes out what nothing calls.

### `read/`: walks over a tree

`flow.rs` visits statements and expressions, `ahead.rs` finds the statement a place stands in, `given.rs` the names a tree stores, and
`evidence.rs` the type that a body shows for a result without checking it.

## `compiler/check`

`context.rs` holds `FnCx`, the state of the one function that is checked: its locals, what tests told about them, and the tree it
writes. `program.rs` runs the checks of a program in order.

### `expr/`: the value of an expression

| file | what it does |
|---|---|
| `exprs.rs` | the table from each kind of expression to its function |
| `places.rs`, `fields.rs`, `members.rs`, `objects.rs` | names, attributes and items that are read, members of a union, and methods found by name |
| `operators.rs`, `chained.rs`, `folds.rs`, `searches.rs`, `sides.rs` | operators, builtins such as `sum` and `sorted`, `in`, and a choice printed side by side |
| `equals.rs`, `ordering.rs`, `incomparable.rs`, `derive.rs` | comparisons, and the methods written for `==`, `<` and `repr` |
| `displays.rs`, `spreads.rs`, `spread_copies.rs`, `sequences.rs`, `columns.rs`, `trimmed.rs`, `backwards.rs` | displays and comprehensions, `*`, slices, patterns of sequences, `zip(*rows)`, a list filtered into its own name, `reversed` |
| `texts.rs`, `templates.rs`, `percents.rs`, `prints.rs`, `shown.rs`, `byte_values.rs` | f-strings, `format`, `%`, `print`, `bytes` |
| `packages.rs` | an object of a Python package: what a value becomes when it is given, and the check when it gets a type |
| `any.rs`, `keyed_reads.rs`, `refined.rs`, `type_of.rs` | `Any` read as a type, also as a `TypedDict`, literals and new types, `type(x)` |
| `visits.rs` | a library walks a value by its type, as `serde` does: `raw_visit(visitor, value)` calls `on_int`, `on_list` and so on of a class of the library, or `on_other` for what has none, and `raw_take_as(reader, holder)` calls `take_int`, `take_list` for the type that the holder keeps; a call of `f` whose result goes into a typed place calls `f__typed[T]` where the library has one |
| `constants.rs`, `values.rs`, `enums.rs`, `enum_parts.rs`, `flags.rs`, `records.rs`, `data.rs`, `keyed.rs`, `keyed_calls.rs`, `named.rs`, `makers.rs` | constants, values of a module, and the calls and reads of each special kind of class |

### `call/`: calls

| file | what it does |
|---|---|
| `calls.rs`, `sent.rs`, `builtins.rs`, `supers.rs`, `setters.rs` | what stands before the parentheses: a function or class, a method, a builtin, `super()`, a property that is set |
| `args.rs`, `keywords.rs`, `given.rs`, `mixins.rs` | arguments bound to parameters, `**`, and a mapping handed on |
| `infer.rs`, `fit.rs`, `aims.rs`, `protocols.rs`, `overrides.rs`, `iterators.rs` | type variables from arguments, and a value made to fit the type its place expects |
| `variants.rs` | which version of a library function a call picks, by its keywords or the count of its arguments; the makers of a library class are such versions too, as `Counter__1` |
| `ordered.rs` | refuses a set, a table, a view or an iterator where a `Sequence` is read by position |
| `tables.rs` | a library class made from a table or from keywords, as `Counter__1_table`, and `update` given a table or items. A library class marked `@apart`, as `OrderedDict`, takes over the fields and methods of another one, as `dict`, and never stands in for it, so a call on a `dict` stays direct |
| `steps.rs` | an iterator given as `Iterable[T]`: a copy of the function that takes the iterator itself, so each item is made when the function asks for it, as a Rust function over `impl IntoIterator` is compiled per type |
| `functions.rs`, `nested.rs`, `adapters.rs`, `method_read.rs` | function values, nested functions and what they capture |
| `bound.rs` | a call of a library function that gives a function: one marked `@binds`, as `partial`, holds its first arguments beside the function it is given, and one whose body is `return lambda item: ...`, as `itemgetter`, is compiled for the literals and types of the call, as Rust compiles a closure per type |
| `python.rs`, `shells.rs`, `families.rs`, `raised.rs` | what a module gives Python: the function that Python calls, the `def` with the written signature around one that a package is given, classes with their subclasses, and exceptions both ways |
| `signatures.rs`, `near.rs` | the error for a type left out, and for an unknown name |

### `stmt/`: statements

| file | what it does |
|---|---|
| `stmts.rs`, `flow.rs` | the table from each kind of statement to its function, and what a block does with control |
| `stores.rs`, `augmented.rs`, `unpack.rs`, `exchange.rs`, `deletes.rs` | assignments, `+=`, tuple targets, swaps, `del` |
| `loops.rs`, `sources.rs`, `turns.rs`, `walks.rs`, `paired.rs`, `open.rs` | what a loop reads, `while`, a name that walks a structure, a container that learns its item type |
| `tests.rs`, `narrow.rs`, `forget.rs`, `matches.rs`, `never.rs` | what a test tells, when that ends, `match`, functions that never return |
| `errors.rs`, `chains.rs`, `withs.rs`, `opened.rs` | `raise`, `try`, `__cause__`, `with`, `open` |
| `outside.rs` | builtins and statements given an object of a package, which Python answers |
| `generators.rs`, `awaits.rs`, `started.rs`, `running.rs`, `stopped.rs`, `answers.rs` | `yield`, `await`, tasks that start together, formats known only at run time, the value a generator returned, results of a body |

### `own/`: what is lent, moved or copied

`lent.rs`, `borrowed.rs` and `borrowed_items.rs` decide whether an argument or a result is lent, `contracts.rs` whether a place may be changed, `regions.rs` and
`last_use.rs` whether it is used again, `rebinds.rs` and `grouped.rs` a name given another value and `except*`, and `none_kept.rs`
a value that may be `None`.

### `fix/`: errors and edits that need more than their place

`unknown.rs`, `wrong_kinds.rs` and `refusals.rs` word errors, `answered.rs` takes out a test with one answer, `float_fields.rs` starts
a number as a float, `evidence.rs`, `open_fields.rs` and `added.rs` find a missing type, and `ahead.rs` the line before a read.

## `compiler/mir`

| file | what it does |
|---|---|
| `body.rs`, `state.rs` | blocks, places and steps, and what each reads and writes |
| `build.rs`, `stmts.rs`, `branches.rs`, `values.rs`, `places.rs`, `order.rs` | a typed tree as blocks, in Python's order of evaluation |
| `last.rs`, `owners.rs`, `webs.rs` | the last use of a value as its move, and who ends a value that a name points to |
| `drops.rs`, `unwinding.rs`, `turns.rs` | which value ends where, one shared way out for errors, and the order in which blocks are visited |

## `compiler/borrow`

| file | what it does |
|---|---|
| `assigned.rs`, `loans.rs`, `held.rs`, `live.rs`, `conflicts.rs`, `names.rs` | use after a move, loans, and the error for a conflict |
| `summary.rs`, `traced.rs`, `shallow.rs` | what each function reads, changes and ends, and where a lent value came from |
| `tested.rs`, `early.rs`, `kept.rs`, `replaced.rs`, `endings.rs`, `again.rs` | a tested value that may have changed, a module value used too early or ended too late, a changed function value entered again |
| `tasks.rs`, `waiting.rs` | what another task may change while an `await` waits |

## `compiler/codegen`

| file | what it does |
|---|---|
| `emit.rs`, `func.rs`, `calls.rs`, `places.rs`, `values.rs` | the LLVM text of a unit, a function, a call, a place and a value |
| `kinds.rs`, `widen.rs`, `tables.rs`, `marks.rs`, `ranks.rs` | the layout of types, a value as a wider union, tables of methods, and numbers by which values are sorted |
| `natives.rs`, `shared.rs` | the functions with the body `...` that are instructions, and the text every unit shares |
| `glue.rs`, `frames.rs`, `recursion.rs` | ending and copying a value, frames of generators and coroutines, the check of the stack |
| `borders.rs` | `main`, and the table that a Python module is made from |

## `compiler/driver`: machine code made once

The tests link 16 programs into one executable, and most of its code is the library, which every such group holds again. So each function is
compiled once, as rustc links a program with the one copy of a generic function that its library already holds:

- `joined.rs` joins the LLVM text of the programs and names each function, type and constant by a digest of what it means, which `digests.rs`
  works out also for functions that call one another in a circle. The same function has the same name in every group.
- A class table `@info` is named by its class alone, because it holds other methods in another program while the functions that name it stay
  the same. Where two programs of a group have different tables of one class, the entry of each program copies its own into place first.
- `shelf.rs` remembers which object file holds which function, and `gathered.rs` compiles only the functions no object holds yet. A function
  below `copied` bytes is also copied into each part that calls it, so it can be inlined: 300 in the tests, 9000 in a program a user builds.
- `units.rs` cuts the text into those parts. `typethon build` uses the same cut for a program above 700 KB, compiled in up to four parts.

`reach_virtuals` of `declare/src/class/overrides.rs` puts a method that a library class inherits into the slot of its highest base and sorts
the slots, so the order in which a program reaches them changes no library function.

## `library/builtins` at the border to Python

`packages.py` holds the class of an object of a package and every conversion, `outside.py` what makes classes and functions for Python, `raised.py`
exceptions, `frames.py` and `coroutines.py` generators and coroutines that Python steps. A file `library/NAME.module.py` stands in place of
`library/NAME.py` when a module is built, as `asyncio.module.py` does; `driver/src/home.rs` picks it.

## `sys`

Linked into every program, and the only place with `unsafe`. `python.rs` declares the functions of CPython, `module.rs` and
`calls.rs` make a module and take its calls, `objects.rs`, `frames.rs` and `waits.rs` are its classes, generators and coroutines, `packages.rs`,
`package_values.rs` and `package_errors.rs` call packages. `heap.rs`, `copy.rs` and
`deep.rs` memory, `small.rs` a short text on the stack, `output.rs`, `files.rs`, `clock.rs` and `start.rs` the system, `state.rs`, `strings.rs`, `text.rs`, `bytes.rs`, `letters.rs`, `casing.rs`,
`marks.rs`, `seek.rs` texts, and `numbers.rs`, `digits.rs`, `shortest.rs`, `parse.rs`, `formats.rs`, `specs.rs` and `ranks.rs` numbers as texts
and their order, `json.rs` a text in JSON form.
