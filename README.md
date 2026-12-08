# typethon

Python syntax with value semantics, compiled through C to a native executable. There is no garbage collector and no
reference counting: every value has one owner, borrows live only for the length of a call, and the compiler proves
both before it emits code.

```bash
uv sync
uv run typethon run examples/hello.py
uv run typethon build examples/hello.py -o hello
uv run typethon check examples/hello.py
uv run typethon mir examples/hello.py
uv run typethon build --module examples/hello.py
```

`--sanitize` builds with AddressSanitizer and UBSan. The C compiler is `CC` if it is set, otherwise the one CPython was
built with (`sysconfig`'s `CC`), and `CFLAGS` is added after typethon's flags, as setuptools reads them; warnings stay
warnings, so a newer compiler's new warning does not stop an install, while the test suite adds `-Werror`. Two
warnings stay off. Unused functions and parameters: the runtime is emitted whole, whether or not the program calls each
of its functions, and each helper takes the source line whether or not it raises. The helpers of each list, dict, set,
tuple and optional type are emitted only when the program, the runtime or another emitted helper names them, as a
linker's `--gc-sections` keeps only reachable sections; that leaves a fifth less C and the same compile time, since
clang drops an unused static function cheaply. Uninitialized
reads: the borrow checker proves every read follows an assignment, clang's own analysis tripled its memory on long
functions, and `tests/test_emit.py` still runs it on every test program. `mir` prints each function's MIR
before the borrow check, as rustc's `-Zunpretty=mir` does, so a rejected program can be inspected. `build` refuses an output path that would write over the source file or its C, as gcc refuses an input that is
also its output. A rejected program reports every error that does not follow from another, as rustc does: all problems in the
top-level shape, otherwise all problems in class fields and signatures, otherwise the first type error of each
function and the first borrow error of each function that type-checks. It prints each error with its code, its source line and a
mark under the span, as rustc does; `--format json` prints the same errors to stdout as a list of objects with
`code`, `message`, `file`, `start` and `end` (lines and columns from 1, columns in characters, the end exclusive, as
ruff's JSON output and LSP ranges count them), `notes` and `fix`. Each fix is `safe` when the fixed program
behaves under CPython as the original was meant to and there is one way to write it, `unsafe` when it may change
what CPython does or guesses one of several intents, and `display` when only a person can choose, as ruff
classifies its fixes; the help line names the kind. `check --fix` applies the safe fixes to the file and reports
what is left, and `--unsafe-fixes` applies the unsafe ones too. `check --module` checks an extension module
without building it. `typethon explain CODE` prints what a code means, with a rejected program and the accepted one,
as `rustc --explain` does, and `typethon explain` lists every code. C that the compiler rejects is a compiler bug: it is reported as an internal compiler error with exit code 101, as
rustc reports one.

## The language

A typethon file is a valid Python file. Programs that do not rely on the rules below print the same output under
CPython, and the test suite checks that for every program in `tests/run/` that has no `.out` file. The compiled
program runs `main()`; CPython runs it from the `if __name__ == "__main__":` guard, so every program ends with exactly
one guard that holds only `main()`, and nothing else runs in one and not the other. A name CPython would look up
must exist when CPython looks it up: `dataclass`, `inout`, `own` and `Self` need their imports, and a signature or
field annotation may name a later class, or its own class, only under `from __future__ import annotations`, because
CPython 3.11 evaluates those annotations when it runs the `def` or `class`.

```python
from typethon import inout, own


def push_twice(v: inout[list[int]], n: int) -> None:
    v.append(n)
    v.append(n)


def main() -> None:
    nums = [1, 2, 3]
    backup = nums.copy()
    push_twice(nums, 4)
    print(nums, backup)


if __name__ == "__main__":
    main()
```

### Values and ownership

- A variable holds a value, never a reference. `b = a` moves the value: `a` cannot be used again until it is
  assigned. Copies are spelled as in CPython and are always independent: `str(s)` for a string, `xs.copy()` for a
  list or dict whose elements are `int`, `float`, `bool`, `str` or tuples of them, and `copy.deepcopy(x)` after
  `import copy` for everything else. The compiler rejects `.copy()` where CPython would share inner objects, and
  every move error names the copy that fits the type.
- `int`, `float` and `bool` are copied on every use.
- A `str`, and a tuple or optional made only of `int`, `float`, `bool` and `str`, never changes, so sharing it and
  copying it look the same, as CPython shares strings. Such a value moves on its last use and is copied where a
  move would be rejected: `[i.name for i in items]`, `out.append(w)` in a loop over `words`, `t = s` followed by
  a use of `s`, or `seen.append(s)` for a read parameter `s`. Mojo copies its implicitly copyable values the same
  way and moves them on their last use.
- A value is freed when its owner is reassigned or the function returns.
- Fields and list elements of lists, dicts and objects cannot be moved out; copy them.
- `x = xs[i]` or `x = obj.field` borrows the element or field until `x`'s last use, and `xs` or `obj` cannot change
  until then. Changes through `x`, such as `x.balance += 1`, `x.append(0)` or passing `x` as `inout`, change the
  element in place, and then `xs` or `obj` cannot be read either until `x`'s last use, as with Rust's
  `let x = &mut xs[i]`. A name that borrows can borrow another place later but cannot hold a new value.
  `x = a`, where `a` is a loop variable, another borrowing name or a parameter, borrows what `a` borrows, so
  `richest = a` inside a loop keeps the list borrowed until `richest`'s last use, as Rust's reborrow `&*a` does.

### Parameters

| annotation | the function gets | the caller |
|---|---|---|
| `x: T` | a read-only borrow (`int`, `float`, `bool` arrive as a local copy) | keeps the value |
| `x: inout[T]` | a mutable borrow; changes are seen by the caller | keeps the value |
| `x: own[T]` | the value itself | loses the value |

A value passed as `inout` cannot be passed again, or moved, in the same call. A list cannot be changed while a
`for` loop runs over it; the loop variable borrows each element. Changes through the loop variable, such as
`p.x += 1`, `row.append(0)` or passing it as `inout`, change the element in place, and the list cannot be read
inside that loop. Reassigning the loop variable is rejected. When a name is used only inside the loops that bind it, each
loop gets its own variable, as Rust's `for` binds a new one, so `for a in accounts` can read in one loop, change in
the next and loop over strings in a third. A name also used outside its loops keeps one variable and one type.

Functions return owned values only, so a borrow never outlives the call that made it. Structures that would hold
references, such as graphs, hold list indices instead.

### Types and syntax

- `int` (64-bit), `float`, `bool`, `str`, `list[T]`, `dict[K, V]` and `set[T]` whose keys and items are `int`, `str`,
  `bool` or tuples of them, such as `set[tuple[int, int]]`, `T | None`,
  `tuple[A, B, ...]`, and classes with fields and methods. A class needs `@dataclass`, because CPython builds
  `P(1, "a")` only through the constructor `@dataclass` writes.
- `Optional[T]` and `Union[T, None]` from `typing` mean `T | None`, and `NAME: Final = value` or
  `NAME: Final[T] = value` is a module constant. `typing.List`, `Dict`, `Set` and `Tuple` are rejected in favour of
  `list[...]` and the other builtins, as PEP 585 deprecates them. An import typethon does not provide, such as
  `import sys`, is rejected with the list of those it does.
- Parameters and return values need annotations; locals take the type of their first assignment. An empty `[]` or
  `{}` takes its item type from the first `xs.append(x)`, `d[k] = v` or assignment of a filled literal to the same
  name, as mypy's partial types do, and an empty `set()` takes it from the first `s.add(x)`; using the name before
  that, or never filling it, asks for an annotation like `xs: list[int] = []`.
- A parameter or a `@dataclass` field may have a default built from literals, operators, tuples, `None` and module
  constants, so evaluating it at each call gives what CPython's single evaluation gives. Calls to functions, methods
  and constructors take keyword arguments (`greet("ann", times=3)`, `Box(height=4, width=2)`); arguments run left to
  right as written, as in CPython, and are then passed in parameter order. Builtins take only the keywords listed
  here (`sep`, `end`, `reverse`, `start`, `maxsplit`, `strict=False`).
- `if`, `elif`, `else`, `while`, `for x in xs`, `for c in s`, `for k in d`, `for v in d.values()`, `for k, v in d.items()`,
  `for i, x in enumerate(xs, start)`, `for i, c in enumerate(s)`, `for a, b in zip(xs, ys)`, `for x in reversed(xs)`,
  `for i in reversed(range(n))`, `for a, b in pairs` over a list or set of tuples, `for i in range(a, b, step)`, `break`, `continue`, `return`,
  and an `else` block on `for` and `while` that runs when the loop ends without `break`. `zip` stops at the shortest
  list, as CPython does; `strict=True` is rejected.
- `assert c` and `assert c, message` panic with the message, or with the failed condition as Rust's `assert!` does.
- `raise E`, `raise E()` and `raise E(message)` raise the exception; uncaught, it panics with the message, or with
  the exception's name when there is none. `E` is `Exception`, `ArithmeticError` (`ZeroDivisionError`,
  `OverflowError`), `LookupError` (`IndexError`, `KeyError`), `ValueError`, `TypeError`, `AssertionError`,
  `RuntimeError` (`NotImplementedError`, `RecursionError`), `MemoryError`, or a class of the module such as
  `class ParseError(ValueError): pass`, which names one base exception defined above it and holds only `pass`. The
  message is a `str` the raise reads without taking it; a `KeyError`, or a class built on it, holds the missing
  key instead, an `int`, `str` or `bool`. A `raise` ends its path as `return` does, and `if x is None: raise ...`
  narrows `x` after it. `raise ... from` is rejected.
- `try` with `except E:`, `except (A, B):`, `except E as e:` and `else:` catches an exception by class through
  CPython's hierarchy, including the `IndexError`, `KeyError`, `ZeroDivisionError` and others that operations
  raise; the first handler that matches runs, and an exception no handler matches keeps unwinding. `e` holds the
  caught exception for `print(e)`, `str(e)`, `f"{e}"` and `raise e`, and exists only inside its handler, as CPython
  deletes the name when the handler ends: a variable `e` of the function is a different variable, which leaving the
  handler deletes, whether it ends, raises, breaks, continues or returns, so it can be assigned again after the handler
  but not read before that. A bare `raise` inside a handler re-raises the exception it handles. A
  variable assigned inside `try` may be unassigned in a handler, so reading it after the `try` needs an assignment on
  every path. `finally` is rejected, because every value is dropped on each way out of `try` already, as Rust's
  `Drop` replaces it; a bare `except:` is rejected as PEP 8 advises, in favour of `except Exception:`. A panic that
  ends the process, such as running out of stack in an executable, is not an exception and cannot be caught. An
  allocation the system refuses ends the process with `panic: out of memory`, as Rust's allocator aborts, while a
  repeat count or width too large to allocate, as in `[0] * 2**62`, raises `MemoryError` before allocating, as in
  CPython.
- A module-level `NAME = value` or `NAME: T = value` built from literals, operators, tuples and earlier constants is
  a constant; every use reads that value, as Rust's `const` does. A list or dict at module level is rejected, because
  CPython would share one mutable object between all calls.
- `+ - * / // % **` with Python's rounding for `//` and `%`, `<< >> & | ^ ~` on `int` (and `& | ^` on `bool`) with
  two's-complement results as in CPython, comparisons, `and`, `or`, `not`, `x if c else y`.
- `int ** int` is an `int`, as mypy types it for a non-negative literal exponent, and a negative exponent stops the
  program, because CPython's result would be a `float`; with a negative literal exponent, `n ** -1`, it is a
  `float`, as in CPython. A `float` on either side gives a `float` from C's `pow`.
- `x in c` and `x not in c` look up a dict key, a set item, a substring (`"ee" in name`), or an `int`, `str`, `bool`
  or tuple of them in a list or tuple (`op in ("+", "-")`, `(1, "a") in pairs`). An `int` among floats or a
  `float` among ints compares exactly, as `==` does: `1 in [1.0]`. A `float` among floats cannot be looked up,
  because CPython's `nan in [nan]` depends on object identity, which a value does not have.
- Comparisons chain as in CPython: `0 <= r < n` evaluates `r` once and stops at the first false test.
- Lists and tuples of `int`, `float`, `bool` and `str`, nested in any depth, compare with `==`, `!=`, `<`, `<=`, `>`
  and `>=` item by item, as CPython does: the first unequal pair decides, then the shorter one is smaller.
- `==` and `!=` compare any two values of one type field by field: objects as `@dataclass` writes `__eq__`, dicts
  by keys and values in any order, optionals by `None` or their value. `<` on objects is rejected, as `@dataclass`
  writes no order without `order=True`.
- A `nan` is unequal to every value wherever it sits: with `x` a `nan`, `[x] == [x]`, `(x, 1) < (x, 2)`, `p == p`
  for an object with a `nan` field and `d == d` for a dict with a `nan` value are false, as Rust's derived
  `PartialEq` for `Vec<f64>`, tuples and structs gives. CPython gives true when both sides hold the same `nan` object, because its containers
  skip identical items, and a value has no identity.
- An `int` and a `float` combine into a `float`, and compare exactly, as in CPython: `qty * price`, `n < 0.5`.
  A `bool` compares with an `int` or a `float` as `0` or `1`, as CPython's `bool` subclasses `int`: `flag < 2`.
  A `float` variable, field or parameter still needs a `float` value, because CPython would keep the `int` and print
  `1` where Typethon prints `1.0`.
- A condition is a `bool`, or a `str`, list, dict or set that is false when empty, as PEP 8 recommends for sequences:
  `if not xs:`, `while stack:`. An `int`, a `float` or a `T | None` must be compared, like `n != 0` or
  `x is not None`, as PEP 8 warns against `if x:` when `x is not None` is meant. Outside a condition, `and` and
  `or` take `bool` operands, because CPython gives back an operand: `name or "anon"` is a `str`.
- `a = b = 0` evaluates the value once and stores it into each target left to right, as CPython does, for values
  that never change; `a = b = []` is rejected, because CPython makes both names one list.
- `a, b = b, a` swaps two variables, fields, list elements or dict values in place, so owned values swap without a
  copy, when no index in the targets reads a swapped name. Any other tuple assignment builds the tuple and stores
  into each target left to right, as CPython does: `q, r = divide(a, b)`, `a, b = b, a + b`, `i, xs[i] = xs[i], i`.
- A tuple is a value like a class without names: `return lo, hi`, `t[0]` with an int literal, and printing as CPython
  does. A tuple cannot be changed in place. A tuple of `int`, `float` and `bool` is copied like an `int`.
  `a + b` joins two tuples and `len(t)` gives the item count; tuples holding lists, dicts or objects do not join,
  because CPython puts the same inner objects in both.
- `print` writes any value as CPython does, an object as its `@dataclass` repr: `Point(x=1, y=2.5)`, and takes
  `sep=` and `end=` strings.
- `len`, `print`, `str`, `repr`, `int`, `float`, `bool`, `abs`, `min`, `max` (of two numbers or two strings), `chr`, `ord`,
  `divmod`, `round` (half to even, and with digits), `hex`, `bin`, `oct`, `math.floor`, `math.ceil`, `math.sqrt`,
  `math.sin`, `math.cos`, `math.exp`, `math.log`, `sorted`, and `append`, `insert`, `pop`, `pop(i)`, `extend`, `clear`, `reverse`, `sort` and `copy` on lists, and `index`,
  `count` and `remove` for the item types `in` takes. `del xs[i]` removes an item. `sort`
  and `sorted` order `int`, `float`, `str` and `bool` items, and lists and tuples of them, and take a bool
  `reverse`; the sort is stable, as CPython's is, and a `nan` stops the program with `ValueError`, because
  CPython's order with `nan` depends on its merge steps. `sorted(d)` gives a dict's keys in order.
- `sort`, `sorted`, `min` and `max` take `key=`, a one-parameter lambda or a function name, as in
  `items.sort(key=lambda i: (-i.stock, i.name))`. The key runs once per item in order, as in CPython, and its
  values decide the order, so the items themselves can be objects. `min` and `max` with a key give the item
  itself: `max(items, key=lambda i: i.price).name` reads the item in the list, and `m = max(...)` borrows it,
  as CPython shares the object. A key that reads the list `sort` is reordering is rejected, because CPython
  empties the list while it sorts. A lambda anywhere else is rejected, because typethon has no function values.
- `[f(x) for x in xs if c]` with any number of `for` and `if` clauses builds a list; its variables exist only inside
  it, as in Python 3. A generator expression can be passed to `sum`, `min`, `max`, `any`, `all`, `sorted` and
  `join`; `any` and `all` stop at the first answer, and `join` reads each item and appends it to one growing
  string, so `", ".join(i.name for i in items)` copies no item. `sum` adds `int` or `float` items and needs a start for floats,
  `sum(xs, 0.0)`, because CPython returns the int `0` for no items; float sums follow the running CPython, which
  compensates rounding from 3.12. `min` and `max` of one list take `int`, `float` or `str` items, and `default=`, a
  value of the item type given back for no items, as `max(xs, default=0)`; with `key=` they take no default yet.
- `list(x)` is the list comprehension `[v for v in x]`, as CPython defines it, so it takes whatever a `for` loop
  takes: `list(range(n))`, `list(s)`, `list(d)`, `list(d.items())`, `list(enumerate(xs))`, a set or a generator
  expression. `sorted`, `set`, `sum`, `min`, `max`, `any` and `all` take `range`, `enumerate`, `zip`, `reversed`
  and the dict views the same way: `sorted(d.items(), key=lambda kv: kv[1])`. `list(xs)` of a list of lists, dicts
  or objects is rejected, because CPython puts the same inner objects in both lists.
- `{k: v for k in xs if c}` builds a dict with the clauses of a list comprehension, evaluating each key before its
  value, as CPython 3.8 does. `dict(x)` is `{k: v for k, v in x}`, so it takes pairs from `zip`, `enumerate`,
  `d.items()`, a list of tuples or a generator of pairs; it is rejected when the values are lists, dicts or objects,
  because CPython puts the same values in both dicts.
- `[0] * n` and `"-" * n` repeat as in CPython. Repeating a list of lists, dicts or objects is rejected, because
  CPython repeats the same inner object. `xs + ys` builds a new list and `xs += ys` appends to `xs` in place, as
  CPython's `list.__iadd__` does, for the same item types; lists of lists, dicts or objects are rejected, because
  CPython puts the same inner objects in both lists. When the right side reads the target, as in `xs += xs`,
  `grid[0] += grid[1]`, `xs.extend(xs)` or `s.update(s)`, it is copied before the change, as CPython's `list.extend`
  copies a list extended by itself and the case Rust serves with `Vec::extend_from_within`.
  `names.remove(names[0])` copies the item it looks for before the list changes, as Swift passes a value argument
  as a copy where the same array is `inout`.
  `for x in (a, b, c)` loops over a tuple of one type.
- `s += t` grows `s` in place, as CPython does when nothing else refers to `s`, so a loop of appends takes linear
  time; `s + t` builds a new string.
- `s[i]`, `s[a:b]`, `s[a:b:step]` and `for c in s` give new strings of whole characters, as CPython does, and
  `xs[a:b:step]` a new list; a string cannot be changed in place. `split` and `rsplit` with `sep` and `maxsplit`,
  positional or by keyword, `splitlines()` with CPython's line boundaries, `partition`, `rpartition`, `sep.join(parts)`, `upper` and `lower` with
  CPython's full Unicode case mapping, read from the running CPython (`"straße".upper()` is `"STRASSE"`, a final
  `Σ` lowers to `ς`), `ljust`, `rjust`, `center`, `zfill`, `index`, `strip`,
  `lstrip` and `rstrip`,
  with or without the characters to remove, follow CPython, Unicode whitespace included. `startswith`, `endswith`,
  `find`, `count` and `replace` follow CPython, with `find` counting characters. These, `index`, `split(sep)`,
  `partition` and `in` search with the two-way algorithm, as Rust's `str::find` does and CPython's `fastsearch.h`
  does for long substrings, so a search takes time linear in the lengths of both strings; `rsplit(sep)` and
  `rpartition` run the same search over byte-reversed copies, which UTF-8 allows because a valid needle matches only
  at character starts. `isalpha`, `isdigit`, `isdecimal`,
  `isalnum`, `isnumeric` and `isspace` use tables the compiler reads from the CPython that runs it, so they agree
  with that CPython's Unicode version. `int(s)` and `int(s, base)` accept what CPython's accept: surrounding
  whitespace, a sign, `_` between digits, decimal digits of any script and ASCII letters below the base, a `0x`,
  `0o` or `0b` prefix matching the base, and base `0`, which reads the base from the prefix and rejects leading zeros. `float(s)` accepts what CPython's
  `float(s)` accepts: the same whitespace, signs, underscores and digits, a fraction and an exponent, and `inf`,
  `infinity` and `nan` in any case; the digits are rewritten in ASCII and read by C's `strtod`, which rounds
  correctly as CPython's `dtoa.c` does. Hexadecimal and `nan(...)`, which `strtod` reads, are rejected as in CPython.
