# Python habits

Five programs were written as plain typed Python, the way a Python programmer writes them before reading this
README, and run through `typethon check` on 2026-12-04. The compiler rejected 32 lines. 22 were missing Python
features, 7 were ownership rules, and 3 were the `inout` annotation the language asks for. Every missing feature now
compiles except two habits that stay rejected by decision. Of the 7 ownership rejections, two rules changed to follow
Rust's borrows and five stay.

The programs are `tests/run/habits_*.py`, each with the workarounds it still needs.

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
| `graph.get(best, [])` for list values | keep rejected; write `if best in graph:`. `get` returns a value, and a default list would be a hidden copy |

## Ownership rules that stay

| habit | rule | reason |
|---|---|---|
| `return a` from a loop over a list | cannot move out of a loop variable | the caller would alias a list element; return the index, as Rust programs do |
| `return self.tokens[self.pos]` | cannot move out of a field or a list element | the error names `str(self.tokens[...])`; Rust asks for `.clone()` the same way |
| `groups[k].append(item)` inside `for item in items` | cannot move out of a loop variable | CPython would put the same object in two lists; the error names `copy.deepcopy(item)` |
| `names.append(i.name)` | cannot move out of a field | the error names `str(i.name)` |

The `inout` annotation on `deposit`, `restock` and the parser methods is the one concept the language adds; each
error names it.
