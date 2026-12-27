# Python habits

Five programs were written as plain typed Python, the way a Python programmer writes them before reading this
README, and run through `typethon check` on 2026-12-04. The compiler rejected 32 lines. 22 were missing Python
features, 7 were ownership rules, and 3 were the `inout` annotation the language asked for then. Every missing feature now
compiles except the annotation under "Still missing". Of the 7 ownership rejections, two rules changed at once to
follow Rust's borrows; the table under "Ownership rules" gives the others as they were and as they are.

The programs are `tests/run/programs/habits_*.py`, each with the workarounds it needed.

| program | what it exercises |
|---|---|
| `habits_bank.py` | accounts in a list, a search that can fail, transfers between two accounts |
| `habits_dijkstra.py` | a dict of edge lists, distance tables, path reconstruction |
| `habits_life.py` | a grid of bools, neighbor counts, a new grid per generation |
| `habits_calc.py` | a tokenizer and a recursive-descent parser class |
| `habits_inventory.py` | records grouped by category, totals, a report |

## Fixed

| habit | before | after |
|---|---|---|
| `if a is None or b is None: return` | `this value is Account \| None` on the next use | narrowed as mypy narrows `and`, `or`, `not` |
| `first = accounts[0]` then `deposit(first, 25)` | `cannot change first` | a local borrow changes the element, as a loop variable does (Rust's `&mut xs[i]`) |
| `if num:`, `while stack:` on a str or list | `a condition must be bool` | empty is false, as PEP 8 recommends for sequences |
| `price * qty` | `cannot mix int and float` | `float`, with exact mixed comparisons as in CPython |
| `0 <= r < len(grid)` | `chained comparisons are not supported` | each operand evaluated once |
| `ch in "+-*/"`, `op in ("+", "-")`, `x in xs` | `in looks up a key in a dict` | substrings and `int`, `str`, `bool` items |
| `1 << 60` | `unsupported operator for int` | shifts and bitwise operators |
| `ch.isdigit()`, `int(tok)` | `unknown method`, `int does not take str` | Unicode tables taken from the running CPython |
| `[inf] * n`, `"-" * 10` | `unsupported operand types` | repetition; a list of mutable items is rejected because CPython repeats one object |
| `for dr in (-1, 0, 1)` | `can only loop over a list` | a tuple literal of one type |
| `out.reverse()`, `sorted(groups)` | `unknown method`, `sorted is not defined` | `reverse`, `sort` and `sorted` for `int`, `str`, `bool` |
| `[i.name for i in items]`, `sum(x for x in xs)` | `unsupported expression` | comprehensions and generator arguments lower to the loops already supported |
| `max(items, key=lambda i: i.price)` | `keyword arguments are not supported` | a `key=` lambda or function name becomes a list comprehension of keys, so functions need not be values |
| `f"{cat}: {total:.2f}"` | `unsupported expression` | f-strings with the format mini-language; a random test compares the output with CPython's `format` |
| `out = []` then `out.append(node)` | `cannot infer the type of []` | the first `append` or `d[k] = v` gives the item type, as mypy's partial types do |
| `richest = a` where `a` is a loop variable | `richest borrows a field or a list element` | `richest` borrows what `a` borrows, as Rust's reborrow `&*a` does |
| `", ".join(i.name for i in items)` | `cannot move out of a field` | `join` reads each item and appends it to one growing string, as itertools' `join` pushes `&str` pieces |
| `for a in xs` in two loops, one of which changes `a` | `cannot change xs while richest borrows it` | each loop gets its own variable when the name is used only inside its loops, as Rust's `for` binds a new one |

## Still missing

| habit | decision |
|---|---|
| `graph[a] = []` guarded by `if a not in graph` | keep the annotation on `graph`; mypy also asks for one when the first use is `in` |
| `graph.get(best, [])` for list values | accepted for reading and for a name that borrows it: the stored list, or a default list held in a hidden variable; a change through the name is accepted, one through the call itself, `graph.get(k, []).append(x)`, is rejected, and `setdefault` stores the default |

## Ownership rules

| habit | rule in the first survey | today |
|---|---|---|
| `return a` from a loop over a list | cannot move out of a loop variable; return the index, as Rust programs do | accepted: the function lends the element, as `fn find(&self) -> &Item` does |
| `return self.tokens[self.pos]` | cannot move out of a field or a list element; write `str(self.tokens[...])` | accepted: a `str` never changes, so it is copied |
| `groups[k].append(item)` inside `for item in items` | cannot move out of a loop variable | still rejected: CPython would put the same object in two lists; the error names `copy.deepcopy(item)` |
| `names.append(i.name)` | cannot move out of a field; write `str(i.name)` | accepted: the `str` is copied |

The `inout` annotation on `deposit`, `restock` and the parser methods was the one concept the language added. It may be
left out now: the compiler works out the mode from the body.

## Second survey

On 2026-12-08, 94 one-habit programs ran through `typethon check`, and each rejected construct was counted in two
corpora with `ast`: 2,394 application files (FastAPI services, data scripts, tools) and 670 library files (the
packages the test suite installs: pytest, rich, pygments, click, packaging). The share is the files that use the
construct at least once, and a row of several habits gives the share of its most common one. 80 programs were rejected; the order below puts constructs that cost no safety and appear
in many files first.

| order | habit | app files | library files | decision |
|---|---|---|---|---|
| 1 | `Optional[T]`, `Union[T, None]`, `NAME: Final = v` | 18.8% | 6.6% | accepted as `T \| None` and a module constant; `List`, `Dict`, `Set`, `Tuple` stay rejected, deprecated by PEP 585 |
| 2 | `d.get(k)` giving `V \| None`, `d.get(k, "")` for `str` values | 20.3% | 14.3% | accepted; a value that never changes is copied, as moves of `str` already are, and a list, dict or object value is lent as Rust's `HashMap::get` lends `Option<&V>` |
| 3 | `list(xs)`, `tuple(xs)`, `dict(pairs)`, `sorted(d.items())` | 5.6% | 10.0% | `list(x)` and the dict views accepted as the comprehension `[v for v in x]`; `tuple(xs)` gives a `tuple[T, ...]` |
| 4 | `{k: v for ...}` | 7.3% | 4.2% | accepted, with `dict(pairs)` as the comprehension `{k: v for k, v in pairs}` |
| 5 | `split(sep, maxsplit)`, `rsplit`, `splitlines`, `partition` | 3.8% | 12.1% | accepted; `rsplit(sep)` and `rpartition` search a byte-reversed copy with the same two-way search, so they stay linear |
| 6 | `@staticmethod`, `@classmethod`, `@property` | 9.6% | 9.6% | accepted, `@name.setter` included |
| 7 | `repr`, `next`, `max(xs, default=0)`, `float("inf")`, `int(s, 16)`, `a = b = 0`, `s[::-1]`, `f"{x!r}"` | 1.5% | 3.9% | `repr`, `f"{x!r}"`, `str(x)` and `f"{x}"` of lists, dicts, sets, tuples and objects, `float("inf")`, `a = b = 0`, `max(xs, default=0)`, `int(s, 16)`, `s[::-1]` and `next` of a generator's iterator accepted |
| 8 | `"{}".format(x)`, `"%d" % n` | 0.5% | 9.0% | accepted with a literal template, rewritten into the f-string it means |
| 9 | nested `def`, `isinstance` over a union, `yield`, `NamedTuple`, `*args`, a class with its own `__init__` | 6.5% | 25.8% | a class with its own `__init__`, `isinstance` over a union, `*args`, `NamedTuple` with fields only, `yield` in a function annotated `Iterator[T]`, nested `def` and functions passed to `Callable[...]` parameters accepted |
| 10 | `with open(...)`, `sys.argv`, `input()` | 5.5% | 9.0% | accepted; `sys.argv` and `input()` stay rejected in an extension module, which receives its data from Python |

## Abstract collections and type variables

On 2026-12-20 the parameters of 3,457 application files (the services and tools in the author's workspace) and 561
library files (pytest, rich, pygments, click, packaging) were counted with `ast` and `rg`. `Sequence[...]`,
`Iterable[...]` or `Mapping[...]` annotate a parameter in 2.1% of the application files and 14.4% of the library files,
and `TypeVar` appears in 1.0% and 5.9%, almost always as a plain `TypeVar("T")`. All of them were rejected at the
import. They are accepted now as generic functions, compiled once per set of argument types as Rust monomorphizes,
so they cost no speed and no safety; their ownership is checked where they are written, as Rust does; a bound to a class of the module and a generic class, compiled once per set of
type arguments, a generic method, compiled once per set of argument types as a generic function is, and a class extending a copy of a generic class are accepted as well, and constraints and `Collection` wait. Among the files that declare a type variable, a method with one of its own appears in 7 of 44 application files and 12 of 35 library files, a class extending a generic class in 5 and 5, and constraints in none, counted with `ast` on 2026-12-21.

An unavailable import, which `import sys` was then, reported "only def, class, imports and the guard may appear at the top
level", which reads as if imports were allowed; it now names the import and lists the ones typethon provides.

The surveys left these habits rejected by decision: `if n:` on an `int` or an optional, changing a parameter
without `inout`, two names for one list, `finally`, statements at the top level, a lambda stored in a variable and
`global`. All of them are accepted today: a second name borrows the list instead of owning it, a lambda is kept where its
type is written as `Callable[...]`, and an extension module still rejects a write to a `global` name.