- f-strings format `int`, `float`, `bool` and `str` with CPython's format spec mini-language: fill, alignment,
  sign, `#`, `0`, width, `,` and `_` grouping, precision and the types `bcdoxX` and `eEfFgG%`. Output matches
  CPython's `format`, and a random test compares the two. A spec is a literal, `!s` and `!r` are the conversions,
  and the `z` option, the `n` type, and zero padding together with grouping are rejected. A list, dict, set, tuple,
  optional or object field shows what `print` shows, and takes a spec only after `!s`, as CPython's `object.__format__`
  rejects one.
- `str(x)` and `repr(x)` take any value `print` takes and give the text `print` writes for it, `repr` quoting a
  string as CPython does; the text is written into a buffer by the same code as `print`, as CPython's `repr` of a
  list calls each item's `repr`.
- A dict keeps insertion order, as CPython does. `d[k]` is a place like a list element: `d[k] += 1` and
  `d[k].append(x)` change it in place, and naming it borrows it. `d[k] = v` adds or replaces, `k in d`, `del d[k]`,
  `d.pop(k)`, `len(d)` and `d.copy()` work as in CPython. `d.get(k)` gives `V | None` and `d.get(k, default)` gives
  `V`, for values that never change (`int`, `float`, `bool`, `str` and tuples or optionals of them); the value found
  is copied, as a `str` is copied where a move would be rejected. A list, dict or object value is read with `k in d`
  and `d[k]`, because CPython's `get` returns the stored object itself and a copy would hide the difference.
  `keys()` and `values()` can only be looped over. Removing a key takes constant time and keeps the order of the
  rest, as in CPython.
- Inside `for k in d`, `d[k]` can change, but adding or removing keys is rejected; CPython raises `RuntimeError` when
  a loop adds a key.
- A set of `int`, `bool` or tuples of them iterates and prints in CPython's order, because `sets.py` builds the same
  table as CPython's `setobject.c`: the same hash (a tuple's is CPython's `tuplehash`), ten linear probes before a perturbed jump, deleted slots reused, growth at
  three fifths full, `pop` from the same search finger, and `copy`, `|`, `&`, `-` and `^` walking the tables in the
  same order. A display of three or more constants is built as the frozenset constant CPython's compiler makes, so
  `{1, 2, 3}` and `{1, 2, n}` can order differently, as they do in CPython; CPython 3.11 to 3.13 rebuild that
  constant once more, and the generated code follows the CPython that runs typethon. A set of `str` prints in a
  fixed order of its own, because CPython seeds `str` hashes randomly in each process. A float, or a tuple holding
  one, is no key, because `nan` is not equal to itself, as Rust's `f64` is not `Hash`.
- Sets take `add`, `discard`, `remove` (`KeyError` when missing), `pop`, `clear`, `copy`, `len`, `|`, `&`, `-`, `^`
  and their in-place forms, `<`, `<=`, `>`, `>=` as subset tests, `==`, set comprehensions and `set(x)` of a list,
  set, `str` or generator expression. `union`, `intersection`, `difference`, `update`, `intersection_update` and
  `difference_update` take one or more sets or lists, applied left to right as CPython applies them;
  `symmetric_difference`, its `_update` form, `issubset`, `issuperset` and `isdisjoint` take one. `sorted`, `min`,
  `max`, `sum`, `any` and `all` take a set, and `sorted`, `min` and `max` take a key. A loop over a set cannot add or
  remove items, as CPython raises `RuntimeError` when the size changes; `frozenset` is not a type yet.
- A `T | None` value is used as `T` after `if x is not None:`, in the `else` of `if x is None:`, and after
  `if x is None: return` (or `break`, `continue`, `raise`) or `assert x is not None`, as mypy narrows it.
  The tests combine with `and`, `or` and `not` the way mypy combines them: after `if a is None or b is None: return`, both are `T`, and
  `a is not None and a > 0` checks `a > 0` only when `a` holds a value. `y if x is not None else z` narrows `x`
  in `y`. Narrowing applies to plain variables and ends
  when the variable is assigned; a loop that assigns it is not narrowed. `x if c else None` has type `T | None`.
  Moving a narrowed variable moves the whole variable. Rust's `Option<T>` and Swift's optionals have the same
  layout: a flag and the value, with no heap allocation.
- A method takes `self` as a read borrow; `self: inout[Self]` changes the object and `self: own[Self]` consumes it,
  with `Self` from `typing` (PEP 673). The mode is written in the signature, as Rust writes `&mut self` and Swift
  writes `mutating`, so changing a method body never changes what its callers may do. `obj.m(obj.n)` works for an
  `inout` receiver, as Rust's two-phase borrows allow `v.push(v.len())`. An augmented assignment to a list item or dict
  value holds that place until its value is computed, so `d[k] += f(d)` is rejected when `f` changes `d`: CPython
  binds the target before the value runs, and holding it is how that binding stays valid without a reference count.
  Special methods such as `__eq__` are rejected.
- A method may take one decorator. `@staticmethod` has no `self` and is called as `Cls.m()` or `obj.m()`.
  `@classmethod` takes `cls`, which is always the class itself because classes cannot inherit, so `cls(...)` builds
  one. `@property` takes only `self` and is read as `obj.name`; it has no setter, and a property cannot share its
  name with a field of any class, because a read is found by name before types are known. An extension module
  gives Python callers a static method and a read-only attribute for each.
- `len(s)` counts characters. Strings are UTF-8, as Rust's `String` is, and carry their character count beside the
  byte count, as PyPy's UTF-8 strings do, so `len(s)` takes constant time, and so do `s[i]` and `s[a:b]` on a string
  of ASCII characters alone, whose character count equals its byte count. On a string with any other character they
  walk from the nearest of its start, its end and the last position indexed, as Emacs's `buf_charpos_to_bytepos`
  walks from its cached position, so reading a string in order, or near the last index, takes constant time per
  character and a jump far from all three takes time in proportion to the distance; freeing or growing a string
  forgets its position. `for c in s` and `enumerate(s)` read each character once. A string cannot hold a lone surrogate: a literal with one is rejected, and
  `chr` or a `:c` format of one stops the program, where CPython would build a string UTF-8 cannot encode.
- Out-of-range indexes, integer division by zero, a negative shift count, an `int` result that does not fit in 64
  bits (`+`, `-`, `*`, `//`, unary `-`, `abs`, `<<`, `sum`, or `int(x)` of a string or float), `min` or `max` of
  nothing without a default, `pop` on an empty list, an out-of-range `pop(i)`, a missing dict key, a repetition too long to allocate
  and `split("")` stop the program with `panic at line N` and exit code 101, with the message the CPython that runs
  typethon gives: `1 // 0` says `integer division or modulo by zero` under 3.11 to 3.13 and `division by zero` under
  3.14, and `chr(2**40)` raises `OverflowError` under 3.11 and 3.12. CPython would give a larger integer
  where this language stops; it never gives a wrapped one, as Swift traps on overflow. A panic unwinds as a Rust
  panic does: each function on the way out drops what it owns, so the program leaves no allocation behind before it
  prints the message. A size too large to compute, as in `[0] * 2**62`, is a panic, as Rust's capacity overflow is;
  an allocation the system refuses and running out of stack stop at once, as Rust aborts on both.
- Recursion stops only when the stack runs out, with `panic: stack overflow, the recursion is too deep` and exit
  code 101. CPython raises `RecursionError` at 1000 frames, so a program that recurses deeper than that runs here and
  fails under CPython.
- Output is buffered and written when the buffer fills and at exit. A write that fails stops the program with
  `panic: failed writing to stdout: Broken pipe` (or the system's reason) and exit code 101, as Rust's `print!`
  panics; CPython raises `BrokenPipeError`. A write interrupted by a signal is retried and a full non-blocking pipe
  is waited on, so the output is never cut short.
- `float` arithmetic and `math` functions follow IEEE 754 and never stop the program: `1.0 / 0.0` is `inf`,
  `0.0 / 0.0` and `math.sqrt(-1.0)` are `nan`. CPython raises an exception in these cases. `1e300 ** 2` is `inf`
  where CPython raises `OverflowError`, and `(-8.0) ** 0.5` is `nan` where CPython gives a complex number.
- `print` and `str` of a `float` give CPython's `repr`, the shortest digits that read back as the same float and,
  among those, the closest. A normal float takes its digits from Raffaello Giulietti's Schubfach algorithm, which
  JDK 19's `Double.toString` uses, with its 617 powers of ten computed by the compiler from Python's exact integers;
  a subnormal float tries each length from one digit up with `snprintf` and `strtod`, because JDK states Schubfach
  with at least two digits, and CPython prints the smallest subnormal as `5e-324`.

## How it is built

1. `ast.parse` reads the file; `inout[T]` and `own[T]` are ordinary annotations. `driver.py` runs the stages below
   and calls the C compiler; `cli.py` is the command line.
2. `driver.py` runs the front end in turn, each stage taking the output of the one before. `syntax.py` rejects
   top-level statements, classes and signatures outside the subset. `lower.py` rewrites each
   `key=` of `sorted`, `min`, `max` and `list.sort` into a list comprehension of keys, as rustc_ast_lowering desugars
   `for` before type checking; functions are not values, so the rewrite needs no types. `resolve.py` then walks each
   function once with a stack of scopes, as rustc_resolve keeps a stack of ribs: each generator of a comprehension,
   each handler's `as` name and each loop whose variable is used only inside it binds its own variable, and it
   replaces each module constant with its value. `consteval.py`
   evaluates module constants and default values once, at compile time, as CPython does when it loads the module
   or runs the `def`: a division by zero, a result outside 64 bits or a text or tuple of more than 2**20 items is
   a compile error.
3. `check.py` types every expression and records how each one is used: read, inout or owned. `collect.py` reads
   class fields and signatures before any body, `narrow.py` narrows an optional after an `is None` test, `loops.py`
   types `for` loops, `operators.py` and `callee.py` type operators and calls, `statements.py` types statements, `displays.py` types list, set, dict
   and tuple displays and comprehensions, `conversions.py` lists each builtin
   conversion with its types and its C, `format_spec.py` parses f-string format specs, and `context.py` declares the
   checker state those mixins read. The result is the typed program in `program.py`, over the type model and
   exception hierarchy in `types.py`; `astutil.py` holds the AST shape helpers every stage reads. Rejections are
   `CompileError`s from `errors.py`, each diagnostic named by a code from `codes.py`.
4. `build.py` lowers each function to MIR (`mir.py`): basic blocks of places, operands, explicit borrows and drops,
   in the shape of Rust's MIR. `build_loops.py` holds the blocks, locals and temporaries and lowers loops. An `int`
   operation that can fail is preceded by an `assert` that its divisor is not zero, its shift count is not negative
   and its result fits in 64 bits, as rustc's MIR asserts before an overflowing operation, so the operation itself
   is plain C arithmetic. A subscript turns a negative index into a position once, and after lowering a pass puts an
   `assert` that the position is below the list's length right before every statement that reaches into a list, as
   rustc's MIR checks bounds next to the access; nothing runs between the check and the access, so a list that
   changed length in between cannot be read out of bounds. A loop's own element access and a dict lookup's slot are
   in range by construction and carry no check, as Rust's slice iterators carry none.
   `copies.py` turns a move of a `str`, or of a tuple or optional of scalars and strings, into a copy where the
   moved place is borrowed, a field or an element, or is used again later by a liveness analysis; a move the borrow
   checker accepts stays a move, so no program that compiled before gains a copy.
   `borrowck.py` runs dataflow analyses over it (`dataflow.py`) and rejects use after a move, changes through a
   read-only borrow, aliasing inout arguments and changes to a list during a loop over it. `drops.py` then keeps,
   removes or opens each drop by what is initialized there, and guards a drop with a flag where a value is moved on
   one path only, as rustc's drop elaboration does. Every call and `assert` has an unwind edge to a cleanup block
   that drops every owned local and ends in `resume`, as rustc's MIR does; dataflow treats a call's result as
   assigned only on its return edge, and the emitted C checks a raised flag after each call. `drops.py` points each
   unwind edge into a drop tree instead: a chain of one drop per local initialized at that edge, ordered by when each
   local first holds a value, so edges that leave the same locals initialized share their chain, as rustc's
   `DropTree` shares unwind paths and no drop on an unwind path needs a flag that only joining paths would add.
   Inside `try`, the unwind edges land in that `try`'s own block instead, which drops the temporaries made inside
   it and runs one catch per handler: a catch tests the raised class against every class the handler covers,
   takes the exception into the handler's local and clears the raised flag, or keeps unwinding to the next handler
   and then outward, as CPython's handler tests `CHECK_EXC_MATCH` and ends in `RERAISE`.
5. `emit_c.py` writes C from MIR: a label per basic block, by-pointer borrows, and a drop at each point where an
   owner lets go. `c_types.py` writes a struct and helper functions per class, list, tuple and optional type,
   `dicts.py` writes each dict type's entries in insertion order with an open-addressing index over them; a
   deleted key leaves a marked hole in the entries and a deleted slot in the index, and the entries are compacted
   when holes outnumber keys or the index grows, as CPython's `dictobject.c` leaves `DKIX_DUMMY`, so `pop` takes
   constant time,
   `sets.py` writes each set type's table as CPython's `setobject.c` lays it out: the same int hash, linear probes
   of ten slots, perturbed jumps, deleted slots reused, and growth at three fifths full, so a set of ints prints in
   CPython's order, and `unicode.py` writes the Unicode tables read from the running CPython. `headers.py` lists
   the hand-written C of the `runtime/` folder in the order it is emitted, one header per concern as CPython
   keeps one file per object type: output and panics, exceptions, memory, `str`, hashing, indexing, `str`
   methods, arithmetic, builtins, substring search and float formatting, then `extension.h` for extension modules
   and `unicode.h` for the Unicode tables. `list.h` and `set.h` hold the per-type list and set functions as C
   templates, as Cython keeps its utility code in `Cython/Utility/`: each `//// name` section is filled in for one
   element type, so the C reads as C and only the parts that differ by type stay in Python.
6. `extension.py` turns the same C into an extension module for `build --module`, as mypyc and PyO3 do: one
   wrapper per top-level function and method binds positional and keyword arguments with CPython's messages, copies
   or lends each argument into a typethon value and the result back into a Python object, each class becomes a type
   whose objects hold its value, and `extension.h` holds those conversions. `print` inside the module calls
   `sys.stdout.write` for each argument, separator and end as CPython's `print` does, at the `print`, so its output
   keeps its order with the caller's. A write that raises stops the call there with that exception; `except` inside
   the module does not catch it, as the module knows only the exceptions it names. The module holds the GIL, as it
   does not declare free-threading support, and a panic is taken out of the runtime before any Python code runs, so
   a call made from `sys.stdout.write` or from another thread never sees another call's panic.
7. `stub.py` writes `NAME.pyi` next to the module, as mypy's `stubgen` does: each public function and class with
   the types Python passes, without `inout` and `own`, so a type checker such as mypy, pyright or ty checks the caller.
8. `backend.py` is a PEP 517 build backend, as maturin is for PyO3: it compiles the files `[tool.typethon] modules`
   lists and packs them with the rest of their package into a wheel, or the sources into an sdist.

## Python modules

`typethon build --module NAME.py` writes `NAME` plus the running interpreter's extension suffix, such as
`NAME.cpython-311-darwin.so`, which that interpreter imports as `import NAME`. `NAME` is an ASCII identifier and not a
keyword, as Cargo limits a crate name to ASCII; `my-mod.py` is refused with `my_mod` suggested, because a non-ASCII
name needs the multi-phase initialization of PEP 489 and other names cannot be imported. Every top-level function and class whose
name does not start with `_` is visible from Python, unless the module sets `__all__`, as PEP 8 declares a public API;
then exactly the functions and classes it lists are visible, so helpers taking types Python cannot pass yet stay inside. The
file needs no `main` or guard; a guard that is there does not run on import, as in CPython. Every program in
`tests/run`, `examples` and `bench` builds as a module with `__all__ = ["main"]`, and its `main()` prints there what it
prints as a program. A module function takes and returns `int`, `float`, `bool`, `str`, classes, and lists, dicts,
sets, tuples and optionals of them, and may return `None`; an `inout` parameter of another type than a class is a compile error for
now. A list, dict, tuple or optional argument is copied into a typethon value, as PyO3 extracts a `Vec` or a
`HashMap`, so the function never shares a Python object; a result is a new `list`, `dict` in insertion order,
`tuple`, or `None` for an empty optional. A `set` of `int`, `bool` or tuples of them crosses slot for slot in both directions,
reading and writing CPython's `PySetObject` table with its deleted slots and `pop` finger, so the set iterates in
the same order on both sides; a `set` holding `str` is rebuilt item by item. A `list` parameter takes a `list`, a `tuple`
parameter a `tuple` of its length, a `dict` parameter a `dict` and a `set` parameter a `set`, as mypyc checks them. An argument
of another type raises `TypeError` naming where the wrong value is, as typeguard does, as in
`shout() argument 's' must be str, not int` or `total() argument 'xs' item 1 must be int, not str`; an `int` passed
for a `float` becomes a `float` by its value, without calling a subclass's `__float__`, so no Python code runs while an argument is read, and an `int` outside 64 bits raises `OverflowError`. A key or item that a subclass makes hash or compare unlike its type raises `TypeError` instead of losing an entry, as in `width() argument 'd' key 3 must be int, not int equal to another key` or `size() argument 's' item 1 must be int, not Odd with its own __hash__`. A panic unwinds to the module function Python called and raises the
exception CPython raises there, such as `ValueError` for `int("abc")`, `ZeroDivisionError` for `1 // 0`,
`IndexError` for `xs[5]` or `KeyError` for a missing key, as code compiled by mypyc raises what the interpreted code
raises; the module keeps working after it. Recursion that would run past the last quarter of the thread's stack, or
its last 256 KiB, raises `RecursionError` before the frame starts, as CPython compares the stack address with a
soft limit (`c_stack_soft_limit`), so the interpreter keeps the stack it needs to handle the exception. An `int` result outside 64 bits raises
`OverflowError` where CPython would give a larger integer. A `KeyError` carries the missing key itself, as CPython's
`dict` does, so `e.args[0]` is the key, a tuple key included, and a program's panic message is its `repr`. A `raise` reaches Python as the
exception it names, with the message as its only argument or with none, and each exception class of the module is a
Python exception type of that module built on its base, as PyO3's `create_exception!` makes one, so
`except ValueError` catches a `ParseError` and `mod.ParseError` names it.

A project ships its typethon modules through `typethon.backend`, a PEP 517 build backend, as a PyO3 project ships
through maturin:

```toml
[build-system]
requires = ["typethon"]
build-backend = "typethon.backend"

[tool.typethon]
modules = ["src/myproj/fast.py"]
```

`uv build` writes an sdist of the sources and a wheel tagged for the running interpreter, such as
`myproj-0.1.0-cp311-cp311-macosx_11_0_arm64.whl`, which holds each listed module compiled with its `.pyi`, a
`py.typed`, and the rest of its package as it is; the listed `.py` stays out, as the compiled module replaces it. A
module's name is its path from the first folder without an `__init__.py`, as mypy finds a module's name, so
`src/myproj/fast.py` is `myproj.fast`. On macOS the module is compiled for the oldest macOS the interpreter runs on,
as setuptools does, raised to 11.0 on Apple silicon, where macOS starts, as maturin does, and rounded to `11.0`,
`12.0` and so on from macOS 11, the only versions pip's tags name. The wheel is tagged with that version and the
architecture the module is built for, as `wheel` tags a wheel by its binaries, so a `macosx-10.9-universal2`
interpreter on Apple silicon makes a `macosx_11_0_arm64` wheel that an Intel Mac does not install. `uv sync` or `pip install -e .` compiles each module beside its source
and installs a `.pth` naming the source folder, as PEP 660 and `maturin develop` do; build again after changing a
module, and leave the `.so` and `.pyi` it writes out of version control. The backend reads `name`, `version`,
`description`, `readme`, `requires-python`, `dependencies` and `scripts` from `[project]` and rejects any other key,
`dynamic` included, so a wheel never leaves out metadata the project declares.

Each class is a Python type whose objects hold the typethon value itself, as PyO3 makes a `#[pyclass]`. It is built
with the dataclass's `__init__` signature, shows as the dataclass's `repr`, compares with `==` field by field and is
unhashable, as `@dataclass` with `eq=True` makes it; it takes no other attributes and no subclasses, as a PyO3 class
does by default. Its public methods are Python methods, as `#[pymethods]` are. A field reads as a copy, as
`#[pyo3(get)]` clones it, so `shelf.items.append(item)` changes a new list and not the shelf, and a field set to a
value of the wrong type raises `TypeError`, as in `Item.count must be int, not str`. A read parameter or `self`
borrows the object's value for the call and an `inout` one changes it in place, so Python sees the change, as PyO3
lends `PyRef` and `PyRefMut`; an `own` parameter or `self` takes a copy, and a class inside a list, dict, tuple or
optional argument is copied. Each object counts its borrows, so passing one object as `inout` and again in the same
call, or setting its field from `sys.stdout.write` while a call holds it, raises `RuntimeError`, as PyO3's borrow
flag does.

A class is also a dataclass to Python: when the module is imported, `@dataclass` runs on a Python class with the
same fields and defaults, and the type takes its `__dataclass_fields__`, `__dataclass_params__`, `__match_args__`,
`__annotations__`, `__doc__` and `__replace__`, as mypyc's `CPyDataclass_SleightOfHand` does for a native class. So
`dataclasses.replace`, `fields`, `asdict` and `astuple` and a `case Item(name, count)` pattern work as on the
dataclass, and each annotation is the type CPython gives it, a string under `from __future__ import annotations`.
`inspect.signature` reads each function, method and class constructor from a text signature in the Argument Clinic form
CPython's own C functions carry, such as `total($module, /, items, label='a')`: the parameter names and defaults
without annotations, which a text signature cannot hold; the `.pyi` stub has the types.
`__reduce__` returns the type and the fields, as the `pickle` documentation asks of an extension type, so
`copy.copy`, `copy.deepcopy` and `pickle` build a new object through the constructor; a copy shares no list with
the original, because the fields it reads are copies. Pickle finds a class by its module and name, so an object of a
class left out of the module, by a leading `_` or `__all__`, does not pickle.

## Benchmarks

`uv run python bench/run.py` on an Apple M3 Pro with Apple clang 21.0.0, rustc 1.97.1 and CPython 3.11.17:

| program | Typethon | Rust | CPython (estimated) | Typethon / Rust |
|---|---|---|---|---|
| nbody (steps=5,000,000) | 0.116s | 0.119s | 15.9s | 0.97x |
| sort (rounds=50) | 0.596s | 0.502s | 8.2s | 1.19x |
| words (n_words=2,000,000) | 0.204s | 0.183s | 0.5s | 1.11x |
| scan (n_lines=2,000,000) | 0.672s | 0.462s | 4.0s | 1.45x |

Each program's size is a literal in its source, and `bench/run.py` rewrites that literal in the typethon and the Rust
source alike, so both compilers see the same constant. CPython runs the program at a smaller size; the estimate
subtracts the interpreter's start-up time, measured with `python -c pass`, scales the rest by the size ratio and
adds the start-up back. In `words`, typethon hashes strings with FNV-1a and a 64-bit finalizer, which an attacker
who picks the keys can make collide; Rust's `HashMap` uses SipHash-1-3, which resists that and costs more per key.
In `scan`, `src[i]` gives a one-character string, a static one for an ASCII character, that `c.isalpha()` tests
against a 128-bit ASCII table and that is then dropped, where Rust indexes a `Vec<char>`; an f-string is built with
one allocation, as Rust's `format!` writes into one `String`.

## Checks

```bash
scripts/check
scripts/check-linux
uv run python bench/run.py
uv run python tests/fuzz.py --count 1000
uv run python tests/fuzz.py --wild --count 1000
```

The program tests build with AddressSanitizer, UBSan and an allocation counter that fails the run if any block is
still allocated at exit. `tests/fuzz.py` generates random programs: by default they follow the ownership rules
and must compile, stay memory clean and print what CPython prints; with `--wild` they break the rules at random, and
every one the compiler accepts must stay memory clean. `bench/run.py` times the same programs in typethon, Rust and
CPython and fails if their outputs differ; the test suite also runs each benchmark at a small size against CPython,
and the Rust version too when `rustc` is installed.
`scripts/check` runs the tests in parallel with pytest-xdist and fails if `uv.lock` is out of date. `scripts/check-linux`
runs it on the working tree inside an Ubuntu 26.04 container with CPython 3.14, where macOS runs 3.11; `scripts/check-linux.Dockerfile` keeps gcc, clang, uv and the locked dependencies in
cached image layers, so only a change to `uv.lock` reinstalls them. The suite builds with clang there as on macOS, and
also builds each program and module with gcc without a warning and checks its output; sanitized builds stay on clang,
because gcc takes over five minutes to instrument the largest generated function, where clang takes seconds.
