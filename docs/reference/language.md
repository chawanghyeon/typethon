# The language

A typethon file is a valid Python file. Programs that do not rely on the rules below print the same output under
CPython, and the test suite checks that for every program in `tests/run/` that has no `.out` file. The compiled
program runs `main()`; CPython runs it from the `if __name__ == "__main__":` guard, so a program that has a `main()`
ends with exactly one guard that holds only `main()`, and nothing else runs in one and not the other. A program
without `main()` has no guard: what stands at the top level runs when the module loads, in CPython and compiled. A name CPython would look up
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

## Values and ownership

- One variable owns each value. `b = a` moves the value when `a` is not used again, and otherwise makes `b` borrow it, so
  both names show one object, as in CPython. A value put into a list, a dict, an object or an `own` parameter moves, so
  `rows = [a]` followed by a use of `a` is rejected. After `d[k] = a`, `self.last = a` or `rows.append(a)` as a statement,
  later uses of `a` in that block borrow the value from where it was stored, so `db[item.id] = item` followed by
  `return item` works as in CPython, until the container changes. Copies are spelled as in CPython and are always
  independent: `str(s)` for a string, `xs.copy()` for a
  list or dict whose elements are `int`, `float`, `bool`, `str` or tuples of them, and `copy.deepcopy(x)` after
  `import copy` for everything else. The compiler rejects `.copy()` where CPython would share inner objects, and
  every move error names the copy that fits the type.
- `int`, `float` and `bool` are copied on every use.
- A `str` or `bytes`, and a tuple or optional made only of `int`, `float`, `bool`, `str` and `bytes`, never changes, so sharing it and
  copying it look the same, as CPython shares strings. Such a value moves on its last use and is copied where a
  move would be rejected: `[i.name for i in items]`, `out.append(w)` in a loop over `words`, `t = s` followed by
  a use of `s`, `seen.append(s)` for a read parameter `s`, or `print(s, {s: 1})`, where another argument still
  reads `s`. Mojo copies its implicitly copyable values the same
  way and moves them on their last use.
- A value is freed when its owner is reassigned or the function returns.
- A field of an object a variable owns can be moved out, as `Report(order.name, order.tags)` takes `order.tags`; then that
  field, and `order` as a whole, cannot be used until the field is assigned again, as with Rust's partial moves. List and
  dict elements, and the fields of a borrowed object, cannot be moved out; copy them.
- `x = xs[i]` or `x = obj.field` borrows the element or field until `x`'s last use, and `xs` or `obj` cannot change
  until then. Changes through `x`, such as `x.balance += 1`, `x.append(0)` or passing `x` as `inout`, change the
  element in place, and then `xs` or `obj` cannot be read either until `x`'s last use, as with Rust's
  `let x = &mut xs[i]`. A name that borrows can borrow another place later, or hold `None`:
  `best: Item | None = None` followed by `best = row` in a loop, and `x = xs[0] if xs else None`, borrow.
  A conditional that gives a place on one path and a new value on the other, such as
  `found = names[key] if key in names else []`, `row = cache.get(k) or load(k)`,
  `config = given if given is not None else Config()` or `best = items[0] if items else Item("none", 0)`, keeps the
  new value in a hidden variable of the function, which lives as long as the function or until the same line makes
  another one, and the name borrows either place, as Rust borrows a `Cow` or a `let` temporary that outlives its
  use. The new value is made only when its path runs, so `load(k)` is not called when the cache has `k`. A change
  through the name, `found.append(1)`, reaches the stored list when the key exists and the new list otherwise, as in
  CPython, and `names` cannot change while `found` is used. A name whose conditional also gives a `str`, a tuple or
  another value that never changes holds a copy instead, as before. Such a name cannot be moved, stored or returned,
  because the hidden value dies with the function; a function that returns either a stored value or a new one
  returns owned values only, so copy the stored one.
  `x = a`, where `a` is a loop variable, another borrowing name or a parameter, borrows what `a` borrows, so
  `richest = a` inside a loop keeps the list borrowed until `richest`'s last use, as Rust's reborrow `&*a` does.
- `matching = [u for u in users if u.active]` and `values = list(d.values())`, when the new list is assigned to a name
  and its items are borrowed loop variables, make a list of borrows, as Rust's `Vec<&T>` is. The list holds a loan on
  each item and on the source, so `users` cannot change until `matching`'s last use, and `matching` cannot change
  either: no `append`, `insert`, `extend`, `pop`, `remove`, `clear`, `del xs[i]`, assignment to an item or field, and it
  cannot be moved, stored in a field, passed as `own`, or held across an `await` or a `yield`. Freeing it frees only its buffer, not the items. A name
  holds either an owned list or a list of borrows, never both. The same holds for items that are a field, a list or
  dict lookup or the result of a call that lends, such as `[u.address for u in users]` and
  `[db[k] for k in keys if k in db]`, for a conditional item, for a display of such items, `[a, b]` of two loop
  variables, for `users[:10]` and `list(d.values())[skip : skip + limit]`, which copy only the list's buffer and keep
  the loans on its items, for `sorted(users, key=...)` of a list of objects, which sorts a copy of the buffer and
  leaves the items where they are, and for the dict `{u.name: u for u in users}`, whose values are borrowed and
  which a later key replaces without freeing the item. Each holds the loans of the places its items come from, so the
  source cannot change until the last use of the name. An item that is an owned local or a field of one still moves
  into the list. `sort`, `sort(key=...)` and `reverse` of a list of borrows reorder only its buffer, so they are
  allowed. A
  list of borrows is returned only by a function whose result type is that list, as the next paragraph describes.
- `best = None` with no annotation, given a value later in the function, is an optional of that value's type, so
  `best = None` followed by `if best is None or u.age > best.age: best = u` in a loop reads as `best: User | None`.
  A value that holds a borrow keeps the rule of the previous item, and a second type is a type mismatch.
- `user, count = found, 1`, where a part is a borrowed loop variable or place and no target is read on the right,
  assigns each name in turn, so `user` borrows what `found` borrows instead of moving it into a tuple.
- A `for` loop over a list display or a call that gives a fresh list, such as `{i.name: i for i in [Item("a")]}`
  or `[i for i in make()]`, moves each item out of the list, so the loop variable owns it and can be stored.

## Parameters

| annotation | the function gets | the caller |
|---|---|---|
| `x: T` | a borrow, read-only unless the body changes or keeps `x` (`int`, `float`, `bool` arrive as a local copy) | keeps the value, unless the body keeps it |
| `x: inout[T]` | a mutable borrow; changes are seen by the caller | keeps the value |
| `x: own[T]` | the value itself | loses the value |

Plain `x: T` is enough: the compiler reads the mode from the body. A body that changes `x`, as `x.append(1)`,
`x.n += 1` or a call that changes it does, takes it as `inout`, so the caller sees the change as in CPython. A body that
keeps `x`, by storing it in a field, a list or a module value or by returning it, takes it as `own`, so a caller that
uses its value afterwards gets an error that says to copy it. A body that gives a text or a tuple parameter a new value,
as `name = name.strip()`, works on its own copy. The mode is worked out for every function together and is the same for a
method and the methods that override it. Writing `inout[T]` or `own[T]` states the mode in the signature, and the body is
then checked against it; an argument of a written `inout[T]` must be a variable, while a call may pass `[1, 2]` where the
mode was worked out. A parameter of a type that can change cannot be assigned a new value whole, because CPython would
leave the caller's value alone; use another name.

A value passed as `inout` cannot be passed again, or moved, in the same call, but a `str` or another value that cannot
change is copied out of it, so `self.add(self.tokens[0])` works. A later argument may change it, as in
`stack.append(stack.pop() - 1)` and `self.add([left, self.negation()])`, when it is a variable or a field and no argument
gives that variable or field another value. A list cannot be changed while a
`for` loop runs over it; the loop variable borrows each element. Changes through the loop variable, such as
`p.x += 1`, `row.append(0)` or passing it as `inout`, change the element in place, and the list cannot be read
inside that loop. Reassigning the loop variable is rejected. When nothing after a loop reads the item it ended on, the
loop gets its own variable, as Rust's `for` binds a new one, so `for a in accounts` can read in one loop, change in
the next and loop over strings in a third, and a name assigned elsewhere can be a loop variable too. A name read after
its loop keeps one variable and one type, and the loop copies each number or string into it.

A function that returns a stored value, as `def find(key: str) -> Item: return items[key]` or a loop's `return user` does,
lends it: the caller gets a borrow of what the function read, as `fn find(&self) -> &Item` gives in Rust, and CPython
returns the stored object itself. `x = find(k)` borrows until `x`'s last use, `find(k).price = 3.0` changes the stored
object, and `T | None` is a pointer that is null for `None`. While the result is in use, neither the arguments it was
read from nor the module values the function reads can change, and it cannot be moved into another object, a list or an
annotated name: copy it with `copy.deepcopy(...)`. A caller that changes the result borrows mutably, as with a `get_mut`
beside `get`, so two such results do not live at once. Every `return` of the function must give a stored value or
`None`; one that also returns a new object returns owned values only. A property and `__getitem__` lend in the same way. An `async def` lends too: `item = await repo.get(item_id)` borrows
what the coroutine read, as the sync call does, and `await repo.add(data)` of a coroutine that stores `item` and returns
it gives the stored object. Another `await` ends what the result points into, because other tasks may change the module
values while it waits, so the result is read before the next `await` or copied with `copy.deepcopy(...)`; a use after it
is a `borrow-conflict`. Such a coroutine is awaited directly: `create_task`, `gather` and `wait_for` of it make it return
owned values. Generators, methods a subclass
overrides, special methods and the functions of an extension module return owned values only.

A function can also return a list or a dict of borrows, as `fn list(&self) -> Vec<&Item>` does in Rust:
`def list(self, q: str | None, limit: int, offset: int) -> tuple[list[Item], int]` that ends with
`return found[offset : offset + limit], len(found)`, where `found` is a list of borrows, and
`def adults(users: list[User]) -> list[User]: return [u for u in users if u.age >= 18]`. The compiler learns this from the
`return`, as it learns that a function lends, when the result type is `list[T]` or `dict[K, T]` of objects, alone or
inside a tuple that also holds owned or copied parts such as `int`, and the returned list is a slice, a `sorted`, a
comprehension of borrowed items, a list of borrows or the result of another such call. Every `return` of the function
then gives a list of borrows or `[]`; a list that owns its items in another branch is a `shared-reference` error. The
caller owns the list's buffer and frees only that, so `items, total = await repo.list(q, limit, offset)` binds `items` as
a list of borrows that holds a loan on `repo` (and on the other arguments the function read, and on the module values it
reads) until its last use, and the same rules as for a list of borrows apply: it cannot be moved, returned by a function
that does not itself return borrows, stored in a field, passed as `own`, or held across an `await`. A tuple result is
unpacked into names at once, or read as an argument or loop source; `pair = repo.list(...)` of such a tuple is rejected.
The function cannot return a view of a local list or of an owned parameter, which is dropped while the view lives (a
`borrow-conflict`), cannot be passed as a function value, and cannot be given to `create_task`, `gather` or `wait_for`.
A new object that is only read where it is made, as in `print(Page(items=items, total=total))` or a route's
`return Page(items=items, total=total)`, takes a copy of a borrowed list or object, because nothing can tell the copy from
the shared object CPython stores: the object is gone after the statement. The arguments after it hold no `await` and
no call but `len`, `str`, `int` and `sum`. An object that is kept, as `page = Page(items=items, total=total)` in a
function that goes on to use `page`, needs `copy.deepcopy` of each item, because a change to one would show in the other.
Structures that would hold references, such as graphs, hold list indices instead.

## Types and syntax

- `int` (64-bit), `float`, `bool`, `str`, `bytes`, `list[T]`, `dict[K, V]` and `set[T]` whose keys and items are `int`, `str`,
  `bytes`, `bool`, enums, `Decimal`, `UUID`, dates and times, or tuples, `frozenset`s or unions of them, such as
  `set[tuple[int, int]]`, `T | None`, unions such as `int | str`,
  `tuple[A, B]`, `tuple[T, ...]`, `NamedTuple` classes, enums, and classes with fields and methods. A class with fields needs `@dataclass` or an `__init__` method,
  because CPython builds `P(1, "a")` only through one of them.
- `class Color(Enum):` with members `RED = 1`, `RED = "red"` or `RED = auto()` is an enum, as `from enum import Enum,
  auto` gives it: a member is one `int64_t` number, copied like an `int`, as a Rust enum without data is one integer.
  `Color.RED`, `c.name`, `c.value`, `Color(1)` (`ValueError` when no member has the value), `for c in Color`,
  `list(Color)`, `==`, `!=`, `is` and `is not` between members of one enum, printing, `repr`, f-strings with a format
  spec, and dict keys and set items work as in CPython. The values are all `int` or all `str`, or in a plain `Enum` all
  of one `float` or tuple type, and `auto()` numbers
  the members from 1 only when every member uses it, because CPython's numbering after an explicit value changed
  between versions. Two members with one written value are rejected, as CPython would make the second another name for
  the first; an alias is written as one, `CRIMSON = RED`. Ordering the members of a plain `Enum` is rejected, as in
  CPython, and so is an enum that crosses into Python from an extension
  module. A set of members prints in a fixed order of its own, because CPython hashes a member by its name, a `str`.
- `Decimal` and `UUID` come from `from decimal import Decimal, ...` and `from uuid import UUID, uuid4, uuid5, ...`, or
  from `import decimal` and `import uuid`, written as `decimal.Decimal` and `uuid.UUID`. A `Decimal` is exact decimal arithmetic under CPython's
  default context: 28 digits, `ROUND_HALF_EVEN`, exponents from -1000026 to 999999. `Decimal("1.10")` reads a
  `str` as CPython does, `Decimal(3)` an `int`, `Decimal(0.1)` the exact value of the `float`, and `InvalidOperation`
  is raised for a text that is not a number. A coefficient of up to 36 digits lives in the value itself and a longer
  one on the heap, so a `Decimal` is owned like a `str`: moved or borrowed, never copied silently. `+ - * / // % **`
  between two `Decimal`s or a `Decimal` and an `int` give CPython's result, including its exponent, so
  `Decimal("1.10") + Decimal("2.205")` prints `3.305`; `**` takes an `int` exponent and is worked out with more digits
  than the 28 it is rounded to, as CPython does. Mixing a `Decimal` with a
  `float` in arithmetic is rejected, as CPython raises `TypeError`, but `==`, `<` and the other comparisons with an
  `int` or a `float` compare exact values. `d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` takes any of the
  `ROUND_` names written out, `round(d, 2)` quantizes, `round(d)` and `int(d)` give an `int` (`OverflowError` when it
  leaves 64 bits), `float(d)`, `abs(d)`, `-d`, `d.normalize()`, `d.to_integral_value()`, `d.adjusted()` and `d.is_nan()`
  work as in CPython, `sum(xs, Decimal(0))`, `min`, `max` and `sorted` over `Decimal`s work, and `str`, `repr`,
  f-strings with specs such as `f"{d:,.2f}"` and the hash equal to that of the equal `int` match CPython. A division
  by zero raises `DivisionByZero`, an undefined result `InvalidOperation`, both under `DecimalException` and
  `ArithmeticError`. `getcontext`, `Context`, `localcontext`, `as_tuple` and a `Decimal` that crosses into Python
  from an extension module are not supported yet. A `Decimal` is not a `NewType` base.
- A `UUID` is 16 bytes copied like an `int`: `UUID("...")` takes CPython's forms (32 digits, hyphens, braces, a
  `urn:uuid:` prefix) and raises `ValueError` with CPython's message, `uuid4()` reads `/dev/urandom`, `uuid5(NAMESPACE_DNS,
  name)` hashes with SHA-1 as CPython does, and `str`, `repr`, `.hex`, `==`, `<`, dict keys and set items match CPython.
  A `UUID` takes no format spec and does not cross into Python from an extension module yet.
- A `Decimal` or `UUID` field of a pydantic model or a FastAPI parameter reads and writes as pydantic does: a `Decimal`
  from a JSON string, integer or float and written as a string, a `UUID` from any form `UUID("...")` takes and written
  hyphenated, with pydantic's errors (`decimal_parsing`, `finite_number`, `decimal_type`, `uuid_parsing`, `uuid_type`).
  A `Decimal` field takes `gt`, `ge`, `lt`, `le`, `multiple_of`, `max_digits` and `decimal_places` as numbers written
  in the program (`decimal_max_digits`, `decimal_max_places` and `decimal_whole_digits` give pydantic's messages), and
  `Field(max_digits=...)` on any other type is rejected.
  `StrEnum`, `IntEnum`, `class Color(str, Enum):` and `class Color(int, Enum):` are enums too, with the data type
  before `Enum` as CPython asks. In `==`, `<`, `in` and arithmetic their members are the `str` or `int` they hold, and a
  member of a `StrEnum` or `IntEnum` also goes where that `str` or `int` is expected: passed to a parameter, returned or
  used as a key of a `dict[str, V]`. A member of a `(str, Enum)` or `(int, Enum)` does not, because `print`, `str()`
  and f-strings show `Color.RED` for it and the value for the other two (`red`, `1`), as CPython 3.11 and later do;
  write `.value`. `repr` is `<Color.RED: 'red'>` for all. `auto()` numbers a `StrEnum` with the lower case names and an
  `IntEnum` from 1; it is rejected in `(str, Enum)`, where CPython makes the number a `str`. An enum body may hold
  methods, `@property`, `@staticmethod`, `@classmethod`, constants beside the members, aliases and a `__str__` (only
  on a plain `Enum`, as `print` and `format` differ for the other kinds), and `Color["RED"]`, `x in Color` and `len(Color)`
  work. A member whose value is a tuple, with an `__init__` that sets fields and `_value_`, is read through those
  fields. `Color(value)` of an enum with `float`, tuple or `__init__` values is rejected, and so are `_missing_`,
  `__new__`, `_generate_next_value_`, `_ignore_`, `member` and `nonmember`. A member stays a small integer.
- `class P(Flag):` with `from enum import Flag, auto` holds members of int values, `auto()`, earlier members and `|`, `&`
  and `^` of them, every bit named by a single-bit member. It is a class of its own with `|`, `&`, `^`, `~`, `in`,
  `==`, a truth value, `P(3)`, `.value`, `.name`, iteration over the members of a value and `for m in P`, and prints as
  CPython 3.11 and later do (`P.X|W`, `<P.X|W: 3>`, `P(0)`); a value with an unnamed bit raises `ValueError` as the
  default `STRICT` boundary does. `IntFlag`, `boundary=`, `is`, hashing a flag and `x in P` of a class are rejected. A
  class with `__or__`, `__and__`, `__xor__` or `__invert__` is used with `|`, `&`, `^`, `~` and the augmented forms.
- `date`, `time`, `datetime`, `timedelta` and `timezone` come from `from datetime import ...`, or from `import datetime`
  written as `datetime.datetime`; importing both the module and the class `datetime` is rejected, because the name
  would mean two things. A value is a few `int64_t` fields copied like an `int`, and is a dict key, a set item and
  sortable. Constructors raise `ValueError` and `OverflowError` as CPython's do; `timedelta` takes ints and floats,
  rounded half to even. These work: `today`, `now(tz)`, `fromisoformat` (CPython 3.11's grammar), `isoformat(sep,
  timespec)`, `strftime` and `strptime` with the directives that mean the same on every platform (a literal format with
  another directive is rejected), `fromtimestamp`, `timestamp`, `fromordinal`, `fromisocalendar`, `combine`, `date()`,
  `time()`, `replace`, `astimezone`, `weekday`, `isoweekday`, `toordinal`, `total_seconds`, the fields, `min`, `max`,
  `resolution`, `timezone(timedelta(hours=9))`, `timezone.utc` and `UTC`, `date` and `datetime` plus or minus a
  `timedelta`, `datetime - datetime`, `timedelta` arithmetic and `abs`, comparison (ordering a naive value with an aware
  one raises `TypeError`, and `==` gives `False`), `min` and `max` of two values, printing, `repr` and f-strings, whose
  format spec is read as `strftime`. `utcoffset()`, `dst()` and `tzname()` of a `datetime` give a `timedelta | None`
  and a `str | None`. `from zoneinfo import ZoneInfo, ZoneInfoNotFoundError` gives a zone read at run time from the
  TZif files of the system tz database, as CPython does: `ZoneInfo("Asia/Seoul")` of a literal or any `str`, `.key`,
  `str`, `repr`, `==`, and a key CPython rejects (absolute, not normalized, or outside the folders) raises `ValueError`
  with its message, an unknown key `ZoneInfoNotFoundError`. It looks in `PYTHONTZPATH` or, without it, in
  `/usr/share/zoneinfo`, `/usr/lib/zoneinfo`, `/usr/share/lib/zoneinfo` and `/etc/zoneinfo`; the `tzdata` package is not
  read. A zone is read once, from the version 1 to 4 blocks and the POSIX footer for the years after the last
  transition, and kept until the program ends. A `datetime` takes it as `tzinfo=` of the constructor and `replace`, as
  `tz` of `now`, `fromtimestamp` and `astimezone`, with CPython's `fold`, gap and fold results. A naive
  value stands for the time zone of the computer in `timestamp()`, `astimezone(tz)` and `fromtimestamp`, which read
  and set `fold` as CPython does. `strptime` reads what CPython's pattern for the format reads (`%m%d` of `110` is
  January 10), and a directive typethon lacks or one given twice raises `ValueError`. Two values of the same
  zone compare and subtract by wall time and values of different zones by UTC, as CPython documents; `+ timedelta` moves
  the wall time; `isoformat`, `%z`, `%Z`, `timestamp()`, `repr`, hashing and the JSON of a model hold the zone's offset.
  `.tzinfo` of a `datetime` or a `time` is a `tzinfo | None`, which is tested with `is None`, printed, compared with
  another one and given as `tzinfo=` or `tz`, and `astimezone()` without an argument gives the time zone of the computer
  with its name. A `ZoneInfo` as the `tzinfo` of a `time`, `.tzinfo == timezone.utc`, `ZoneInfo.no_cache`, `from_file` and `clear_cache`,
  `utcnow`, `utcfromtimestamp`, `ctime`, `timetuple`, `isinstance` tests,
  `sum` of timedeltas, ordering a `date` against a `datetime`, ordering a `timezone` or a `ZoneInfo` and passing a
  value across the extension boundary are rejected. In a pydantic model, a FastAPI parameter or a response,
  a value is read and written as pydantic-core does, with its error types, messages and `ctx`, and the OpenAPI schema
  has the `date-time`, `date`, `time` and `duration` formats; constraints such as `gt` on these types are rejected.
- In a class with `__init__`, the first `self.x = value` in `__init__` declares the field `x` and its type, as mypy
  infers an attribute from `__init__`; an annotation in the class body, `x: int`, fixes the type instead. The
  compiler turns `__init__` into a function whose fields are locals and which returns them as one object at every
  exit, as Rust's `fn new() -> Self { Self { x, y } }` does, so a field left unassigned on one path is the error
  for an unassigned variable, as Swift requires every stored property before `init` returns and TypeScript reports
  TS2564. Inside `__init__`, `self` is read only through its fields until every field is set; after that it may be
  passed whole and its methods called, as Swift's second initialization phase allows. A method cannot add a field, as
  PyO3's classes take no new attribute. A value on an annotated name in the body, `count: int = 0`, with `__init__`
  is rejected, because CPython shares it among all objects; a constant is written as below. Without `@dataclass` an object prints as its address and compares by identity in
  CPython, so `print`, `str`, f-strings and `==` reject it unless it defines `__repr__`, `__str__` or `__eq__`, as Rust prints or compares a struct only with
  `#[derive(Debug, PartialEq)]`; with both, `@dataclass` writes the repr and `==` from the annotated fields, every
  field needs a body annotation, and `__init__` builds the object, as CPython keeps a user's `__init__`.
- A class body may hold constants: `LIMIT = 3`, `LIMIT: ClassVar[int] = 3` (`from typing import ClassVar`) and, in a plain
  class, `LIMIT: Final = 3`. The value is what a module constant may be (literals, operators, tuples, module constants
  defined above the class and constants defined earlier in the body; never `None`), its type is the annotation or
  the type of its value, and a subclass may override it, with the type the base gave. `Cls.LIMIT`, `obj.LIMIT`,
  `self.LIMIT` and `cls.LIMIT` in a `@classmethod` read it. The compiler writes each constant as a `@property` that
  returns the value, so a read through an object calls the `LIMIT` of the object's own class, as CPython's lookup
  does, and `Cls.LIMIT` is replaced by the value of the class it names, as module constants are. In a `@dataclass`,
  `x = 3` is a constant and `x: int = 3` a field, as in CPython, and `Final` is rejected there because CPython makes
  it a field. No code assigns a constant through an object: `obj.LIMIT = 4` and `self.LIMIT = 4` are errors, because
  they make a field of the object. A constant cannot share its
  name with a field, a method or a property of its class or of a base, and an empty tuple needs a `ClassVar[tuple[int, ...]]` annotation. In
  `__init__`, `self.LIMIT` is replaced by the value for the class that `__init__` is compiled for, so it is rejected
  where a subclass overrides the constant and has an `__init__` of its own, whose `super().__init__()` would read
  the base's value where CPython reads the override. An extension module gives Python callers a read-only attribute on
  the object, as for a property, and none on the class.
  A constant that code assigns through its own class, `Counter.count += 1` in a function, a method or the module, or
  `cls.count += 1` in a `@classmethod`, is a module value named `Counter__count` that the compiler declares before the
  class: the assigning function declares it `global`, and the property returns it, so `obj.count`, `Counter.count` and
  a subclass's read see the changes, as CPython's lookup does. `cls.count += 1` is rejected where the class has a
  subclass, because CPython then gives the subclass an attribute of its own.
- A class body may hold a class or an enum: `class Order:` with `class Status(Enum):` inside. The compiler moves it
  to the top level under its own name, before the outer class, and `Order.Status` becomes `Status`, so the name must
  not be taken, a nested class takes no decorator (CPython prints a nested dataclass as `Order.Line(...)`), and
  `self.Status` and a quoted `"Order.Status"` are not read. `__slots__ = ("x", "y")`, `[...]` or `()` in a class
  without a base is checked, not stored: every attribute the class sets must be listed, as CPython raises
  `AttributeError` for another, and the line is then dropped, as objects have only the fields their class sets.
- `@dataclass(frozen=True, slots=True, kw_only=True, eq=False)` takes these options and only these; `repr`, `init` and
  `match_args` may be given as `True`, `order=True` writes `__lt__` and `__le__` that compare the fields in order (a class
  that defines one itself with `order=True` is rejected, as CPython raises), and `unsafe_hash`, `weakref_slot` and
  `False` for `repr`, `init` or `match_args` are rejected, because an object has no hash yet. `eq=False` leaves the class
  without the `__eq__` that `@dataclass` writes, so `==` on its objects is rejected as it is for a class without
  `@dataclass`, because CPython would compare their identity and typethon's objects have none; a class of that kind
  is not exported to Python, as is one with `compare=False` or `repr=False` fields. `replace(obj, f=v)`,
  `astuple(obj)`, `fields(obj)` (only `.name`) and `is_dataclass(x)`, decided when compiling, are accepted from
  `dataclasses`: `replace` reads the old object's fields as it builds the new one, so a field not given must be an
  `int`, `float`, `bool`, `str`, enum or optional of these, and `astuple` takes the same kinds of fields, because
  CPython would share or deep-copy anything else. `slots=True` changes nothing, as no
  object takes another attribute. In a `frozen=True` class an assignment to a field, through `inout`, a method or a
  loop variable, a change of a field's list or dict and a nested field assignment are errors that name the class, as
  Rust's `&T` is read-only all the way down, and `__init__` is the one `@dataclass` writes, as CPython's frozen
  `__setattr__` refuses the assignments of a handwritten one. A frozen object is not hashable here yet, so it is no
  dict key or set item. A subclass keeps the `frozen=` of its base, as CPython requires.
- `from dataclasses import asdict` gives `asdict(obj)`, a `JsonValue` (the `Any` of `json.loads`) that holds the
  fields of the dataclass object as a dict, with nested dataclasses, lists and dicts converted as CPython does, and
  prints as CPython's dict does. It is written as `model_dump()` is, so only fields of `int`, `float`, `bool`, `str`,
  optionals, lists, dicts with `str` keys and such dataclasses are accepted, because a tuple, enum or date would
  differ from CPython's copy. A pydantic model is rejected, for which CPython raises TypeError, and so is
  `dict_factory`.
- `from dataclasses import field` gives a field `field(default=x)`, `field(kw_only=True)` and `field(default_factory=F)`,
  where `F` is `list`, `dict`, `set`, `int`, `str`, `float`, `bool`, a class, a function without parameters or
  `lambda: expr`, and a call evaluates it each time, as CPython does. `kw_only=True` on the class or the field makes the
  field a keyword-only parameter placed after the others, in `repr` and `==` it stays where it is declared, a
  keyword-only field is left out of `__match_args__`, and the rule that a field without a default may not follow one
  with a default covers the other fields only. `__post_init__(self)` runs at the end of the generated `__init__`
  after the fields are set, and its plain `self` may change them, as in `__init__`. `field(compare=False)` leaves the field out of `==` and `field(repr=False)` out of `repr`, as in CPython. Another
  `field` argument, such as `init=False`, `hash` or `metadata`, is rejected, as is `InitVar` and `__post_init__` in a
  class with its own `__init__`.
- A class may name one class defined above it as its base: `class Square(Shape):`. The subclass takes a copy of
  each base method it does not define and compiles it again with `self` as the subclass, as Rust compiles a trait's
  default methods for each implementing type, so `self.area()` in an inherited method calls the subclass's `area`, as
  CPython's lookup does. An inherited method is checked only when something calls it, as C++ instantiates a class
  template's member function only when it is used, because CPython fails only when the call runs.
  `super().m(...)` calls the base's `m`, and `super().__init__(...)` builds the base's object and moves its fields
  into the subclass, so it is a statement of `__init__`. A `@dataclass` subclass of a `@dataclass` adds its fields
  after the base's, a subclass without `__init__` or `@dataclass` takes the base's, and a `@dataclass` subclass of a
  class with `__init__` is rejected, because CPython's generated `__init__` never runs the base's.
  A class may name several classes, `class Dog(Animal, Loud):`, whose method resolution order is CPython's C3
  linearization (an order that does not exist is rejected as CPython rejects it). The subclass takes, for each method
  name, the copy from the first class of that order that defines it, and `super().m()` calls the next class after
  the one the method was written in, so a diamond runs each `m` once in CPython's order. Only the first base is a type
  the subclass stands in for, as above: an object of `Dog` is passed where an `Animal` is wanted, but not where a
  `Loud` is, and `isinstance(x, Loud)` is rejected for it, because the other bases are never subtypes for typethon. The
  other bases may not define `__init__`, and have fields only as a `@dataclass` whose subclass is a `@dataclass`, which
  takes the fields in the reverse of the order, as CPython's does. A generic class cannot be one of several bases.
- A class that has a subclass, named in an annotation, means that class or any subclass: `shapes: list[Shape]`
  holds `Square` and `Circle` objects, and `s.area()` calls the `area` of the object's own class, as CPython's lookup
  does. Such a value is a pointer to a vtable and a pointer to the object, as Rust's `Box<dyn Trait>` is: a field
  is read through the offset the vtable holds and a method through its slot, as a C++ vtable with single
  inheritance does. A class without a subclass stays a plain value, because the compiler sees the whole program,
  as a sealed class lets Kotlin and Scala dispatch statically. An object becomes such a value where an annotation of
  its base asks for one; passed as a read or inout argument it is lent in place, and stored, appended or returned
  it moves to the heap. It stands in for the base only with each of the base's fields at the same type, and each
  method a call on the base reaches must take and return the base method's types, as a Rust type coerces to
  `dyn Trait` only when it implements every method. An inout parameter of such a type changes field by field and is
  not assigned whole, because the caller may have lent a subclass object. `print` and `==` on it need every class
  it may hold to be a `@dataclass`, and `==` is false between objects of different classes, as the `__eq__` that
  `@dataclass` writes is. An extension module cannot pass such a value to or from Python yet, and gives Python
  callers each subclass as a type of its own.
- `from abc import ABC, abstractmethod` makes an abstract class: `class Shape(ABC):` with `@abstractmethod` methods,
  and properties written `@property` above `@abstractmethod`. The body of an abstract method is `...`, `pass`,
  `raise NotImplementedError` or real code that a subclass reaches with `super()`; a `...` or `pass` body that should
  give a value is compiled as `raise NotImplementedError`, so `super().m()` on it is rejected, because CPython would
  give None. A call that builds a class with an abstract method left is a compile error with CPython's list of names,
  `Can't instantiate abstract class Shape without an implementation for abstract methods 'area', 'name'`, as
  CPython words it in the running version; a classmethod of the abstract class itself that calls `cls(...)` is
  rejected for the same reason, so build through a subclass. `@abstractmethod` without `ABC` among the bases is
  rejected, because CPython then enforces nothing, and so is an abstract static or class method or `__init__`. An
  abstract class with no field, `__init__` or `@dataclass` is allowed as a base, as it builds no object of its own;
  `ABC` may follow a base class, `class Mid(Shape, ABC):`, or stand beside `Generic[T]`. A
  call on a value annotated with the abstract class always dispatches, as it does for any class with a subclass.
  `@override` from `typing`, where the running Python has it, is an error when no base class has a method of that
  name.
- `from typing import Protocol` makes a protocol: `class Speaker(Protocol):` with methods whose body is `...` and
  fields like `name: str`. A class fits it by having every method with the same parameter and return types and every
  field at the same type, without naming it. A protocol is the type of a parameter, `def talk(s: Speaker)`, and
  typethon compiles one copy of the function for each class it is called with, as it does for a type variable bound
  to a class, so `s.speak()` is a direct call; two parameters of one protocol take two classes. An argument that does
  not fit is rejected with what it lacks. A protocol is not a type for a return value, a field, a variable or a list
  item, because a value of it would need a vtable per class that happens to fit, and `isinstance` with it is
  rejected, as CPython needs `@runtime_checkable`; a list of mixed classes needs an abstract base class instead. A
  protocol is not built, and a protocol may extend others (`class Both(Reads, Writes, Protocol)`). A class may name
  protocols among its bases, `class Dog(Speaker):` or `class Dog(Animal, Speaker):`, which only asserts that it fits
  and is checked unless the class is abstract; the protocol adds no method to it. A protocol property is a
  `@property`, and a class fits it with a property, as a field and a property of one name cannot share a program.
- `isinstance(s, Circle)` tests such a value against one subclass and narrows a variable to it wherever the test
  holds, in the places a `T | None` test narrows, as mypy and Kotlin's smart casts narrow: `s.radius` reads the
  `Circle` field, and `s` is a plain `Circle` when `Circle` has no subclass of its own or a value that may hold any of
  them when it has. Each class is numbered so its subclasses follow it, so the test compares the object's number with
  one range, as the JVM's and CPython's subclass checks walk no list. Every object the narrowed variable may hold
  must have the fields of the class tested. A `T | None` is tested the same way, `isinstance(value, str)` of a
  `str | None` too: `None` fails the test, and the variable is read as the class where it holds. A narrowed variable moves only where its declared class or another class
  it inherits from is taken, because its object stays where it was boxed. A test that has one answer is rejected:
  the class tested is the value's own or one it inherits from, or does not inherit from it, or the value has no
  subclasses, as ty and mypy report such a test as redundant or unreachable. A tuple of classes is rejected in favour
  of tests joined with `or`, except on a union or an `Any`, described below.
- `A | B`, such as `int | str` or `Point | list[int] | None`, holds a value of one of its types, as a Rust enum with
  data does: a tag and a C `union` of the types, so it takes the size of its largest type and a tag, with no heap
  allocation. A value of one of the types becomes the union where the union is taken, and a read parameter lends the
  caller's value, as an optional does. `isinstance(x, int)` compares the tag and narrows `x` to `int` wherever the
  test holds, in the places a `T | None` test narrows; where it fails, `x` keeps the types left, so the `else` of
  `if isinstance(x, int): ... elif isinstance(x, str): ...` sees the last one. A union has no operators or methods of
  its own: `x + 1` asks for an `isinstance` test first, as mypy rejects it. `==`, `in`, `print`, `str`, `repr` and
  f-strings without a format spec work on the value held, and a union of `int`, `str`, `bool`, enums and tuples is a
  dict key and a set item hashed as CPython hashes the value held, so such a set prints in CPython's order. The
  types must differ to `isinstance`: the same type twice, two list types and a class with its subclass are rejected.
  `int | float | bool` holds each number as the type it was made with: `==` compares the values as CPython does
  (`1 == 1.0`, and an `int` against a `float` exactly), `float(x)` and `int(x)` take such a union, and `isinstance(x, int)`
  holds for a `bool` too, so test `bool` first; as a dict key or set item it is rejected, because `1`, `1.0` and `True`
  are one key. `isinstance(x, (int, float))` and `isinstance(x, int | float)` test a union for several of its types. A
  union or an optional, such as `int | None`, passes where a union with all its types, or all a test left, is taken; one
  that may hold a list or dict does so only from a call. A display of
  mixed items needs an annotation such as `list[int | str]`, as `[1, "a"]` alone has no item type. In a program that uses
  `Any`, `json` or a FastAPI app, a dict or list display of mixed values without an annotation is a `dict[str, Any]`
  or `list[Any]`, whether the values are JSON values or models, such as `{"item_id": item_id, "item": item}`, and so is
  `results = {"id": id}` when a later `results.update({"q": q})` or `results.update({"item": item})` adds another type,
  and `{"id": id, **x.model_dump()}`, where `**` takes an `Any`. An extension
  module passes a union to and from Python, testing the object's type as `isinstance` would.
- `Optional[T]` means `T | None` and `Union[A, B]` means `A | B`, as in `typing`, and `NAME: Final = value` or
  `NAME: Final[T] = value` is a module constant. `typing.List`, `Dict`, `Set` and `Tuple` are rejected in favour of
  `list[...]` and the other builtins, as PEP 585 deprecates them. An import typethon does not provide, such as
  `import ctypes`, is rejected with the list of those it does; `import threading`, `queue`, `pickle` and
  `socket` are rejected with the reason and what to write instead. `typing.cast`, `overload`, `assert_never`,
  `assert_type` and `reveal_type`, and `collections.abc.Collection`, `Hashable`,
  `MutableSequence` and `MutableMapping`, are rejected the same way. `import os`, `sys`, `time`, `random` and `logging` give the names
  of the bullet that starts with `import os`. An import of a file of the program is read as the section on several
  files says.
- `from itertools import chain` and `import itertools` give a program parts of the standard library that are written
  in typethon, in the files of `src/typethon/library/`, which CPython also runs, so a test compares each with the real
  module. A program gets only the definitions it names and those they use, compiled as any generic function is, for
  the types its calls pass, and a module it does not import costs nothing; an error in how it calls one is reported at
  the call, naming `chain` and `T`, never a line of the library. Each takes `list`, `tuple`, `str` and `set` where
  CPython takes an iterable, and `Sequence[T]` where it indexes, because an iterator cannot be passed to a function
  yet, so `islice(count(), 5)` is rejected and `islice(xs, 5)` works; a `deque` or `Counter` held in a variable, field or
  item is read as the list or dict inside it, and so is one given to an `Iterable[T]` parameter of the program. Results, messages, iteration order and
  exceptions are CPython's; the names are
  `itertools` (`chain` of two to four inputs, `chain.from_iterable`, `pairwise`, `product` of two or three inputs and `product(xs, repeat=2)` or
  `repeat=3`, `islice(xs, stop)` and `islice(xs, start, stop, step)`, `count`, `repeat`, `cycle`, `accumulate(xs)` of ints and `accumulate(xs, func)`,
  `takewhile`, `dropwhile`, `filterfalse`, `compress`, `starmap` over pairs, `zip_longest(a, b)` and `zip_longest(a, b, c)`
  with `None` for a missing item and with `fillvalue=x`,
  `groupby(xs)` and `groupby(xs, key)`, which give each group as a list, `combinations`,
  `combinations_with_replacement`, `permutations`, and `batched`
  from Python 3.12; `tee` and `islice` of an iterator are missing, because an iterator is not passed to a function and
  one iterator cannot stand for several), `functools.reduce` with and without an initial value, `functools.cache` and
  `lru_cache` with any literal `maxsize`, which drops the result used longest ago as CPython does, on a function of
  `int`, `str` and `bool` parameters that returns an `int`, `float`, `str` or `bool`, or on a function without
  parameters that returns anything, such as `get_settings()`, whose one object every caller shares; a cached
  function needs a program, not an extension module,
  `functools.partial(f, 1)`
  of a function of the module with literals or variables for its first parameters, which the lambda it becomes reads as it reads any variable, `heapq` and `bisect` on a list of any items that `<` orders: ints,
  floats, strings, tuples and objects of a class with `__lt__`, where `heappush` and `heapreplace` move the item in and
  `heappop` moves it out and the heap array is CPython's, element for element (`nsmallest` and `nlargest`, also with `key=`, `bisect` and `insort` with `key=`, and `merge` of two lists), `statistics` (`mean`,
  `fmean`, `median`, `median_low`, `median_high`, `mode`, `multimode`, `quantiles` (with `n=` and `method=`), `pvariance`, `variance`, `pstdev`, `stdev` and
  `StatisticsError`) on `float` data, whose sums are exact as `math.fsum` is but whose last digit can differ from
  CPython's exact fractions, `operator` on `int` (`add`, `sub`, `lt` and the like) with `itemgetter(1)` and
  `attrgetter("a.b")` in a call such as `key=itemgetter(1)` as the lambda they mean, `string`'s constants,
  `textwrap.dedent`, `textwrap.wrap`, `fill`, `shorten` and `indent` (`width`, `initial_indent`, `subsequent_indent` and
  `break_long_words` for `wrap` and `fill`, `placeholder` for `shorten`; the other options of `TextWrapper` are
  missing), `string.Template` with `substitute` and `safe_substitute` of a `dict[str, str]` and keywords of text,
  `calendar` (`isleap`, `leapdays`, `weekday`, `monthrange`, `monthcalendar`, `day_name`, `day_abbr`, `month_name`,
  `month_abbr` and `MONDAY` to `SUNDAY`; a weekday is an `int`, so a tuple that holds one prints `(3, 29)` where CPython
  3.12 prints `(calendar.THURSDAY, 29)`), and `collections`: `deque[T]` (a list inside, which takes
  constant time on average at both ends, as every list does for `xs.pop(0)` and `xs.insert(0, x)`), `Counter[T]` made from `Counter("text")`, a list, tuple, set, generator expression, dict, another `Counter` or keywords
  (`Counter(a=1)`), with `update` and `subtract` taking an iterable, a mapping or a `Counter`, `total`, `elements`,
  `most_common` in CPython's order, `+`, `-`, `&`, `|`, unary `+` and `-`, `==`, a missing key read as 0 without adding
  it and `del`, `OrderedDict[K, V]` (printed as the running Python prints it, with `move_to_end` and
  `popitem(last=)`), `ChainMap(a, b)`, which takes its dicts (so they cannot be used after it, as CPython would share
  them), reads the first map that holds a key, writes to `maps[0]`, `new_child()` (which consumes the chain) and
  `parents` (a chain of copies), and `defaultdict(F)` where `F` is `int`, `float`, `str`, `bool`, `list`, `set`,
  `dict`, `deque`, `Counter`, `OrderedDict`, a class of the program, a function of the program without parameters that
  names its return type, or a lambda without parameters that makes a literal (`lambda: [0]`, `lambda: 5`), calls a
  class (`lambda: Pile()`) or is `lambda: defaultdict(int)`, with an annotation `defaultdict[str, list[int]]` whose
  value type one factory makes (two factories for one value type are rejected, because the annotation could not say
  which is meant); `print(d)` works for a builtin or class factory, as CPython prints the class, and not for a function
  or lambda, which CPython prints with an address. `d[a][b] += 1` works on a `defaultdict` of `defaultdict`. `len(d)`, `d[k]`, `d[k] += 1`, `k in d`, `for k in d` and `print(d)` work on them as in CPython, where `d` is
  a variable, a field (`self.counts[k] += 1`) or an item of a list or dict; and
  `namedtuple` is refused, with an unsafe fix that writes the `NamedTuple` class with `int` fields to correct. A name of the program may not be one it imports.
- `Literal["a", "b"]`, `Literal[1, 2]` and `Literal["a", None]` hold a `str` or `int` that is one of the values, as
  TypeScript's string literal types do, and are the plain `str` or `int` when the program runs. A literal or another
  `Literal` whose values are among them is accepted where one is expected, in an argument, assignment, return, default
  or element; a `str` that is not known to be one is rejected, with the advice to write a value or test the value
  first. A `Literal` is read as `str` or `int` wherever those are read. `x == "a"` narrows `x` to the values left in
  the branch, and `match` on a `Literal` is complete when every value has a case, so it needs no `case _:`. Values
  other than `str`, `int` and `None`, such as `True` or an enum member, are rejected: annotate `bool` or the enum.
  An extension module raises `ValueError` for a Python value that is none of the values.
- `Annotated[T, extra...]` means `T` wherever an annotation stands; the extra parts are for decorators and
  frameworks, and `astutil.annotated_parts(node)` gives them to the stages that read them. `Name = int | str`,
  `Name: TypeAlias = ...` and, where the running Python parses it, `type Name = ...` at the top level name a type. An
  alias names concrete types only: one with a type variable is rejected. `UserId = NewType("UserId", int)` makes a
  type that holds an `int` when the program runs and that `int` is not accepted for, as mypy keeps it apart; write
  `UserId(5)` to make one. It takes `int`, `float`, `bool` and `str` as its base, and arithmetic on it gives the base.
  `object` is rejected outside the parameters of `__eq__`, `__exit__` and `__aexit__`, because typethon checks every
  value's type: write the union, class or type variable the value has. `typing.Any` is the one type that holds a JSON value, a `dict` with `str` keys, a `list`, a `str`, an
  `int`, a `float`, a `bool` or `None`, as `json.loads` gives one, and a class `JsonValue` of the program holds its
  JSON text. A `dict`, `list`, `str`, `int`, `float`, `bool`, `None`, or an optional or `dict[str, ...]` of them,
  becomes an `Any` where one is expected, and an `Any` becomes the type of the variable, parameter, field or
  return value it is given to, which is checked when the program runs and raises a `ValueError` with pydantic's
  validation text where the value is unfit, where CPython would carry on with the wrong type. `x["k"]`, `x[i]`, `k in x`, `len(x)`, `x.get(k, default)`, `x.keys()`, `x.values()`,
  `x.items()`, `x is None`, `x == y`, `x < y`, a condition, `print(x)` and `str(x)` read it as CPython reads the
  value, with CPython's `KeyError`, `IndexError` and `TypeError` text; `x == 1.0` is true for `1`, as in CPython.
  A model, dataclass instance or enum member, and an optional, list, set, tuple or dict of them, also becomes an
  `Any` where one is expected (`{"item": item}`, `results.update({"user": user})`, `results["q"] = q`, `x: Any = item`),
  as the JSON that FastAPI's `jsonable_encoder` makes of it, a model as `model_dump(mode="json", by_alias=True)`, so the
  answer is FastAPI's. CPython keeps the object there, and `print`, `==` or `["name"]` would see the object, so such an
  `Any` is marked as holding objects: `print`, `str`, `repr`, an f-string, `==`, `<`, `len`, `in`, `x[k]`, `x.get`,
  `x.keys()`, `x.values()`, `x.items()`, a condition, `**x` and `json.dumps` on it raise `TypeError`, where CPython shows
  or reads the object, while returning it, writing it as a route's answer, `jsonable_encoder`, `update`, `x[k] = v`
  and putting it in another `Any`, list or dict work. The mark stays on a container that holds it; `x["item_id"]` of a
  `dict[str, Any]` is a plain `Any`. `jsonable_encoder(x)` of such a value is a plain `Any`. A `datetime`, `date`, `time`,
  `timedelta`, `Decimal`, `UUID` or `bytes` alone does not become an `Any`, because `jsonable_encoder` writes it
  differently from a model field; put it in a model or write `str(x)`. `for item in x` gives the items of a JSON array,
  each an `Any`, and the keys of an object. Arithmetic, `int(x)`, `<=` and `>=` on an `Any`
  are rejected until a test tells its type: assign it to a typed variable, as in `names: list[str] = data["names"]`, or
  test it. `isinstance(x, T)`, where `T` is `dict`, `list`, `str`, `int`, `float`, `bool`, or a tuple or `|` of them, and
  `type(x) is T` answer as CPython does: `True` is an `int`, `1` is not a `float` and `1.0` is one. Any other class, such as
  `set`, is an error. Where a test for one type holds, a name or field `x` is read as that type, a `dict` as `dict[str, Any]`
  and a `list` as `list[Any]`, until it is assigned or changed; where the test fails, or names several types, it stays an
  `Any`. An `x["k"]` or a call is tested but not narrowed: give it a name first, as in `if isinstance(v := d.get("k"), int):`.
  A test looks at the start of the JSON text and takes the same time for any object or list. A read of the narrowed
  name as its type parses its text once, so `for k, v in x.items()` is one parse and each `v` is ready, and a recursive
  walk takes time in proportion to the size of the document times its depth. `len(x)`, `k in x` and `x[k]` parse the
  text each time, so a loop over indexes should first bind `xs: list[Any] = x`. A `dict` or `list` taken out of a narrowed one is
  stored elsewhere with `copy.deepcopy(v)`, which also gives a value that may be changed in place. An `int` outside 64
  bits raises when it is read as an `int`. `x.keys()` is a `list`, not a view. `Any`
  held in a variable, a field or an item of a `dict[str, Any]` or `list[Any]` is changed in place by `x.update(d)`,
  `x[k] = v`, `del x[k]`, `x.pop(k, default)` (the default is required) and `x.append(v)`, as in
  `item_dict.update({"price_with_tax": 1.2})` and `data["tags"].append("x")`, with CPython's `KeyError`, `IndexError` and
  `TypeError` text, and `d["a"]["b"] = 1` of a `dict[str, Any]` d changes the item in the dict. An item read out of an
  `Any` (`x["a"]`, `x.get(k)`, `x.values()`, `x.items()`, `**x`) is a copy that CPython shares with `x`, so changing
  one in place raises `TypeError` instead of leaving `x` as it was; read it, change it and assign it back
  (`inner = x["a"]; inner = {...}; x["a"] = inner`). A list, dict or object stored in an `Any`, and an `Any` stored
  elsewhere or bound to a typed list or dict, moves, as in any other container, so a later use of its old name is a
  `moved-value` error with the fix `copy.deepcopy(...)`; `json.dumps({"tags": tags})` only reads it. An
  item bound to a typed name, `names: list[str] = x["names"]`, is a copy, and a function that then changes `names` or
  that item in place is rejected with the same fix. An `Any` tested as `int` may hold `True`, so storing it where no
  type is written keeps the `Any`. `setdefault`, `extend`, `insert`, `remove`, `clear`, `sort`, `popitem`
  and `x.pop(k)` without a default are rejected on an `Any`, because a class with a method `setdefault` takes the name from
  every dict. `{**x}` and `f(**x)` of a function with `**kwargs: Any` read the members of an `Any` object as the
  entries of a new `dict[str, Any]`. Every change writes the JSON text again, so a loop that changes a large `Any` takes
  time in proportion to its size for each change. `Any` parameters in a
  function a Python module exports are rejected, as `JsonValue` has special methods Python would not call.
- Parameters need annotations, except where the next item says. A return annotation may be left out of
  a function or method: its type is the type of its `return value`s, and `None` when it has no such `return`,
  as TypeScript infers it, and a method may be called above the place it is defined. A recursive call needs a `return`
  above it that settles the type, or the error asks for the annotation. A function that returns a value on one path
  and on another has a bare `return`, a `return None` or no `return` returns `T | None`; a function whose `return`s give different types returns
  their union, and `if not user:` on `Account | bool` narrows `user` to `Account` after it, as `False` is the only
  `bool` such a function returns. `main` and `__init__` return `None`. The
  annotation stays required in an extension module, on a decorated function (`@contextmanager`; a
  `@property` infers it), `__enter__` and `__exit__`, a protocol or abstract method, a generic function and a method of
  a generic class, and a function whose result a module value needs before it is built.
  Locals take the type of their first assignment. `x: T` without a
  value gives `x` the type `T` at the first assignment of `x` that follows, and the paths that reach a use of `x`
  without an assignment are rejected as an unassigned variable. An empty `[]` or
  `{}` takes its item type from the first `xs.append(x)`, `d[k] = v` or assignment of a filled literal to the same
  name, as mypy's partial types do, and an empty `set()` takes it from the first `s.add(x)`; using the name before
  that, or never filling it, asks for an annotation like `xs: list[int] = []`. A module value that starts empty, as
  `items = {}`, takes its type from the first such change anywhere in the program, in a function or a handler, so
  `items["foo"] = {"name": "Fighters"}` in a startup handler gives `items` its type; a later change of another type is
  an error, and a name that nothing fills asks for the annotation.
- `-> NoReturn` and `-> Never` declare a function that never returns: a path that reaches its end, or a `return`, is an
  `invalid-return-type` error. A call of one as a statement ends the path in the caller, as it does for mypy, pyright and
  Rust's `!`: `if x is None: fail("...")` leaves `x` without `None` after it, a function may end in such a call, and what
  the path moved or left unassigned does not count after it. This holds for functions, methods, nested functions, an
  awaited `async def`, functions of other files, `sys.exit`, `os._exit`, `os.abort`, `parser.error` and `parser.exit`. A
  parameter `Callable[[str], NoReturn]` takes only a function that never returns; no other type holds `NoReturn`. A
  function without a return annotation whose every path raises or exits is inferred as one, unless a class has subclasses
  that may override it. One annotated `-> None` stays a function that returns, as in mypy, pyright and Rust, so a
  change of its body never breaks a caller; where a caller is rejected only for that, the error names the function and
  has a safe fix that writes `-> NoReturn` and its import.
- A parameter of a top-level function in a program may be left without an annotation when no default is given and every
  call passes the same type, as TypeScript infers a parameter from its contextual type: `def total(prices, count)` called
  as `total([1, 2], 3)` takes `list[int]` and `int`, and a literal type is widened to its base. A second call that passes
  another type is an `invalid-argument-type` error that names both types. A function that nothing calls, one whose call
  passes `None` or a function value, and every function of an extension module (Python calls it with any type) keep the
  `missing-annotation` error. A function used as a value and never called directly counts as not called.
  A parameter that no call gives a type takes it from its body instead, where the parameter is passed whole, by position or
  keyword, as an argument to a parameter with a written type: a function of the program or a method of a module value,
  such as `password_hash.hash(password)`, where `def hash(self, password: str)` makes `password` a `str`. Every such use
  must name the same type; uses that disagree, a callee whose parameter is itself unwritten, and operators or attribute
  reads on the parameter give no type and keep the `missing-annotation` error.
- Two branches of one `if` may give the same name different types or different ownership when the name is used nowhere
  else in the function, and each branch assigns it before reading it, as in
  `if item_id in items: item = items[item_id]` (a borrow of the stored dict) `else: item = {...}` (a new dict); each
  branch has a variable of its own, as Rust's `let` in each arm does.
- A parameter or a `@dataclass` field may have a default built from literals, operators, tuples, `None` and module
  constants, so evaluating it at each call gives what CPython's single evaluation gives. Calls to functions, methods
  and constructors take keyword arguments (`greet("ann", times=3)`, `Box(height=4, width=2)`); arguments run left to
  right as written, as in CPython, and are then passed in parameter order. Builtins and their methods take only the
  keywords this page names, such as `sep`, `end`, `file`, `key`, `reverse`, `default`, `start`, `maxsplit` and `strict`.
- `def f(first: str, *rest: str, sep: str = ", ")` gathers the extra positional arguments into `rest`, a
  `tuple[str, ...]` built at the call and lent to the function, and the parameters after `*rest` or a bare `*` are
  keyword-only, as in CPython. `f(*t)` passes a `tuple[str, ...]` as `rest` itself, without a copy, a `list[str]` as `tuple(xs)`, and a variable
  of a tuple of known length such as `tuple[int, str]` as its parts, `f(a, b)`; any other `*` in a call of a function of the program is rejected.
  `def f(name: str, **fields: T)` gathers the keywords no parameter takes into `fields`, a `dict[str, T]` built at
  the call that the function owns and may change, in the order they were written; a name that is positional-only
  goes there too. `f("a", x=1, **d)` with a `d` of `dict[str, T]` adds the entries of `d` after them and raises
  CPython's `TypeError` (`f() got multiple values for keyword argument 'x'`) when a key of `d` names a parameter or
  keyword the call gives already; `**d` must be a variable or a field, a call has one `**`, and every parameter that a
  key of `d` could fill must be given by position or by name, because only the keys tell, so `f(1, **d)` with
  `def f(a: int, b: int = 0, **kw: int)` is rejected. `def g(*args: T, **kwargs: T): return f(*args, **kwargs)`
  forwards both, and `**` in a call of a function without `**kwargs` is rejected. A function a Python module exports
  takes no `**kwargs` yet. Extension modules bind them as CPython does,
  with its messages, and the stub writes `*rest: str` and `*`. Parameters before a `/` are positional-only, as in
  `def clamp(value: int, low: int, high: int, /)`: a call that names one by keyword is rejected, because CPython would
  raise `TypeError`. An extension module does not export a function or method with one yet, because its binder takes
  each argument by name as well.
- `if`, `elif`, `else`, `while`, `for x in xs`, `for c in s`, `for k in d`, `for v in d.values()`, `for k, v in d.items()`,
  `for i, x in enumerate(xs, start)`, `for i, c in enumerate(s)`, `for a, b in zip(xs, ys)`, `for x in reversed(xs)`,
  `for c in reversed(s)`, `for i in reversed(range(n))`, `for a, b in pairs` over a list or set of tuples,
  `for i in range(a, b, step)`, `break`, `continue`, `return`,
  and an `else` block on `for` and `while` that runs when the loop ends without `break`. A loop target may hold
  tuples inside tuples, `for i, (a, b) in enumerate(pairs)`, `for (a, b), c in rows` and `{k: v for k, (v, _) in
  d.items()}`; each name reads its part of the item, as `row[0]` would, and `_` reads nothing. A loop narrows as its
  body allows: after `while x is None: x = f()` and after a `while True:` that ends in `break` where `x is not None`
  was tested, `x` is present; a variable that is present before a loop and present again at the end of its body and
  at each `continue` and `break` stays present in every pass, and one that is not is unnarrowed in the whole loop.
  A function parameter that the body rebinds to a part of itself, `node = node.after`, borrows the caller's value
  as `cur = node` first would, so `while node is not None: ...; node = node.after` walks a structure without a
  copy. `zip` and `enumerate` take
  whatever a `for` loop takes except `items()`: a list, a `tuple[T, ...]`, a set, a dict or its `keys()` and `values()`,
  a str, `range(...)` and a generator call or iterator variable, and `zip` advances its sources in order and stops at
  the first one that ends, as CPython does, so an iterator behind the one that ended has not given up an item.
  `zip(..., strict=True)` raises `ValueError` when the sources differ in length, after the pairs before it,
  with CPython's messages (`zip() argument 2 is shorter than argument 1`, `zip() argument 3 is longer than arguments 1-2`);
  `strict` is a literal `True` or `False`.
- A function with `yield` is a generator, annotated `-> Iterator[T]` with `from collections.abc import Iterator`:
  calling it gives an iterator that runs the body up to each `yield v`, as in CPython. `for x in gen(...)`,
  `for a, b in gen(...)` over tuples, comprehensions, `list(gen(...))`, `yield from` an iterator or a list, and
  `next(it)`, `next(it, default)` and `next(it, None)` take an iterator. `next(it)` raises `StopIteration` when it
  ends, and a `StopIteration` that leaves a generator body becomes `RuntimeError`, as PEP 479 makes it. A generator
  ends with a bare `return` and takes no value sent in. It compiles as Rust compiles a coroutine: one struct of its
  locals, kept where the call made it, and a function that resumes at the `yield` it stopped at, with no heap
  allocation unless it recurses. The iterator borrows its parameters for as long as it lives, so the caller cannot change a list a
  live iterator reads, and an `inout` parameter is changed through the iterator alone; `str` parameters and tuples
  of them are copied in, so `words("a b")` needs no variable. An iterator stays in the variable or loop its call
  made and is not stored in a list, moved to another name, passed or returned, because its locals may point at each
  other once it has started, as Rust's `Pin` keeps a started future in place. A loop left early by `break` or an
  exception closes the iterator at its `yield`, dropping its locals without running its `except` blocks, as
  CPython's `close()` raises `GeneratorExit` there; `return` out of nested loops closes the innermost iterator first,
  before an outer `finally` runs. A `yield` that a `finally` reaches while the iterator is closed gives no item: the
  generator ends there, where CPython prints `RuntimeError: generator ignored GeneratorExit` to stderr and goes on, and
  `aclose()` of an async generator raises that error. Where a `yield` stands inside a `try` with a `finally` or inside a
  `with`, closing runs that code, so the iterator goes before what it borrows, and changing or moving a list it borrows is
  rejected until then, even after the last `next(it)`. An iterator in a variable of a function that raises closes before
  the caller's `except` block runs; CPython closes it after that block, because the traceback holds the function's
  variables. A generator that makes its own iterator, directly or through
  another generator, as `yield from walk(child)` does in a tree walk, keeps its locals in a heap block instead of
  in its iterator, as Rust asks for a `Box<dyn Iterator>` where a type would hold itself: the call allocates the
  block, and it is freed when the generator ends, raises or is closed. Each level resumes and closes the level below
  it, so the depth that fits is the one a recursive call fits, and a deeper one stops with
  `panic: stack overflow, the recursion is too deep`. Extension modules do not export generators yet.
- `async def` makes a coroutine, as a generator is made by `yield`: `async def fetch(id: int) -> str` and `await fetch(1)`
  inside another `async def`, for functions, methods, `@staticmethod` and `@classmethod`; the result may be any type,
  `None` included, and an exception passes through `await` to a `try` around it. It compiles as Rust compiles an
  `async fn`: one struct of the locals, and a function that polls the future it awaits and resumes at the `await` it
  stopped at, so a chain of awaits is one allocation per task. A coroutine is made only to be awaited, as
  `await f(x)`, or to be passed to `asyncio.create_task`, `asyncio.gather` or `asyncio.wait_for`; it is not stored in
  a variable, a list or a field, returned, or passed on, because the frame it makes must stay where its first poll
  found it, as Rust's `Pin` keeps it. A forgotten `await` is an `invalid-async` error with a fix. A coroutine that
  awaits itself, directly or through others, keeps the frame of that call on the heap, as Rust asks for `Box::pin`.
  `main` may be `async def main() -> None` when the guard reads `asyncio.run(main())`; `asyncio.run` is not called
  anywhere else. With `import asyncio`: `await asyncio.sleep(s)` (`sleep(0)` yields once), `asyncio.create_task(f(x))`
  gives an `asyncio.Task[T]` that is `await`ed, asked `.done()` or `.cancel()`led, and runs from the end of the queue as
  in CPython; `await asyncio.gather(f(), g())` gives a `list[T]` when every result has one type and is unpacked as
  `a, b = await asyncio.gather(f(), g())` when they differ; `await asyncio.wait_for(f(), timeout)` stops `f` and
  raises `TimeoutError` when the time is out, and takes the variable of a task as well; `import anyio` with `anyio.sleep(s)` is written as `asyncio.sleep(s)`, and every
  other `anyio` name is refused; `asyncio.CancelledError` and `asyncio.TimeoutError` are caught as in
  CPython. A task runs apart from the code that made it, so `create_task` and `gather` take coroutine calls whose
  parameters are owned or copied, as `own[...]`, `str`, tuples and numbers are, never an `inout` parameter, a borrowed
  list or object or a borrowed `self`; the values tasks may share are those that end this item. The event loop is one thread and runs tasks
  in asyncio's order. `.cancel()`, a timeout of `wait_for` and the end of `asyncio.run` raise `asyncio.CancelledError` at
  the `await` where the task waits, so `with` blocks leave, `finally` runs and an `except asyncio.CancelledError` sees it,
  as in CPython; awaiting a cancelled task raises `CancelledError`. The first SIGINT or SIGTERM cancels `main` in the same
  way, and a second one ends the program without waiting for an `await` in a cleanup. `sys.exit` in a task ends the
  program with its code after the other tasks were cancelled. The result of a task of a list, string or object can be
  taken by one `await` only, and a second one stops with `RuntimeError`, because CPython would hand both the same object;
  `await asyncio.gather(*tasks)` as a statement only waits and takes none.
  A list, dict, set or object that a function made and a task also reads, as in `results: list[int] = []`, `await
  asyncio.gather(work(results, 1), work(results, 2))` followed by `print(results)`, or in a nested `async def` that
  `create_task` runs, is shared as Rust shares an `Rc<RefCell<T>>`: the variable becomes a slot of a hidden module table
  that counts its holders, the owner and each task hold it, and the last one to end frees it, so a task may outlive
  the function that made the object. What the object holds is read again after each `await`, so an item, a slice or a
  view of it is not kept across one, as for a module value; a variable that only one task takes, with no later use, is
  still moved. A task cancelled before its first step, and a kept function that reads the object, keep its slot until the
  program ends. A method runs as a task in the same way: `pool = Pool()` with `asyncio.create_task(pool.work())`, or with
  `await pool.run()` where `run` starts `asyncio.create_task(self.work())`, shares `pool` when one assignment in the
  function makes it, its class has no base and no subclass, and it is stored in no field, list or dict; a function that
  takes the object or list as a parameter and starts such a task shares its caller's. A lock, queue or stream that
  `__init__` puts in a field and nothing replaces is awaited through that field, as `await self.queue.get()`; any other
  field is not read across an `await` there. An object made elsewhere, such as `clients[name]`, is rejected.
  `async with` calls `__aenter__` and `__aexit__` of a class, `aclosing(x)` or an `@asynccontextmanager` function, and of a
  variable or field that holds such a class, as `async with lock:` and `async with self.lock:` do. Extension modules do not
  export coroutines yet.
- `asyncio.Lock`, `Event`, `Condition`, `Semaphore`, `BoundedSemaphore` and `Queue[T]` (with `maxsize`, `put`, `get`,
  `put_nowait`, `get_nowait`, `task_done`, `join`, `qsize`, `empty` and `full`, and `asyncio.QueueFull` and
  `asyncio.QueueEmpty`) are shared handles, as a `WebSocket` is: a copy is another name for the same lock, event or
  queue, so a task takes one as a parameter, a class holds one in a field, a module value holds one and a nested
  function reads one, and every holder waits on the same waiters. They are ported from CPython 3.11's `locks.py` and
  `queues.py`, so tasks wake in the same order, and a task cancelled while it waits leaves the lock, semaphore or queue as
  CPython's does. A queue owns its items: `put` moves an item in, `get` moves it out, and the items left in a queue are
  dropped with its last handle. A `Queue[T]` is written with its item type, `q: asyncio.Queue[int] = asyncio.Queue()`,
  and takes no `None` item. `async with asyncio.timeout(seconds):` cancels the block at its deadline and raises
  `TimeoutError` from it, unless the task was cancelled from outside as well, as CPython's does; `asyncio.timeout(None)`
  waits without a limit, and the seconds are an `int` or `float`, never a variable that may be `None`.
  `Condition.wait_for`, `Barrier`, `PriorityQueue`, `LifoQueue`, `asyncio.timeout_at`, `Timeout.reschedule`,
  `asyncio.TaskGroup`, `asyncio.wait`, `asyncio.shield` and `asyncio.as_completed` are not supported.
- `await asyncio.open_connection(host, port, limit=...)` gives a `StreamReader` and a `StreamWriter`, and `await
  asyncio.start_server(handler, host, port, limit=..., backlog=..., reuse_address=..., reuse_port=...)` a `Server`.
  Readers, writers and servers are shared handles, as a `Queue` is: a task takes one as a parameter, and every holder reads
  and writes the same connection. A reader has `read`, `readline`, `readexactly`, `readuntil`, `at_eof` and
  `async for line in reader`; a writer `write`, `writelines(list)`, `drain`, `write_eof`, `close`, `is_closing`,
  `wait_closed`, `transport.abort()` and `get_extra_info("peername")` or `("sockname")`, which give a `tuple[str, int]`
  (CPython's tuple of an IPv6 address has four parts); a server `sockets`, `is_serving`, `serve_forever`, `close`,
  `wait_closed`, `close_clients` and `async with`. `IncompleteReadError`, `LimitOverrunError`, `ConnectionResetError` and the
  errors of connecting and binding carry CPython's messages. A reader stops reading its socket when it holds more than twice
  `limit`, and `drain` waits while more than 64 KiB are unsent. The handler is an `async def` function, a nested one, a
  method of an object a variable holds, as `chat.serve` or `self.serve`, or a lambda that calls one of these; each
  connection is a task, so the object is shared by the rule above. A connection is closed when its last
  holder is gone, where CPython leaves it open until the garbage collector finds it. `ssl`, `sock`, `family`,
  `start_serving` and Unix sockets are not supported.
- `import signal` gives the signals of this machine as `int`s, `signal.raise_signal`, and `signal.signal(sig, signal.SIG_IGN)`
  or `signal.SIG_DFL` written as a statement. A function as the handler is rejected, because it would run between any two
  statements. `loop = asyncio.get_running_loop()` (or `get_event_loop()`) has `add_signal_handler(sig, f, *args)`, which
  runs `f(*args)` between two steps of the event loop, `remove_signal_handler(sig)`, `create_task(f(x))`, `time()` and
  `is_running()`. The function owns what it reads, as any kept function value does. An exception it raises is printed as
  that of a task nobody awaited. A signal set with `signal.signal` before `asyncio.run` keeps that choice, SIGINT and
  SIGTERM included; removing a handler of those two gives the signal back to the event loop.
- `await asyncio.create_subprocess_exec(program, *args)` and `create_subprocess_shell(command)` take `stdin`, `stdout` and
  `stderr` (`asyncio.subprocess.PIPE`, `DEVNULL`, `STDOUT` or `None`), `limit`, `cwd` (a `str`), `env` and
  `start_new_session`, and give an `asyncio.subprocess.Process` with `pid`, `returncode`, `wait`, `communicate`, `send_signal`,
  `terminate`, `kill` and the streams `stdin`, `stdout` and `stderr`, each `None` where it is not a pipe. `communicate`
  gives `b""` for a stream that is not a pipe, where CPython gives `None`. A child still running when `asyncio.run` ends is
  killed and waited for, as CPython kills it when its transport is closed.
- `await asyncio.gather(*[f(x) for x in xs])` and `await asyncio.gather(*tasks)` of a `list[asyncio.Task[T]]` give a
  `list[T]` in the order of the tasks; `asyncio.gather(..., return_exceptions=True)` is rejected, because its list holds
  results and exceptions of no one type. `task.cancelled()` tells whether a task ended by cancellation. A coroutine of a
  method of a module value, `asyncio.create_task(manager.broadcast(x))`, may be passed to `create_task` and `gather`
  when `broadcast` only reads `self`, as the module value outlives its tasks. `asyncio.to_thread` is rejected: the
  thread pool of the runtime serves blocking system calls, and the allocator and the exception state that typethon code
  uses belong to the event loop's thread.
- A nested `async def` is lifted as a nested `def` is, its captured variables first. A coroutine that is awaited at once
  may read them by borrow. A nested async generator outlives the statement that made it, so it takes its captures owned:
  a `str` or other immutable value is copied, and one the function uses again is rejected with the fix to pass it as an
  `own[...]` parameter. A task takes no borrowed capture, as a task takes no borrowed argument, unless the variable is one the function shares with its tasks as above.
- A generator or async generator may leave out its return annotation: `Iterator[T]` or `AsyncIterator[T]` is taken
  from the first `yield`. A `yield None` or a bare `yield` is rejected, as such a generator yields nothing.
- An object a module holds, such as `manager = ConnectionManager()`, may be used across an `await`: `await
  manager.broadcast(x)` lends the whole object to the coroutine, whose `self` other tasks may change while it waits, as in
  CPython. What it holds is read again after each `await`, so an item, a slice or a view of one of its lists or dicts is
  not kept across one: `row = self.rows[0]` followed by an `await` and a use of `row` is a `borrow-conflict`, and so is a
  loop with an `await` over a list of objects or lists. A loop with an `await` over a list of numbers, strings,
  `WebSocket`s and the like reads each item when its turn comes, as CPython's list iterator does. A field that the
  program assigns again after its object was built is not lent across an `await`, because CPython's coroutine would go
  on with the old value.
- An `async def` that contains `yield` is an async generator, annotated `AsyncIterator[T]` or `AsyncGenerator[T, None]`
  (`from collections.abc import AsyncIterator`). It may `await` anywhere between its `yield`s. It is a frame on the
  heap, made where it is called and kept in a variable, because a started frame must not move, as a coroutine's
  does; `async for x in gen():` makes the variable itself and drops it after the loop. `async for` is written inside
  an `async def` and works over an async generator or an object of a class with `async def __anext__(self) -> T`
  that raises `StopAsyncIteration` at the end, and `def __aiter__(self) -> Self` that returns `self`. The variable an
  `async for` iterates is not assigned inside it unless the block then leaves the loop. `await
  anext(it)` takes the next item of the variable `it`, and `await it.aclose()` runs its `finally` blocks; `asend`
  and `athrow` are rejected, and a plain `for` over an async generator is an `invalid-loop` error. `async with
  aclosing(gen()) as g:` calls `aclose` on every way out. A generator that is dropped while it waits at a `yield`
  inside a `try` with cleanup is closed later, in a task of its own, two turns of the loop after the drop, as CPython
  does through `loop.call_soon_threadsafe(loop.create_task, agen.aclose())`; such a generator takes only owned or
  copied parameters, because the task outlives the caller. A generator without that cleanup is closed at the drop,
  because nothing it runs can be seen. `await` of an async generator that is cancelled raises `CancelledError` at
  the `await` where it waits, and the generator ends. `[x async for x in gen()]`, with `if` and `await` inside, is
  the first thing its assignment, `return` or statement evaluates, as in `len([x async for x in gen()])`, and makes a
  list, set or dict.
- A `def` inside a function is a nested function: it reads the variables of the functions around it when it is
  called, as CPython's closures do, and calls itself and the nested functions beside it. It compiles as a function
  of its own that takes those variables as extra read-only arguments, so a direct call costs what any call costs.
  A nested function that changes a variable of the function around it, with `nonlocal count; count += 1` or in place
  as `items.append(x)`, takes it as an `inout` argument, so each call changes the variable itself, through any number
  of levels; the variable must belong to an enclosing function and cannot be one of its parameters. A nested function
  that is stored, returned or passed on keeps the variable it changes inside its own value, which then owns it:
  the maker must not read or change the variable after the function value is made, and no other function may
  change it, or the program is rejected with `shared-reference`, because CPython's function would share the
  variable. A variable it reads must be assigned before the nested function is first
  called or passed, and a nested function whose name is also a variable, defined twice, or reading a variable
  that another one shadows where it is called is rejected.
- A local variable or parameter may have the name of a function of the module, a builtin or a library name, as
  `total = 0` beside `def total(...)`, and is then that variable in the whole function. A function that also calls the
  outer one by that name is rejected, because CPython raises `UnboundLocalError` there.
- `f: Callable[[int, str], bool]`, with `from collections.abc import Callable`, is a function value: a function of
  the module, a nested function, a lambda or a call of a function that returns one, and `f(1, "a")` calls it. A
  `Callable[...]` parameter lends the function to the call, as Rust passes a closure as `&dyn Fn`: the value is a
  pointer to a struct on the caller's stack that holds the call and the variables the function reads, so passing one
  allocates nothing, and it borrows those variables for the call, so the call cannot also change them through an
  `inout` argument. A function value takes each parameter by position and read-only, and cannot be a generator, a
  coroutine, or `async def` (an `Awaitable` function value is not supported yet). A bound method `obj.method`,
  `self.method`, a method of the class `Cls.method` (its object first), a static method, a class or enum
  (`{"circle": Circle}`), a builtin such as `len`, `int` or `str`, and a method of a builtin type such as `str.upper`
  are function values where a `Callable[...]` is expected, and in `key=` and `map(...)`: typethon writes the call
  they stand for as a lambda. A bound method on a local object lends it, as a method call does, and a bound
  method that is kept (a field, a list, a return value) owns the object it is bound to, which is moved into the
  function value; `self.method` of a borrowed `self` cannot be kept, as Rust's `&self` cannot outlive the method.
  `callable(x)` is decided when compiling: a function value or an object whose class has `__call__` is true, anything
  else false. `import inspect` and `__annotations__` are not supported.
- A `Callable[...]` anywhere else, as the type of a variable, a field, an item of a list or dict, a return value, an
  optional (`Callable[[int], int] | None`) or a module value, is an owned function value, as Rust's `Box<dyn Fn>`
  is. `OPS: dict[str, Callable[[int, int], int]] = {"+": add, "-": sub}`, `def adder(n: int) -> Callable[[int], int]`
  that returns a nested function or a lambda, a dataclass field `on_click: Callable[[str], str]` and
  `handlers[name](x)`, `self.on_click(x)` and `adder(1)(2)` all work. A lambda takes its parameter types from the
  `Callable[...]` it is assigned to, passed to or returned as, so `double = lambda n: n * 2` with no annotation is
  rejected, and a function name needs none: `g = add` is a `Callable[[int, int], int]`. The value holds the
  variables its function reads, each copied when its type is immutable (`int`, `str`, a tuple, another function
  value) or moved out of the variable when it is not (a list or an object, which then cannot be used again, as
  after any move), so a closure never shares a variable with its maker. A variable it reads must therefore never
  change after the function value is made, by the maker or by another function: a variable that is assigned again
  and read through the function value, in a loop (the `[lambda: i for i in ...]` trap, where CPython's functions all
  see the last `i`) or by a sibling `nonlocal`, is rejected, and so is a function value that reads a variable it
  cannot own. An owned function value is a counted block on the heap, so copying one (`g = f`, reading
  it from a dict or list) adds one to its count and no code runs twice; a function of the module that reads no
  variable needs no block at all. While its body borrows from a captured variable that it also changes, as a loop over it
  does, a call that can run the same function value again is rejected. An owned function value lends itself to a
  `Callable[...]` parameter. It cannot be
  printed (CPython prints an address), is compared by identity, and cannot be a dict key or cross to Python in an
  extension module yet.
- A `Callable[...]` parameter that the function stores, returns or captures, as in `self.handler = handler`,
  `handlers[name] = handler` or `lambda x: f(g(x))`, becomes an owned function value: typethon learns it from the body
  as it learns `inout` and `own`, and the callers then pass owned function values. `own[Callable[...]]` says it
  in the signature. A parameter of a generic function stays lent, and `inout[Callable[...]]` is rejected.
- A decorator written in the program, a top-level function whose last statement returns the function it defines
  (`return wrapper`), is applied at compile time: typethon copies the wrapper once for each function it decorates,
  with the wrapper's `*args: P.args, **kwargs: P.kwargs` written as the parameters of that function (annotations and
  defaults included, so FastAPI still reads `Depends` and `Query` from them), `func(*args, **kwargs)` as a direct
  call of the original, which stays under a hidden name, and `R` as its return type, so the decorated function is an
  ordinary function with the types of the original and no function value exists at run time. A `ParamSpec`, a
  `TypeVar`, `Concatenate` and `@functools.wraps(func)` need no support beyond that; `func.__name__` and
  `func.__doc__` are the strings of the function the wrapper stands for, which `wraps` passes on and a wrapper
  without it replaces by its own name, as CPython does. The forms: a decorator typed `Callable[P, R]`,
  `Callable[[int], int]`, `Callable[..., R]` or not typed at all; a decorator with arguments, `@retry(times=3)`,
  written as three functions, whose arguments are written in place when they are literals or names and are kept in a
  module variable, assigned where the decorator is applied, when they are anything else; a variable the decorator
  assigns before the wrapper, which a wrapper may rebind with `nonlocal` (one module variable for each decorated
  function, changed with `global`); stacked decorators, applied bottom first; methods (`self` is a parameter like any
  other); and `async def` wrappers that `await func(...)`. A wrapper may use `args` and `kwargs` only in `func(*args,
  **kwargs)`, may call `func` and read `func.__name__`, but cannot use `func` as a value. A decorator whose last
  statement is `return func`, written alone or with arguments (`@command("echo")`), registers the function: its
  calls and `NAME[key] = func` stores are written after the `def` and run once when the module loads, and `func`
  stands for the decorated function, so `HANDLERS.append(func)` and `COMMANDS[func.__name__] = func` work. It must
  be the outermost decorator, and a method cannot use one. A decorator above `@staticmethod` is the same as below
  it; one above `@property` or `@classmethod` is rejected, because CPython's wrapper cannot call those objects.
  A decorator that no function uses is not compiled, so its `ParamSpec` annotations cost nothing.
- `T = TypeVar("T")` at the top level is a type variable, and a top-level function whose parameters use one, or
  take a `Sequence[X]` or `Iterable[X]`, is generic: `def first(xs: list[T]) -> T`. typethon checks its body once
  with `T` standing for every type, so it may move, pass, return, store, compare with `==` and print a `T`, as mypy
  allows for an unbounded type variable, and then compiles one copy per set of argument types its calls pass, as Rust
  compiles a generic function, so a generic call costs what a plain call costs. Each call's arguments say what `T`
  is: two arguments that make `T` different types, a `T` that appears only in the return type, and a `None` that
  leaves `T` open are rejected. A `Callable[[T], V]` parameter takes a function, or a lambda whose return type
  becomes `V`. Moves follow each copy's types: `return xs[0]` copies an `int` or a `str` and is rejected for a list
  or an object, as the error inside that copy names the call it came from. A `Sequence[X]` parameter takes a list or
  a `tuple[X, ...]` and is read-only; an `Iterable[X]` parameter takes a list, set, tuple, dict (its keys) or `str`
  and is only looped over; a `Mapping[K, V]` parameter is a read-only `dict[K, V]`. A type variable bound to a class of
  the module, `S = TypeVar("S", bound=Shape)`, stands for that class or any subclass: the body reads the fields and
  calls the methods of `Shape` on an `S` and passes it where a `Shape` is taken, each call's copy calls the
  subclass's own methods, and an argument outside the class is rejected. A type variable takes no other bound,
  constraints or variance yet, a function that calls itself with a larger type, as `f([x])` from `f(x)`, is rejected
  because it would need endless copies, and an extension module does not export a generic function, which has no copy
  until the module calls it. A method whose parameters use a type variable of its own, or take a `Sequence[X]` or
  `Iterable[X]`, is generic in the same way: `def first(self, items: list[T]) -> T` in a plain class, or
  `def map(self, f: Callable[[T], U]) -> Box[U]` in `Box(Generic[T])`, where `T` is the class's and `U` the method's.
  A call of one on an object lent as its base is rejected, because each subclass compiles its own copies, and so is an
  `__init__` that takes a type variable, as each field has one type; an extension module leaves a generic method out
  of the class Python sees.
- `class Stack(Generic[T]):` is a generic class, a plain class or a `@dataclass` whose fields and methods use `T`.
  typethon checks it once with `T` standing for every type, as it checks a generic function, and compiles one copy
  per set of type arguments the program names, so `Stack[int]` and `Stack[str]` are two classes with their own
  struct and methods, as Rust monomorphizes `Vec<T>`. An annotation names the type arguments, `s: Stack[int]`, as
  does a call, `Stack[int]()`; a call without them takes them from the variable it fills, `s: Stack[int] = Stack()`,
  or from its arguments, `Box(3)` makes a `Box[int]`, and a call that says neither is rejected. A generic function
  takes a generic class, `def drain(s: inout[Stack[T]]) -> list[T]`, and binds `T` from the copy it gets. A pattern
  or `isinstance` test names the class without arguments and tests the copy the value holds. A dataclass copy prints
  as CPython prints it, `Box(value=3)`. A class extends a copy: `class IntStack(Stack[int])` is a plain class and
  `class NamedStack(Stack[T])` is generic in the type variables its base names, as in CPython, with no `Generic[...]`
  of its own. It inherits the base's fields and methods with the type arguments in place of the base's type variables
  and stands in for the copy it extends, so a `Stack[int]` parameter takes an `IntStack` and calls its overrides;
  each copy of a generic class also makes the copies of the generic subclasses that extend it, as a class with
  subclasses always dispatches, and `isinstance(s, NamedStack)` tests for the copy that extends the value's class.
  A bare `Stack` in an annotation or as a base, a type argument outside a bound, a generic class with another base,
  and a class that names itself with a larger type argument, as `Tree[list[T]]` in `Tree[T]`, are rejected, and an
  extension module does not take, return or export a copy yet.
- `match` takes literal patterns (`case 0:`, `case -1:`, `case "go":`), enum members (`case Color.RED:`), `None`,
  `True` and `False`, `_`, a capture (`case n:`), alternatives (`case 1 | 2:`), `as` (`case (0, y) as p:`), tuple
  patterns with one item per tuple item (`case (0, y):`), class patterns (`case Circle(r=0):`, `case Point(x, y):`)
  and guards (`case n if n > 0:`). A class pattern takes fields by name, or by position in a `@dataclass`, whose
  `__match_args__` lists its fields in order; a class with its own `__init__` takes names only, as CPython raises
  `TypeError` on positions it has no `__match_args__` for. On a value that may hold a subclass it tests the class
  as `isinstance` does and narrows the subject, so its fields read the subclass's; on a `T | None` it is false for
  `None`; a field it names must exist, where CPython would fail the match quietly. A builtin type's pattern takes
  at most one pattern for the whole value, as CPython's do: on a union `case int(n):` tests the tag and binds the
  `int`, `case str():` matches any `str`, and a literal such as `case 0:` matches only the `int` member. Before names are resolved
  the statement becomes an `if`/`elif` chain: each pattern a test of `==`, `is None` and the tuple items, each
  capture an assignment, so a capture moves, copies or borrows as `n = subject` would, and after `case None:` the
  subject is narrowed to `T` in the later cases. A subject that is not a variable, field or item, or one a guard
  could change through a call, is evaluated once into a hidden variable, as CPython evaluates it once. As in Rust,
  every value must reach a case: a missing enum member, subclass, union member, `None`, `True` or `False` is an error that names the value
  and offers a case that raises `NotImplementedError`, and a case that earlier unguarded cases cover is an error
  whose safe fix removes it, found by the usefulness algorithm of `rustc_pattern_analysis`. So the last case runs
  without a test, and a function whose cases all return needs no `return` after the `match`. A class with
  subclasses counts as one case per class, itself included, since its own objects exist too, and a union one case
  per member. The last case sees the subject narrowed to the members no earlier case covers in full, so after
  `case Color.RED:` and `case Color.GREEN:` on `Color | str`, `case str(name):` binds a `str`. Mapping and starred
  patterns, `|` alternatives that bind names, a pattern that tests a subclass or a union member of a tuple item,
  and a subclass pattern on a union that holds its base are not supported yet. On an `Any`, `case None:`,
  `case dict():`, `case list():`, `case str(s):`, `case int(n):`, `case float(x):`, `case bool(b):` and a `str`, `int` or
  `float` literal match as in CPython and narrow as `isinstance` does, so `case bool(b):` goes before `case int(n):`; a
  sequence pattern, `case True:` and `case False:` on an `Any` are not supported yet.
- `assert c` and `assert c, message` panic with the message, or with the failed condition as Rust's `assert!` does.
- `raise E`, `raise E()` and `raise E(message)` raise the exception; uncaught, it panics with the message, or with
  the exception's name when there is none. `E` is `Exception`, `ArithmeticError` (`ZeroDivisionError`,
  `OverflowError`), `LookupError` (`IndexError`, `KeyError`), `ValueError`, `TypeError`, `AssertionError`, `AttributeError`,
  `RuntimeError` (`NotImplementedError`, `RecursionError`), `MemoryError`, `UnicodeError` (`UnicodeDecodeError`,
  `UnicodeEncodeError`, under `ValueError`, raised by `encode` and `decode`), `OSError` (`FileNotFoundError`,
  `TimeoutError`, `ProcessLookupError`, `ConnectionError` with `BrokenPipeError`, `ConnectionResetError`,
  `ConnectionRefusedError` and `ConnectionAbortedError`, and the others `open` raises), or a class of the module such as
  `class ParseError(ValueError): pass`, which names one base exception defined above it. An exception class may have an
  `__init__`, fields and methods: `except ParseError as e` then reads `e.line` and calls its methods, a function takes and
  returns such an exception as any object, `raise make_error()` raises it, and `str(e)` is what CPython keeps in `args`:
  the argument of `super().__init__(...)`, else what the class was called with by position. A `__str__` or `__repr__` of
  the class runs where the text is read, not at the `raise`, and `print(e)`, `str(e)`, `repr(e)` and an f-string in
  `except AppError as e` show the class that was raised, which may be a subclass; `e` passed on as an `AppError` shows
  as `AppError`. In an extension module such a
  class stays inside the module. A builtin exception type, `ValueError` or `Exception`, or a class of the module
  that adds no fields, written in an annotation means one value type, `Exception`, whatever class it names: an
  exception is a value that holds its class, its message, its notes and its causes, and each store, argument or
  `return` of it moves or copies that value, so a program may keep it in a variable, a field, a list or an
  `Exception | None`, return it, pass it on `own`, and raise it again later with `raise e`. `ValueError("x")`,
  `KeyError(1)` and `Exception()` make one without raising it, with at most one argument, a `str` message or, for a
  `KeyError`, an `int`, `str` or `bool` key. An exception object of a class of the module that has fields stays that
  class as long as it is held as its own class; where an `Exception` is wanted it is converted to the value, which keeps its
  class and message but is not read back as that class, so catch it with `except ParseError as e` to read its fields.
  Storing or returning a variable that holds such an object as an `Exception` moves it, as storing any object does, and a
  caught one stays readable in its handler. An object with a `__del__`, its own or in a field, is shared by every
  exception value made from it, so `__del__` runs once, when the last of them goes, and a handler cannot change its
  fields; passing a variable that holds one where an `Exception` is only read makes a copy, which runs it as well.
  `copy.deepcopy` makes an object of its own, whose `__del__` runs too. CPython keeps a raised exception alive through
  its traceback and the `__context__` of later ones, so there its `__del__` may run later, and in another order, than in
  typethon, which runs it as soon as the last value made from the exception goes. `isinstance(e, KeyError)` tests the class of the value
  through CPython's hierarchy and does not narrow it, `type(e).__name__` is the class raised, `repr(e)` is CPython's
  (`KeyError('a')`), and `e.args` is a `tuple[str, ...]` that holds the message, or the key of a `KeyError` that is a
  `str`; an exception whose arguments are not one text, which are a `KeyError` of an `int`, `bool` or tuple, an
  `OSError` other than `TimeoutError`, a `UnicodeError` or an object with fields, has no `e.args` here: it is a compile
  error where the class is known, as in `except FileNotFoundError as e`, and raises `NotImplementedError` where it is not,
  as in `except Exception as e`, instead of giving a tuple CPython would not.
  An `OSError` and its subclasses also have `errno` (an `int | None`), `strerror` and `filename` (each a
  `str | None`), which are `None` where the program raised the error with a text of its own. A caught `SystemExit` has
  `code`, an `int | str | None`.
  Two exceptions are never compared with `==` or `is`, as CPython compares them by identity and a copy has none,
  and neither are two lists, tuples, dicts or dataclass objects that hold exceptions.
  An exception handler of a web app for a builtin exception (`@app.exception_handler(ValueError)`) takes it this way. The
  message is a `str` the raise reads without taking it; a `KeyError`, or a class built on it, holds the missing
  key instead, an `int`, `str` or `bool`. A `raise` ends its path as `return` does, and `if x is None: raise ...`
  narrows `x` after it. `raise E(...) from err` takes any exception value, or `None`: the new exception keeps a copy of `err` as its
  `__cause__`, read as `e.__cause__`, an `Exception | None`, and `raise ... from None` sets `__suppress_context__`.
  An exception raised in a handler, or in a `finally` that runs while one unwinds, has the exception it was handling
  as its `__context__`, in a program that reads `__context__` or `__suppress_context__`, which is where the
  compiler tracks the handled exceptions; elsewhere nothing is kept. Each exception is a value, so a `__cause__` and a
  `__context__` read are copies, and a cause that was copied before it grew a note does not show it. An exception
  that nothing catches ends the process with its own message alone, without the chain of causes and contexts that
  CPython's traceback shows, as a panic message differs from a traceback in any case. `e.add_note(text)` adds a
  note to the exception of an `except ... as e` handler, `e.__notes__` reads them as a `list[str]` and raises
  `AttributeError` before the first note, as CPython does; `add_note` is rejected where `e` is stored or passed on in
  the same handler, because CPython shares one exception where typethon holds copies, and where the handler assigns or
  deletes `e`. A handler that assigns `e` leaves the exception it handles as it was, so a bare `raise` raises that one;
  `raise e` of an exception with fields is rejected there. `traceback` has no frames to
  show, so `import traceback` is rejected with the reason, as is `traceback.format_exc()`; write
  `f"{type(e).__name__}: {e}"` for the line it ends with. `ExceptionGroup` and `except*` are not supported, and
  an extension module drops `__cause__`, `__context__` and notes when it raises an exception to Python.
- `import os`, `sys`, `time`, `random` and `logging` give these names, and no others; any other name is rejected
  with `unresolved-import`, and a name used without its import with `missing-import`. A variable, parameter, class or
  function cannot have the name of a module the file imports. `os.getenv(k)` and `os.environ.get(k)` give
  `str | None`, and with a default a `str`; `os.environ[k]` raises `KeyError` as CPython does, `k in os.environ` tests
  it, and `os.environ` cannot be changed or used whole. A module-level `X = os.getenv("X")` is a module value,
  worked out when the program starts, and read-only like any other. `os.getpid()`, `os.kill(pid, sig)`,
  `os.killpg(group, sig)`, `os.getcwd()`,
  `os.listdir(path=".")`, `os.makedirs(name, mode=511, exist_ok=False)` and `os.remove(path)` raise `OSError` and
  its subclasses with CPython's message, as `open` does, and so do `os.rename(src, dst)`, `os.replace(src, dst)`,
  `os.symlink(src, dst)` and `os.readlink(path)`. `os.stat(path, follow_symlinks=True)` and `os.lstat(path)` give an
  object with `st_mode`, `st_ino`, `st_dev`, `st_nlink`, `st_uid`, `st_gid`, `st_size`, `st_atime`, `st_mtime`,
  `st_ctime` and the three `..._ns`. `os.walk(top, topdown=True, followlinks=False)` and `os.scandir(path=".")` are
  called where their items are read: in a `for`, a comprehension, `sorted` or `list`, and `os.scandir` also in a `with`
  whose name is read once. A `for` over `os.walk` names the three parts, `dirs[:] = ...` or `dirs.remove(x)` in its body
  prunes the walk as in CPython, `dirs = ...` there is rejected, because it prunes nothing in CPython, and so is
  `onerror=`. An entry of `os.scandir` has `name`, `path`, `is_dir`, `is_file`, `is_symlink` and `stat`, and each
  asks the file system again, where CPython keeps the first answer. `os.mkdir(path, mode=511)`, `os.rmdir`, `os.unlink`
  and `os.chmod` are there too. `os.path` has `join` (any number of parts), `exists`, `lexists`, `isfile`, `isdir`,
  `islink`, `isabs`, `basename`, `dirname`, `split`, `splitext`, `getsize`, `getmtime`, `getatime`, `getctime`,
  `samefile`, `normpath`, `abspath`, `realpath` (without `strict=`), `relpath`, `commonpath` of a `list[str]` and
  `expanduser`. `import os.path`, `from os import path` and `from os import getenv` read the same names. `os.sep` and
  `os.name` are the texts they are on this machine. `sys.exit()`, `sys.exit(3)` and `sys.exit("message")` raise `SystemExit`, which `except Exception` does not
  catch; uncaught, it ends the process with that status, or with 1 and the message on stderr. `raise SystemExit(3)`
  does the same. `os._exit(status)` ends the process at once, without cleanup or the output still buffered, and
  `os.abort()` ends it with `SIGABRT`. None of these returns, so the path of the caller ends there.
  `sys.argv` is a new list of the arguments each time it is read, so changing it changes nothing and is rejected, and it is rejected in an
  extension module. `sys.maxsize` and `sys.platform` are constants. `time.time`, `time.perf_counter`,
  `time.monotonic` and their `_ns` forms read the clock, `time.sleep(seconds)` blocks the thread, and
  `time.strftime(format)` formats the local time now. `random` is CPython's Mersenne Twister: `seed`, `random`,
  `getrandbits`, `randbytes`, `randrange`, `randint`, `uniform`, `gauss`, `normalvariate`, `expovariate`, `triangular`,
  `gammavariate`, `betavariate`, `shuffle`, `choice`, `choices` (with `weights` and `k`) and `sample` give the numbers
  CPython gives after the same `seed(int)`, with its `ValueError` and `IndexError` messages of the Python it was built
  with. `choice(xs)`, `sample(xs, k)` and `choices(xs, ...)` of a variable or attribute path are the items `xs[i]` at
  the positions CPython picks, so an object of a class is lent or copied by the rules of an index, and `choice` also
  takes a `str`; of any other expression they take a list of items that are not shared. `choices` with `cum_weights`
  is not supported. `random.Random(seed)` is a generator of its own that a variable, a field or a parameter holds;
  `random.SystemRandom` is rejected in favour of `secrets`. `logging` supports
  `logger = logging.getLogger("name")` at module level or in a call, and `__name__` in a program that is run, where it
  is `"__main__"`; `logging.basicConfig(level=..., format=..., stream=sys.stdout)` with a `format` written out from
  `%(asctime)s`, `%(levelname)s`, `%(levelno)d`, `%(name)s`, `%(message)s`, `%(process)d`, `%(processName)s` and
  `%(threadName)s`; `debug`, `info`, `warning`, `error`, `critical`, `exception` and `log` on a logger and on `logging`
  itself, whose message is a `str`, or a text written out followed by the values it formats; `setLevel` and
  `isEnabledFor`. A logger writes to stderr unless `basicConfig` names `sys.stdout`, and filters by its own level or
  its parent's by dotted name as CPython does; a warning or worse from a logger that nothing configured is written
  bare to stderr, as CPython's last-resort handler does. `exception` writes the message without the traceback, as typethon keeps no frames, so a
  program that logs to stdout is rejected where it uses `exception` or `exc_info=True`. Handlers, filters, `extra` and
  `Logger` objects are not supported.
- `type(x).__name__` is a `str`: the name of `x`'s class as CPython gives it (`int`, `str`, `list`, `dict`, `tuple`,
  `NoneType`, `function`, an enum, class or generic class without its arguments). For an object of a class with
  subclasses it is the name of the class the object holds, for a union or optional the name of the member held, and for
  a caught exception the name of the raised class, including classes of the module. `x` is still evaluated. `type(x) is T`
  and `type(x) is not T` test an `Any`; `type(x)` anywhere else is rejected in favour of `isinstance` or `type(x).__name__`.
- `name := value` inside `if`, `elif`, `while`, comprehension conditions, `and`/`or` and call arguments assigns
  `name` as `name = value` does, and the expression is then the variable: it follows the ownership rules of reading
  the name there, so `(m := d.get(k)) is not None` narrows `m` in the body. The variable belongs to the function, also
  when assigned inside a comprehension. A variable assigned on one side of `and` or `or` only is possibly unassigned
  after it, so `if a and (n := f()) > 0: print(n)` is rejected as unassigned, because a condition is evaluated into one
  value before it is tested. `:=` inside a lambda is rejected.
- `try` with `except E:`, `except (A, B):`, `except E as e:` and `else:` catches an exception by class through
  CPython's hierarchy, including the `IndexError`, `KeyError`, `ZeroDivisionError` and others that operations
  raise; the first handler that matches runs, and an exception no handler matches keeps unwinding. `e` holds the
  caught exception for `print(e)`, `str(e)`, `repr(e)`, `f"{e}"`, `raise e` and every use of an exception value described
  above, and exists only inside its handler, as CPython
  deletes the name when the handler ends: a variable `e` of the function is a different variable, which leaving the
  handler deletes, whether it ends, raises, breaks, continues or returns, so it can be assigned again after the handler
  but not read before that. A bare `raise` inside a handler re-raises the exception it handles. A
  variable assigned inside `try` may be unassigned in a handler, so reading it after the `try` needs an assignment on
  every path. `finally:` runs on every way out: the end of the block, `return`, `break`, `continue` and an
  exception, which then keeps unwinding; a `return`, `break` or `continue` that leaves the `finally` itself is rejected,
  because it drops the exception, as Python 3.14 warns. A bare `except:` is rejected as PEP 8 advises, in favour of `except Exception:`. A panic that
  ends the process, such as running out of stack in an executable, is not an exception and cannot be caught. A list,
  dict or string whose growth, repetition or padding needs memory the system refuses raises `MemoryError`, as in
  CPython, and so does a repeat count or width too large to allocate, as in `[0] * 2**62`. A refusal anywhere else, such as
  for a set, an object, a copy or a text being formatted, ends the process with `panic: out of memory`, as Rust's
  allocator aborts.
- A module-level `NAME = value` or `NAME: T = value` built from literals, operators, tuples, `frozenset` of them and
  earlier constants is a constant; every use reads that value, as Rust's `const` does. Any other module-level assignment, such as a list,
  dict or set, a comprehension, an object (`CONFIG = Config("x")`) or a call (`BY_ID = {p.id: p for p in ITEMS}`), is a
  module value: it is built once, before `main()` runs, in the order the module lists it, as CPython builds it on
  import, and it is dropped when the program ends. Every function, method, generator, nested function and lambda reaches
  it by name, and a function may change it: `db[key] = item`, `COUNTS[0] += 1`, `LOG.append(line)`. The compiler works
  out which module values each function reads and changes, through every call it makes, the `__del__` of each object it
  drops and the `__str__` or `__repr__` of each object it formats, and rejects a call that changes
  one while the caller still borrows from it, as `for item in db.values(): remove(item.id)`, and a borrow held across an
  `await` or a `yield` of a value some function changes, where another task could change it. `XS[f()]` and
  `d.get(f())` are rejected when `f` gives that list or dict another value, because CPython reads the name first, and
  so is `obj[f()] = v` when `f` gives `obj` another value. A key may change the object that holds the container in any
  other way: `self.xs[self.tick()] = v` and `self.rows[self.tick()].n += 1` work, as the list or dict is found again
  after the key. An item on the way to the key, as `self.grid[0][self.tick()] = v` holds, could go away while `tick`
  runs, so there the key goes in a variable first: `key = self.tick()`. A function value counts as the function it carries: `s += run(f)` is
  rejected when `f` gives `s` another value, and clearing a list of function values runs the `__del__` of what they
  captured. So no borrow is checked
  while the program runs, where Rust's `RefCell` would. In an extension module a module value is read-only, because
  Python code could run in the middle of a call: changing one there is a `readonly-global` error, and a function that
  needs to change it takes it as a parameter or keeps it in an object. Moving a module value into another value is a
  `readonly-global` error everywhere; `str`, `int`, `float`, `bool`, enums and tuples of them are copied instead. An
  initializer sees only what CPython has defined above it, including what the functions and
  classes it calls read, and an initializer that raises ends the program as an uncaught exception does. A function that it
  only stores as an item of a dict, list or tuple, as in `COMMANDS = {"get": get}`, is not called there, so its body may
  use names defined below until another initializer reads that value. A default value may be a member of an enum defined
  above it (`kind: Kind = Kind.NULL`), alone or in a tuple, and so may a constant of a class. A default value
  may name a module value as a whole (`def f(xs: list[int] = PRIMES)`); the call that omits the argument reads the value.
  A default of an exported function, a field default and an annotation that names a module value are not supported yet.
  Other statements at the top level, `if`, `for`, `while`, `with`, `try`, `match`, a call, `assert`, `raise`, `del`,
  an augmented assignment and `xs[k] = v` or `obj.f = v`, run when the module loads, in the order of the file and
  together with the module values, so `for p in PRIMES: SEEN[p] = True` fills a value built above it. A name assigned
  only inside one is a local of that code, not a module value. `global NAME` in a function or method rebinds a module
  value: `NAME = v` and `NAME += v` drop the old value and take the new one, and `NAME` is then never a constant.
  The name must be assigned at the top level and may be changed only by `NAME = v` or `NAME += v` in a function that
  declares it; a nested function or lambda cannot read it, and an extension module rejects the write as
  `readonly-global`. A tuple or chained assignment at the top level names no module value and is rejected.
- `with` takes a manager and runs the body between its entry and its exit, as Rust runs `Drop` on every way out of a
  scope: the exit runs when the body ends, and on `return`, `break`, `continue` and an exception, which keeps
  unwinding after the exit has run. The manager is a call of a class of the program with `__enter__` and `__exit__`, or of a
  function annotated to return one, a call of `open(...)`, a call of a `@contextmanager` function
  (`from contextlib import contextmanager`), or a class or function of the standard library this page names for `with`; a
  variable or any other expression is rejected, because the exit has to be known when the program is compiled, except `with conn:` of
  `import sqlite3` programs, which is `sqlite3`'s own. `as` takes one name,
  and several managers in one `with` nest left to right and exit right to left. A class whose `__enter__` is
  annotated `-> Self` and ends in `return self` makes the name after `as` the object itself, so `self: inout[Self]`
  there changes the object the body reads; any other `__enter__` gives its result to the name. `__exit__` takes
  `self` and the three arguments CPython passes, annotated as `object`, and may use them only as `exc_type is None` or
  `exc_type is not None`, which tells whether the body raised; it returns `None` or `False`, because typethon cannot
  type the exception CPython passes, and a `return True` that would swallow the exception is rejected. A
  `@contextmanager` function yields once, as a statement: its code before the `yield` is the entry, `yield x` gives
  `x` to `as`, and a bare `yield` with `-> Iterator[None]` gives none; code after the `yield` is the exit, and a
  `try` with `except` around the `yield` sees an exception of the body and swallows it by not re-raising, as
  CPython does. A `@contextmanager` function is only entered by a `with`; a call anywhere else is rejected. The
  generator that yields a second time raises `RuntimeError`, after the body ends or after it handled an exception of the
  body, with CPython's messages. `async with` follows the same rules with
  `__aenter__`, `__aexit__` and `await`, and needs `async def`. An `@asynccontextmanager` function
  (`from contextlib import asynccontextmanager`) is an `async def` with plain parameters that yields once, as a
  statement, and does not `return`; it is written into the `async with` that enters it, so its code runs as part of
  the caller, and the name after `as` is the local it yields. `async with aclosing(gen()) as g:` closes `g` with
  `aclose`. A name stored by `with ... as f` is not assigned inside the body.
- `open(path, mode="r", encoding="utf-8")` gives a text file: `mode` is a string literal `r`, `w`, `a` or `x` (with
  an optional `t`), and a mode with `+`, or a `buffering` argument, is rejected. `errors` is the literal `"strict"`,
  `"ignore"` or `"replace"` and says what a read does with bytes that are not UTF-8; `"surrogateescape"` is rejected,
  because a `str` holds Unicode text only, so read the bytes with `rb`. Rejected too is a `newline` other than `""` and `"\n"`, which read the text as it is, without turning `\r\n` and `\r` into `\n`
  (writing is the same either way on POSIX). A file is a value that stays in the variable `open` or `with ... as` stored it in, as
  Rust's `File` does: it cannot be passed, returned, stored in a field or a list, or copied, and its methods are
  called on that variable. It closes where the variable's owner drops, as a `File` does, and `f.close()` closes it
  at once; any later `read` or `write` raises `ValueError: I/O operation on closed file.`. The methods are `read()`,
  `readline()`, `readlines()`, `write(s)` (which gives the number of characters), `close()` and `flush()`, and `for line in f`
  gives each line with its newline. `print(..., file=f)` takes literal `sep` and `end`, and `f.writelines(xs)` is a
  statement. `print(..., flush=now)`, with or without `file=`, calls `flush()` after the text when `now` is true; `now`
  is a constant, a variable, a field or a comparison of them. A mode with `b` (`rb`, `wb`, `ab`, `xb`) gives a binary file, which holds `bytes` and takes no `encoding`
  or `newline`: `read()`, `read(n)`, `readline()` (up to `b"\n"`), `readlines()`, `write(b)` (which gives the number of
  bytes), `close()`, `flush()` and `for line in f` or `yield from f` give the bytes as they are on disk, and a closed
  file raises CPython's `read of closed file`, `readline of closed file` and `write to closed file`. Both kinds have
  `seek(offset)`, `seek(offset, whence)`, `tell()`, `truncate()` and `truncate(size)` with CPython's limits: a text file
  seeks only to a position `tell` gave, to `0` or to the end, and `tell` inside `for line in f` of a text file raises
  `OSError`. An `OSError` CPython does not raise stops `tell` in a text file that holds `\r` or was opened with
  `errors`, and a `seek` away from the end of a file opened with `a`. Text is UTF-8, read with universal newlines (`\r\n` and `\r` become `\n`), and bytes that are not UTF-8
  raise `UnicodeDecodeError`, unless `errors` says otherwise, with CPython's message at the first `read`, `readline` or `readlines`; CPython decodes
  in blocks of 8192 bytes, so for a file larger than that its position counts from the block, and the lines before
  the block can be read first, which this does not do. A path that cannot be opened raises `FileNotFoundError`,
  `FileExistsError`, `PermissionError`, `IsADirectoryError`, `NotADirectoryError` or `OSError`, all of them
  `OSError`, with CPython's message, as in `[Errno 2] No such file or directory: 'data.txt'`. Reading a file opened
  only for writing, or the reverse, raises `OSError` where CPython raises `io.UnsupportedOperation`, which is an
  `OSError` too. `sys.stdout.write(s)` writes where `print` does, in order with it, and `sys.stderr.write(s)` writes
  at once; `sys.stdin` has `read`, `readline`, `readlines` and iteration, and `input(prompt)` writes the prompt, flushes
  and reads one line without its newline or raises `EOFError`. `sys.stdin` and `input` read the process's own stdin, so
  they are rejected in an extension module, where Python owns it, as is `sys.stderr`. `sys.stdin.buffer`,
  `sys.stdout.buffer` and `sys.stderr.buffer` are the binary files of the same streams, in a program only. A file name may be a
  `pathlib.Path`, and `p.open(...)` is `open(p, ...)`.
- `from pathlib import Path` gives a `Path`, a type of its own that holds the normalized text of a POSIX path, as a
  `NewType` over `str` does: it is copied like a `str`, compares and hashes as its text, and is accepted where a `str`
  is expected, but a `str` is not accepted where a `Path` is (`Path(text)`) and a `Path` is never equal to a `str`,
  as in CPython. `Path(a, b)`, `p / "x"` and `p.joinpath(...)` join as CPython does, and an absolute part starts the
  path again; `//` at the start is kept and other repeated `/` and `.` parts are dropped. Properties are `name`,
  `stem`, `suffix`, `suffixes`, `parent`, `parents` (a `list[Path]`), `parts` (a `tuple[str, ...]`), `anchor`, `drive`
  and `root`. Methods are `exists`, `is_file`, `is_dir`, `is_symlink`, `is_absolute`, `samefile`, `stat`, `lstat`, `read_text`,
  `write_text`, `read_bytes`, `write_bytes`, `mkdir(mode, parents, exist_ok)`, `rmdir`, `unlink(missing_ok)`, `touch`,
  `chmod`, `symlink_to`, `readlink`, `rename`, `replace`, `iterdir`, `glob` and `rglob` (`*`, `?`, `[seq]` and `**`,
  each path once, with the order the directory gives), `resolve(strict)` (links and `..` are followed one part at a
  time, also below a folder that does not exist), `absolute`, `expanduser`, `with_name`, `with_stem`,
  `with_suffix`, `relative_to`, `is_relative_to`, `match`, `as_posix`, and `Path.cwd()` and `Path.home()`. `iterdir`,
  `glob` and `rglob` give a `list[Path]` made when they are called, not an iterator. A `Path` has no `stat`, `owner`
  or `walk`, and `repr(path)` and a `Path` inside a printed list, tuple or dict are rejected, because CPython shows
  `PosixPath('...')`; print `str(path)`. `sorted` orders paths by their text, where CPython orders them by parts.
  `encoding` may be `"utf-8"` only, `read_text` and `write_text` take `errors` and `newline` as well, and the errors
  are `OSError`s with CPython's messages. `relative_to` words its
  error as CPython 3.12 and later do.
- `import csv` gives `reader`, `writer`, `DictReader` and `DictWriter` over a file that `open(...)` made in the same
  function, or `sys.stdin` and `sys.stdout`, with the options `delimiter`, `quotechar`, `quoting` (`QUOTE_MINIMAL`,
  `QUOTE_ALL` and `QUOTE_NONE`), `doublequote`, `skipinitialspace` and, for a writer, `lineterminator`, and with
  `Error`. The options are keywords. `csv.reader(f)` reads `f.readlines()`; a list of lines is accepted too, and a
  `DictReader` has `fieldnames`, takes `fieldnames` and `restval`, and raises `csv.Error` where CPython would put the
  extra values under the key `None` or `None` for a missing one. A writer variable is used as `w.writerow(row)`,
  `w.writerows(rows)` and, for a `DictWriter`, `w.writeheader()`, each of which becomes a `write` of the formatted text:
  a row is a `list` or a literal list or tuple whose items are `str`, `int`, `float` or `bool`, and a dict row has one
  value type; a writer used any other way is rejected. `QUOTE_NONNUMERIC`, `escapechar`, `dialect` and `strict` are
  not supported, and `newline=""` is how CPython asks the file to leave `\r\n` alone. A reader kept in a variable has
  `line_num`, which `for row in reader:` keeps up to date, also when it raises `csv.Error`; a row over several lines
  counts each. `csv.reader(io.StringIO(text))` reads a text in place, while a writer needs its buffer in a variable.
- `import io` gives `StringIO` and `BytesIO`: `write`, `writelines`, `read`, `readline`, `readlines`, `getvalue`,
  `seek`, `tell`, `truncate`, `close`, `closed`, iteration and `with`, with CPython's messages for a closed buffer or
  a bad `seek`. `StringIO(newline=...)` other than `"\n"` is not supported. A parameter typed `io.StringIO` or
  `TextIO` takes one, and `csv.reader`, `csv.writer`, `DictReader` and `DictWriter` work over such a parameter as over a
  file. `print(x, file=buf)` writes to a buffer.
- `contextlib.suppress(E, ...)`, `nullcontext(value)`, `closing(x)` and `redirect_stdout(buf)` are `with` items that
  the compiler writes as the `try` they mean, so they take no object of their own and cannot be kept in a variable or
  passed on. `redirect_stdout` takes an `io.StringIO` and writes what the body printed to it when the body ends, and
  `redirect_stderr` is rejected.
- `import struct` gives `pack`, `unpack`, `unpack_from`, `iter_unpack`, `calcsize`, `Struct` and `error` when the
  format is a text written out or a module constant, so `unpack` has the tuple type the format gives. Native size and
  alignment (`@` and no prefix) are the compiling machine's. The formats `e` and `p` are rejected, a `pack` with the
  wrong number of values is a compile error, and an unsigned 64-bit value above 2**63 - 1 raises `OverflowError` where
  CPython returns it.
- `import glob` gives `glob` and `iglob` (both give a `list[str]`, in the order the directory lists them, as CPython
  does), `escape` and `has_magic`; `import fnmatch` gives `fnmatch`, `fnmatchcase` and `filter`; `import getpass`
  gives `getuser`; `import platform` gives `system`, `node`, `release`, `version`, `machine`, `python_version` (the
  version of the Python that compiled the program) and `python_implementation`.
- `import zlib` gives `compress`, `decompress`, `crc32`, `adler32`, `error` and the level constants, and
  `import gzip` gives `compress`, `decompress` and `BadGzipFile`, over the system zlib; damaged data
  raises `zlib.error` or `BadGzipFile` as in CPython. `gzip.compress` writes
  `mtime=0` where CPython writes the current time, so its output does not change from run to run.
- `import subprocess` gives `run`, `call`, `check_call`, `check_output`, `getoutput`, `getstatusoutput`, `PIPE`,
  `STDOUT`, `DEVNULL`, `CompletedProcess`, `CalledProcessError`, `TimeoutExpired` and `SubprocessError`, with the
  keywords `stdin`, `input`, `stdout`, `stderr`, `capture_output`, `shell`, `cwd` (a `str`), `timeout`, `check`, `env`
  and `text` or `universal_newlines` written as `True` or `False`, which picks the type of `stdout`: `bytes` without it
  and `str` (UTF-8, newlines translated) with it, so `CompletedProcess[str]` and `CompletedProcess[bytes]` are
  different types. `args` is a `list[str]` or a `str`, which is the program with `shell=False` and the command with
  `shell=True`. The child is started with `fork` and `execve` over `PATH`, both pipes are read while the input is
  written, so a large input and output do not stall, and a program that does not exist raises `FileNotFoundError`
  with CPython's text. `stdout` and `stderr` of a result that did not capture them are empty, not `None`; `cmd`
  and `args` are a `list[str]` (a shell command is a list of one); `output` and `stderr` of a `CalledProcessError` or
  `TimeoutExpired` are `str` (decoded with replacement). `Popen`, `encoding`, `errors`, a file as `stdout`, `bufsize`
  and `preexec_fn` are not supported.
- `import tomllib` gives `loads(text)`, which reads a TOML 1.0 document into a `dict[str, Any]` (assign it to a typed
  variable, or index it and convert as for `json.loads`). Strings, integers, floats, booleans, arrays, tables, inline
  tables and arrays of tables follow CPython's `tomllib`, with its checks (a key defined twice, a table redefined, an
  inline table extended) and `TOMLDecodeError` with the message and `(at line L, column C)` it gives. A date, time or
  date-time has no `Any` form, so it is held as the text `str()` of the CPython object gives (`1979-05-27 07:32:00+00:00`),
  where CPython gives a `datetime`. An integer must fit in 64 bits, and a float that is `inf` or `nan` raises
  `TOMLDecodeError`, because `Any` holds neither. `parse_float=` is not supported. `load(f)` reads
  a file opened with `open(path, "rb")`; a file opened as text is rejected, where CPython raises `TypeError`.
- `import configparser` gives `ConfigParser`, `RawConfigParser`, `DEFAULTSECT`, the exception classes and `SectionProxy`.
  A parser takes `defaults`, `strict`, `empty_lines_in_values`, `default_section` and `inline_comment_prefixes`; reads
  with `read(filenames)` (a name or a list; a file that cannot be opened is skipped as in CPython, and the result lists
  the files read), `read_string` and `read_dict`; and has `sections`, `has_section`, `has_option`, `options`, `items`,
  `get`, `getint`, `getfloat`, `getboolean` (each with `raw=`, `vars=` and `fallback=`), `set`, `add_section`,
  `remove_option`, `remove_section`, `defaults`, `cfg["name"]` (a `SectionProxy` with `[]`, `in`, `get`, `getint`,
  `getfloat`, `getboolean`, `keys`, `values`, `items`), `cfg["name"] = {...}`, `del cfg["name"]` and
  `cfg.write(f, space_around_delimiters=...)` where `f` is a file `open(..., "w")` made or `sys.stdout`. Values are
  always `str`; `ConfigParser` expands `%(name)s` and `%%` as `BasicInterpolation` does, with CPython's errors, and
  nothing with `interpolation=None`.
  Where it differs: a `SectionProxy` is a copy made when it is taken, so `cfg["a"]["x"] = "1"` is rejected (use
  `cfg.set`); `get` takes a `str` fallback, `getint` an `int` and `getfloat` a `float`, so `fallback=None` is rejected,
  and `getboolean` treats `fallback=None` as no fallback. `allow_no_value`, `delimiters`, `comment_prefixes`,
  `converters`, `ExtendedInterpolation` or any other `interpolation=`, `read_file` and a custom `optionxform`
  are not supported.
- `import tempfile` gives `gettempdir()`, `gettempprefix()`, `mkdtemp(suffix, prefix, dir)` and
  `TemporaryDirectory(suffix, prefix, dir, ignore_cleanup_errors)`, which is entered by `with ... as name`, gives the
  directory's text, and removes it and what it holds when the `with` ends, and has `.name` and `cleanup()`.
  `import shutil` gives `copyfile`, `copymode`, `copystat` (with times to the second), `copy`, `copy2`,
  `copytree(src, dst, dirs_exist_ok)`, `rmtree(path, ignore_errors)`, `move`, `which`, `Error` and `SameFileError`;
  `copytree` makes the missing parents of `dst`, follows symbolic links and takes no `ignore`, and `move` of a folder
  into itself raises `Error`; `move` of a folder to itself gives `dst`, where CPython gives `None`.
  These modules are POSIX only.
- `import urllib.parse` (or `from urllib.parse import ...`) gives `urlparse`, `urlsplit`, `urlunparse`, `urlunsplit`,
  `urljoin`, `urldefrag`, `urlencode`, `quote`, `quote_plus`, `quote_from_bytes`, `unquote`, `unquote_plus`,
  `unquote_to_bytes`, `parse_qs` and `parse_qsl`, with the results CPython 3.11 gives, and `ParseResult`, `SplitResult` and
  `DefragResult`. A result is an object, not a tuple: it has its fields (`scheme`, `netloc`, `path`, `params`, `query`,
  `fragment`), `username`, `password`, `hostname`, `port` (a `ValueError` for a port that is not a number or above 65535),
  `geturl()`, `len`, an index, iteration, `==` and CPython's `repr`, but it cannot be unpacked in an assignment, has no
  `_replace` or `_asdict`, and compares only with a result of its own kind. `urlunparse` and `urlunsplit` take a result
  or a tuple of `str`. `urlencode` takes a `dict[str, T]` of `str`, numbers or `bool`, or with `doseq=True` a
  `dict[str, list[str]]`; `quote` and `unquote` take `str` and use UTF-8 (no `encoding` or `errors`), and every function
  takes `str` only, not `bytes`. `urlsplit` does not apply CPython's NFKC check of the host or its check of an IPv6
  address.
- `import httpx` gives `Client`, `AsyncClient`, `Response`, `Headers`, `get`, `post`, `put`, `patch`, `delete`, `head`,
  `options`, `request` and the exceptions `HTTPError`, `RequestError`, `TransportError`, `TimeoutException`,
  `ConnectTimeout`, `ReadTimeout`, `WriteTimeout`, `PoolTimeout`, `NetworkError`, `ConnectError`, `ReadError`,
  `WriteError`, `CloseError`, `ProtocolError`, `LocalProtocolError`, `RemoteProtocolError`, `UnsupportedProtocol`,
  `DecodingError`, `TooManyRedirects`, `HTTPStatusError` (with `response`) and `InvalidURL`, with httpx's messages. The
  client takes `base_url`, `timeout` (a number or `None`, 5 seconds by default), `headers`, `cookies` (a `dict[str, str]`),
  `follow_redirects`, `verify` and `max_redirects`; its `get`, `post`, `put`, `patch`, `delete`, `head`, `options` and `request` take `params`,
  `headers`, `cookies`, `timeout`, `follow_redirects` and, for a body, `content` (`bytes` or `str`), `data` (a
  `dict[str, str]`) or `json` (anything `Any` takes), all as keywords. `params` is a `dict` display or an `Any` whose
  values are `str`, numbers, `bool`, `None` or lists of them. A `Response` has `status_code`, `reason_phrase`, `headers`
  (case-insensitive, keys in lower case), `content`, `text`, `url` (a `str`), `encoding`, `http_version`, `json()` (an
  `Any`, or the type it is assigned to), `raise_for_status()` and `is_success` and the like. A client is a value that
  tasks share: it is copied where it is passed, `async with` and `with` close it, and `aclose()` and `close()` do too.
  A client kept in `app.state` or a module value is closed at the end of the program if the program does not close it.
  Not supported, and rejected where written: `httpx.Timeout`, `URL`, `Limits`, `Cookies`, `auth`, `proxy`, `transport`,
  `event_hooks`, `stream`, `files`, `http2`, `Response.history` and `elapsed`, a client's `headers` or `params` as
  attributes, a list of pairs as `params`, and an existing query key replaced by `params` (it is added). A coroutine
  that `gather` or `create_task` takes must have only parameters a task may own, so `client.get(url)` is accepted there
  and `client.get(url, params={...})` is not.
- `import requests` gives `get`, `post`, `put`, `patch`, `delete`, `head`, `options`, `request`, `Session`, `Response`
  and the exceptions of `requests.exceptions`, with `status_code`, `ok`, `reason`, `headers`, `text`, `content`, `url`,
  `json()` and `raise_for_status()` (`404 Client Error: Not Found for url: ...`). Redirects are followed (30 at most),
  there is no timeout unless one is given, and a session has no `headers`, `auth` or `cookies` attributes. A header name or
  value with a line break is `InvalidHeader`, and a TLS handshake that fails is `SSLError`. The messages of
  `ConnectionError` and `Timeout` are shorter than those of urllib3, which name an object address. `urllib.request.urlopen(url,
  data=None, timeout=None)` gives a response with `read()`, `status`, `getcode()`, `geturl()` and `headers`, and raises
  `urllib.error.URLError` and `HTTPError` (`HTTP Error 404: Not Found`); `Request`, handlers and openers are not
  supported. A program uses one of `httpx`, `requests` and `urllib.request`, because they share the names of their errors.
  The three read a response whole into memory, send HTTP/1.1 over a pool of kept-alive connections, decode `gzip` and
  `deflate`, and speak TLS through the system's OpenSSL, loaded at run time with `dlopen`: the certificate and the host
  name are checked unless `verify=False`, and a program on a machine without `libssl` stops at its first `https` request
  with an error that says so. A body has no size limit, as in the libraries; one that does not fit in memory raises
  `ReadError` or `DecodingError` (`ConnectionError` or `ContentDecodingError` in `requests`). `requests` refuses an
  answer with more than five codings in `Content-Encoding`, as urllib3 does, and a head of more than 100 KiB is an error
  in all three, as in `httpx`. They are not available in an extension module.
- An `httpx` client and a `requests.Session` keep the cookies that answers set and send them by the rules of CPython's
  `http.cookiejar`: domain, path, `Secure`, `Max-Age` and `Expires`. A `Cookie` header the program writes and, in `httpx`,
  the `cookies=` of one client call stay with the first request of a redirect chain. `Authorization` and a `Host` header
  the program writes are not sent to another origin. The user and password of a URL are percent-decoded and sent as basic
  authentication. A line break or a null character in a header, cookie or method raises before anything is sent
  (`httpx.LocalProtocolError`, `ValueError` in `requests`), and one in a host is `InvalidURL`. When a kept-alive connection
  turns out to be closed, the request is sent once more only if its method is one that may repeat (`GET`, `HEAD`, `PUT`,
  `DELETE`, `OPTIONS`) or none of it was written. `text` follows the `charset` of the answer: UTF-8, ASCII and Latin-1 are
  decoded, a charset Python does not know is read as UTF-8, and any other one raises `NotImplementedError` unless the
  answer is plain ASCII in a charset that extends it; `content` always works.
- `+ - * / // % **` with Python's rounding for `//` and `%`, `<< >> & | ^ ~` on `int` (and `& | ^` on `bool`) with
  two's-complement results as in CPython, comparisons, `and`, `or`, `not`, `x if c else y`.
- `int ** int` is an `int`, as mypy types it for a non-negative literal exponent, and a negative exponent stops the
  program, because CPython's result would be a `float`; with a negative literal exponent, `n ** -1`, it is a
  `float`, as in CPython. A `float` on either side gives a `float` from C's `pow`.
- `x in c` and `x not in c` look up a dict key, a set item, a substring (`"ee" in name`), or an `int`, `str`, `bool`,
  tuple of them or object of a class with `__eq__` in a list or tuple (`op in ("+", "-")`, `(1, "a") in pairs`). An `int` among floats or a
  `float` among ints compares exactly, as `==` does: `1 in [1.0]`. A `float` among floats cannot be looked up,
  because CPython's `nan in [nan]` depends on object identity, which a value does not have.
- Comparisons chain as in CPython: `0 <= r < n` evaluates `r` once and stops at the first false test.
- Lists and tuples of `int`, `float`, `bool` and `str`, nested in any depth, compare with `==`, `!=`, `<`, `<=`, `>`
  and `>=` item by item, as CPython does: the first unequal pair decides, then the shorter one is smaller.
- `==` and `!=` compare any two values of one type field by field: objects as `@dataclass` writes `__eq__`, dicts
  by keys and values in any order, optionals by `None` or their value. `<` on objects needs `__lt__` or
  `@dataclass(order=True)`, as in CPython. `<=` and `>=` call `__le__`, so a class with `__lt__` only is rejected there;
  `@functools.total_ordering` writes `__le__`, `__gt__` and `__ge__` from `__lt__` and `==`.
- A `nan` is unequal to every value wherever it sits: with `x` a `nan`, `[x] == [x]`, `(x, 1) < (x, 2)`, `p == p`
  for an object with a `nan` field and `d == d` for a dict with a `nan` value are false, as Rust's derived
  `PartialEq` for `Vec<f64>`, tuples and structs gives. CPython gives true when both sides hold the same `nan` object, because its containers
  skip identical items, and a value has no identity.
- An `int` and a `float` combine into a `float`, and compare exactly, as in CPython: `qty * price`, `n < 0.5`.
  A `bool` compares with an `int` or a `float` as `0` or `1`, as CPython's `bool` subclasses `int`: `flag < 2`.
  A `float` variable, field or parameter still needs a `float` value, because CPython would keep the `int` and print
  `1` where Typethon prints `1.0`.
- A condition tests any value that can be false, as CPython does: a `bool`, a number, `Decimal` or `timedelta` that is not zero, a `str`, list,
  dict or set that is not empty, an object by its `__bool__` or `__len__`, and a `T | None` that holds a true value, after
  which it is a `T`. A value that is always true, such as an object of a class without those methods or a member of a
  plain `Enum`, is rejected, as TypeScript rejects a condition that always holds. `a or b` gives back an operand as in
  CPython: `name or "anon"` is a `str` for a `name` of `str | None`, and both sides have one type, `None` apart. `and`
  takes `bool` operands outside a condition.
- `a = b = 0` evaluates the value once and stores it into each target left to right, as CPython does, for values
  that never change; `a = b = []` is rejected, because CPython makes both names one list.
- `a, b = b, a` swaps two variables, fields, list elements or dict values in place, so owned values swap without a
  copy, when no index in the targets reads a swapped name. Any other tuple assignment builds the tuple and stores
  into each target left to right, as CPython does: `q, r = divide(a, b)`, `a, b = b, a + b`, `i, xs[i] = xs[i], i`.
  A target that is a parameter or a variable declared `str | None` takes a `str` part, as `x = value` does:
  `if id: ... else: id, item = random.choice(list(data.items()))` stores the `str` into `id`.
- A tuple is a value like a class without names: `return lo, hi`, `t[0]` with an int literal, and printing as CPython
  does. A tuple cannot be changed in place. A tuple of `int`, `float` and `bool` is copied like an `int`.
  `t[a:b]` and `t[a:b:step]` with int literals, or none, give the tuple of the items they pick, as CPython does, at
  compile time; a slice that picks nothing is rejected, as a tuple of fixed length is never empty, and a slice of a
  tuple that holds lists, dicts or objects is rejected as `shared-reference`, as `+` is.
  `a + b` joins two tuples and `len(t)` gives the item count; tuples holding lists, dicts or objects do not join,
  because CPython puts the same inner objects in both.
- `tuple[T, ...]` holds any number of `T`, as a list that cannot change: it is laid out as a list and shares its C
  struct, so `tuple(xs)` and `tuple(x for x in xs)` build the list and give its buffer to the tuple, cut to its
  length, as Rust's `Vec::into_boxed_slice` does. A tuple display or `()` becomes one where `tuple[T, ...]` is
  expected, as are module constants annotated with it. It indexes, slices, iterates, joins with `+`, repeats with
  `*`, compares and prints as CPython's tuple, hashes as CPython's `tuplehash`, so a dict key or a set item of it
  follows CPython's order, and takes `count` and `index`. Changing it, `del t[i]` and the list methods are
  rejected; unpacking it into names is rejected because its length is known only when it runs, but `first, *rest = t`
  takes a `tuple[T, ...]`, as it takes a list, and a fixed tuple such as `tuple[int, str, int]` is rejected there with
  the message that `*rest` takes the rest of a sequence. `(*xs, y)` is `tuple([*xs, y])`.
- `class Point(NamedTuple):` with fields `x: int` and defaults `y: int = 0`, as `from typing import NamedTuple`
  gives it, is a tuple whose items have names: it is laid out as `tuple[int, int]`, copied like one when its items
  are, and indexes, unpacks, compares, sorts, hashes and joins with `+` as a tuple, while `p.x` reads item 0 and
  `print(p)` writes `Point(x=1, y=0)`. `Point(1)` and `Point(x=1, y=2)` bind as its constructor, `isinstance(v, Point)`
  tests a union member, and `case Point(x=0, y=y)` matches its fields. A field cannot be changed, as in CPython;
  methods, `_replace` and `_asdict` are not supported yet, so a value with methods is a `@dataclass` class. A
  `NamedTuple` and a plain tuple of the same items cannot share a union, because `isinstance(p, tuple)` holds for
  both.
- `class Movie(TypedDict):` with keys `name: str` and `year: int`, as `from typing import TypedDict` gives it, is a
  struct with those keys and no hash table, written at the top of the module. `total=False`, `NotRequired[T]`,
  `Required[T]`, `ReadOnly[T]` and a TypedDict that inherits from another are read as CPython's `typing` reads them; a
  key that may be missing cannot hold `None`, because the two would look alike, and a TypedDict has 1 to 15 keys, none
  starting with `ttd_`. A dict display where a `Movie` is expected (an annotation, an argument, a return value, a list
  item) or `Movie(name="Alien", year=1979)` makes one. `m["name"]` reads a key, `m["name"] = v` and `m["year"] += 1`
  change one, and each key is a string written in the code, so `m[key]`, an unknown key, a missing key and a value of
  the wrong type are errors; a read borrows as a field of a class does. A key that may be missing is read after
  `if "note" in m:` narrows it, or through `m.get("note")`, which gives `T | None`, and `m.get("note", d)` gives `T`,
  for values that never change. `m["note"] = v` adds the key at the end, `del m["note"]` and `m.pop("note")` remove a
  key that may be missing, and removing a required key is an error. `print(m)` and `len(m)` follow the keys present in
  the order they were set, so a display written in another order than the class prints as written, `==` ignores
  order, `for k in m`, `m.keys()`, and for a TypedDict whose values share one type `m.values()` and `m.items()` give
  an iterator that a loop, `list` or `sorted` reads, and `m.copy()`, `m.update(other)` and `m.update({"year": 2})` are
  there when every value never changes; `update` works out every value before it stores the first, as CPython builds
  the dict first. `setdefault`, `clear`, `popitem`, `{**m}`, `m | other`, a TypedDict written
  as `TypedDict("Movie", {...})`, one inside a function, a generic one, and one inside a pydantic model, a web route or
  the signature of an extension module are rejected, the functional form with a fix that writes the class. A
  `dict[str, int]` parameter does not take a TypedDict, because its keys are not a dict's: take the TypedDict.
- `print` writes any value as CPython does, an object as its `@dataclass` repr: `Point(x=1, y=2.5)`, and takes
  `sep=` and `end=` strings.
- `len`, `print`, `str`, `repr`, `int`, `float`, `bool`, `abs`, `min`, `max` (of two or more numbers, strings, `Decimal`s or dates and times), `chr`, `ord`,
  `divmod`, `round` (half to even, and with digits), `hex`, `bin`, `oct`, `pow`, `math.floor`, `math.ceil`, the
  `math` functions and constants listed below, `sorted`, and `append`, `insert`, `pop`, `pop(i)`, `extend`, `clear`, `reverse`, `sort` and `copy` on lists, and `index`,
  `count` and `remove` for the item types `in` takes. `index(x, start, stop)` clamps and counts negative positions as a
  slice does, and `xs.extend(it)` and `xs += it` take what a loop takes: a `range`, a generator expression, a
  `tuple[T, ...]`, a set, a dict (its keys), a `str` (its characters), `zip`, `enumerate` and `reversed`, each item moved
  or copied as a loop would give it, so the rules of `extend` for lists, dicts and objects hold for them too. `del xs[i]` removes an item, `del xs[a:b]`, `del xs[:]` and
  `del xs[a:b:step]` remove the items a slice picks, and one `del` takes several targets in order. `del name` drops
  the value of a local variable or parameter, and the name cannot be used until it is assigned again. `xs[a:b] = ys`
  and `xs[:] = ys` replace the items a slice picks with any number of items, as CPython does with negative, missing,
  reversed and out-of-range bounds, and `xs[a:b:step] = ys` with a step other than 1 needs as many items as the slice
  picks, or stops with `ValueError` as CPython does. The items replaced are dropped once; `ys` is moved when nothing
  else holds it, copied when it is a variable of ints, floats, bools and strs, and `xs[a:b] = xs[c:d]` copies first.
  A slice of items that hold lists, dicts or objects takes only a new value on its right, as `extend` does; a slice
  changes the list as `extend` does, so it is rejected while a loop or a borrow holds the list, and an operator such as
  `xs[a:b] += ys` is rejected. `sort`
  and `sorted` order `int`, `float`, `str`, `bool`, `bytes`, `Decimal`, `UUID` and date and time items, lists and
  tuples of them, and objects of a class with `__lt__`, and take a bool `reverse`; the sort is stable, as CPython's is, and a `nan` stops the program with `ValueError`, because
  CPython's order with `nan` depends on its merge steps.
- `pow(a, b)` is `a ** b`, with its rules for ints and floats. `pow(a, b, m)` takes three ints and gives CPython's
  result, in the range of `m` and with its sign, including a negative `b` as the modular inverse; `m == 0` and a
  base that has no inverse stop with `ValueError` and CPython's messages.
- `math` has the constants `pi`, `e`, `tau`, `inf` and `nan`, which are floats a module constant or a default value
  may use (`TAU: float = 2 * math.pi`). Its float functions `sqrt`, `exp`, `log`, `log2`, `log10`, `log1p`, `expm1`,
  `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `fabs`, `degrees` and `radians` take an `int`
  or a `float`; so do `atan2`, `copysign`, `fmod`, `pow`, `log(x, base)`, `isnan`, `isinf`, `isfinite`, `hypot` with
  any number of arguments and `isclose(a, b, rel_tol=..., abs_tol=...)`, whose tolerances are keywords as in CPython.
  `hypot`, `dist` and `fsum` run CPython's algorithms for the running version, so they give the same digits;
  `dist` takes two tuples or two lists of numbers, and `fsum` a list. The other functions call the C library, as
  CPython does. So do `cbrt`, `exp2`, `erf`, `erfc`, `ulp`, `nextafter`, `remainder` and `ldexp(x, i)`, whose exponent
  is an `int`; `modf(x)` gives `(fraction, integer part)` and `frexp(x)` `(mantissa, exponent)` as tuples, and
  `trunc` rounds toward zero as `floor` and `ceil` do. `math.gamma` and `math.lgamma` are rejected, because CPython
  computes them with its own approximation whose digits the C library does not give. `gcd`, `lcm`, `factorial`, `comb`, `perm` and `isqrt` take `int` and give `int`, `prod` a list of
  `int` or `float`; a result outside 64 bits stops the program with `OverflowError`, and a negative argument raises
  `ValueError` with CPython's message (`factorial() not defined for negative values`). `gcd` and `lcm` take any
  number of arguments, and none give `0` and `1`. A float `prod` needs `start=`, as a float `sum` needs its start.
- `sum`, `min`, `max`, `any`, `all`, `sorted`, `set` and `join` take a list, a `tuple[T, ...]`, a set, a dict (its
  keys) or a `str` (its characters), with or without `key=`: `sorted(d)`, `min(s)`, `"-".join(s)`,
  `max(words, key=len)` for a dict `words`. A set, a dict, a `str` or a generator expression is looped over where it
  is: `sum`, `min`, `max`, `any` and `all` keep one running value and make no list, `set` and `join` add each item
  to their result, and `sorted` makes one list and sorts it in place, as CPython does.
- `sort`, `sorted`, `min` and `max` take `key=`, a one-parameter lambda or a function name, as in
  `items.sort(key=lambda i: (-i.stock, i.name))`. The key runs once per item in order, as in CPython, and its
  values decide the order, so the items themselves can be objects. `min` and `max` with a key give the item
  itself: `max(items, key=lambda i: i.price).name` reads the item in the list, and `m = max(...)` borrows it,
  as CPython shares the object. A key that reads the list `sort` is reordering is rejected, because CPython
  empties the list while it sorts. The key may also be a nested function or a `Callable[...]` parameter.
- `[f(x) for x in xs if c]` with any number of `for` and `if` clauses builds a list; its variables exist only inside
  it, as in Python 3. Over a generator expression, `min` and `max` of strings copy an item only when it
  becomes the smallest or largest so far, `any` and `all` stop at the first answer, and `join` reads each item and appends it to one growing
  string, so `", ".join(i.name for i in items)` copies no item. `sum` adds `int` or `float` items and needs a start for floats,
  `sum(xs, 0.0)`, because CPython returns the int `0` for no items; float sums follow the running CPython, which
  compensates rounding from 3.12. `min` and `max` of one list take `int`, `float`, `str` or `Decimal` items, and `default=`, a
  value of the item type given back for no items, as `max(xs, default=0)`. With `key=` and `default=` the list is a
  variable, a field or a list element and the default a constant or a name, as `max(xs, key=len, default="")`, because
  the default is read only for an empty list.
- `list(x)` is the list comprehension `[v for v in x]`, as CPython defines it, so it takes whatever a `for` loop
  takes: `list(range(n))`, `list(s)`, `list(d)`, `list(d.items())`, `list(enumerate(xs))`, a set or a generator
  expression. `sorted`, `set`, `sum`, `min`, `max`, `any` and `all` take `range`, `enumerate`, `zip`, `reversed`
  and the dict views the same way: `sorted(d.items(), key=lambda kv: kv[1])`, and `sep.join(reversed(parts))` joins
  them last to first. `map(f, xs)` and `filter(f, xs)`, with `f` a
  lambda or the name of a function or conversion such as `int` or `str`, are the generator `(f(x) for x in xs)` and
  `(x for x in xs if f(x))` when a `for` loop, a comprehension or one of these functions or `join` reads them where they
  are written. An `obj` of `map(obj.method, xs)` that a call, a property or a `__getitem__` of the program gives is
  rejected, because CPython works it out once: keep it in a variable. Bound to a variable, nested in each other, given two iterables or `filter(None, xs)` they are rejected,
  and `filter` in a loop takes one loop variable. Unless its result is a list of borrows, as the item on
  those says, `list(xs)` of a list of lists, dicts
  or objects is rejected, because CPython puts the same inner objects in both lists, and so are `sorted` with a key
  over a dict view of them and `min` or `max` with a key, which hand out an object the view still holds, and
  `yield from xs`, which hands out the objects `xs` still holds. `list(gen())` of objects is accepted, as nothing
  else holds the objects a generator makes.
- `[*xs, y, *zs]`, `{*s, x}` and `{**d, k: v, **e}` add their parts left to right, as CPython does, and `*` takes
  whatever a `for` loop takes, `**` a dict; a later key replaces the value and keeps the first position. A list or
  dict of lists, dicts or objects is rejected as `list(xs)` is, because CPython puts the same inner objects in both,
  except a value nothing else holds, as in `[*made(), x]` or `{**table(), k: v}`, whose items move into the new one.
- A tuple target may hold another in an assignment as in a `for`: `a, (b, c) = 1, (2, 3)` unpacks the inner tuple
  from a temporary, left to right.
- `a, *rest = xs`, `*init, last = xs` and `a, *mid, b = xs` take a list, a `tuple[T, ...]` or a `str` and make
  `rest` a list; too few values raise `ValueError` with CPython's message, as `not enough values to unpack
  (expected at least 1, got 0)`. A list of lists, dicts or objects is rejected for `rest`, as `list(xs)` is, and a
  fixed tuple on the right is not supported yet. `print(*xs, sep=s, end=e)` prints the `str` of each item of
  anything a `for` loop takes, joined by `sep`, and mixes with plain arguments.
- `{k: v for k in xs if c}` builds a dict with the clauses of a list comprehension, evaluating each key before its
  value, as CPython 3.8 does. `dict(x)` is `{k: v for k, v in x}`, so it takes pairs from `zip`, `enumerate`,
  `d.items()`, a list of tuples or a generator of pairs; it is rejected when the values are lists, dicts or objects,
  because CPython puts the same values in both dicts.
- `[0] * n` and `"-" * n` repeat as in CPython. Repeating a list of lists, dicts or objects is rejected, because
  CPython repeats the same inner object. `xs + ys` builds a new list and `xs += ys` appends to `xs` in place, as
  CPython's `list.__iadd__` does, for the same item types; lists of lists, dicts or objects are rejected, because
  CPython puts the same inner objects in both lists, except that `xs += ys` and `xs.extend(ys)` move the items out of
  a list nothing else holds, such as `xs.extend([[1], [2]])` or `xs += made()`. When the right side reads the target, as in `xs += xs`,
  `grid[0] += grid[1]`, `xs.extend(xs)` or `s.update(s)`, it is copied before the change, as CPython's `list.extend`
  copies a list extended by itself and the case Rust serves with `Vec::extend_from_within`.
  `names.remove(names[0])` copies the item it looks for before the list changes, as Swift passes a value argument
  as a copy where the same array is `inout`.
  `for x in (a, b, c)` loops over a tuple of one type.
- `s += t` grows `s` in place, as CPython does when nothing else refers to `s`, so a loop of appends takes linear
  time; `s + t` builds a new string.
- `s[i]`, `s[a:b]`, `s[a:b:step]` and `for c in s` give new strings of whole characters, as CPython does, and
  `xs[a:b:step]` a new list; a string cannot be changed in place. `split` and `rsplit` with `sep` and `maxsplit`,
  positional or by keyword, `splitlines()` and `splitlines(keepends=True)` with CPython's line boundaries, `partition`, `rpartition`, `sep.join(parts)`, `upper`, `lower`,
  `title`, `capitalize`, `swapcase` and `casefold` with
  CPython's full Unicode case mapping, read from the running CPython (`"straße".upper()` is `"STRASSE"`, `"ŉ".title()`
  is `"ʼN"`, a final `Σ` lowers to `ς`, and `title` starts a word after any character that is not cased, as CPython does),
  `ljust`, `rjust`, `center`, `zfill`, `expandtabs`, `strip`,
  `lstrip` and `rstrip`,
  with or without the characters to remove, follow CPython, Unicode whitespace included. `startswith`, `endswith`,
  `find`, `rfind`, `index`, `rindex` and `count` take the optional `start` and `end` positions CPython does, counted in
  characters and cut as a slice cuts them, and `startswith` and `endswith` also take a `tuple[str, ...]` of
  prefixes or suffixes; `rindex` and `index` raise `ValueError: substring not found`. `removeprefix`, `removesuffix`
  and `replace` follow CPython. `s.translate(str.maketrans(a, b))` and `str.maketrans(a, b, deleted)` are written
  together, as CPython's table is a dict of code points that typethon does not build: the characters of `a` become
  those of `b` (the last mapping of a repeated character wins), the characters of `deleted` are removed, and
  `a` and `b` of different lengths raise `ValueError`; a table in a variable, a dict argument and a lone
  `str.maketrans` are rejected. These, `split(sep)`,
  `partition` and `in` search with the two-way algorithm, as Rust's `str::find` does and CPython's `fastsearch.h`
  does for long substrings, so a search takes time linear in the lengths of both strings; `rsplit(sep)`, `rfind`, `rindex` and
  `rpartition` run the same search over byte-reversed copies, which UTF-8 allows because a valid needle matches only
  at character starts. `isalpha`, `isdigit`, `isdecimal`,
  `isalnum`, `isnumeric`, `isspace`, `islower`, `isupper`, `istitle`, `isidentifier` and `isprintable` use tables the compiler reads from the CPython that runs it, so they agree
  with that CPython's Unicode version, and `isascii` tests the length in bytes against the length in characters. `int(s)` and `int(s, base)` accept what CPython's accept: surrounding
  whitespace, a sign, `_` between digits, decimal digits of any script and ASCII letters below the base, a `0x`,
  `0o` or `0b` prefix matching the base, and base `0`, which reads the base from the prefix and rejects leading zeros. `float(s)` accepts what CPython's
  `float(s)` accepts: the same whitespace, signs, underscores and digits, a fraction and an exponent, and `inf`,
  `infinity` and `nan` in any case; the digits are rewritten in ASCII and read by C's `strtod`, which rounds
  correctly as CPython's `dtoa.c` does. Hexadecimal and `nan(...)`, which `strtod` reads, are rejected as in CPython.
  `int(b)`, `int(b, base)` and `float(b)` read `bytes` the same way, with ASCII digits and ASCII whitespace alone, so
  `int(b" 12\r\n")` is `12`.
- `bytes` is an immutable sequence of ints from 0 to 255, copied where a `str` is. `b"..."` literals take CPython's
  escapes, and `bytes(n)`, `bytes([1, 2])`, `bytes(b)` and `bytes.fromhex("0a ff")` build one. `len`, `b[i]` (an `int`),
  slices with or without a step, `for x in b`, `+`, `*`, `==`, `<`, `in` with an `int` or a `bytes`, a dict key, a set item,
  `print`, `repr` and f-strings (`b'a\x00'`) work as in CPython; `300 in b` raises `ValueError`, and `bytes([300])`
  raises `ValueError`. `startswith`, `endswith`, `find`, `count`, `replace`, `split`, `rsplit`, `strip`, `lstrip`,
  `rstrip`, `upper`, `lower` (ASCII only, as CPython's), `bytes.join(list[bytes])` and `hex()` follow CPython, and so
  do `rfind`, `index` and `rindex` (`ValueError: subsection not found`), `removeprefix`, `removesuffix`, `partition`,
  `rpartition`, `splitlines`, `ljust`, `rjust`, `center`, `zfill`, `expandtabs`, `title`, `capitalize`, `swapcase`,
  `translate(table, delete)` with a table of `bytes.maketrans(a, b)` or `None`, and the
  ASCII tests `isalpha`, `isdigit`, `isalnum`, `isspace`, `islower`, `isupper`, `istitle` and `isascii`; the searches
  take `start` and `end`, and `startswith` and `endswith` a `tuple[bytes, ...]`, as those of `str` do. `s.encode()`
  and `b.decode()` take the encoding (`"utf-8"`, `"ascii"` or `"latin-1"`, and the aliases CPython knows) and `errors`
  (`"strict"`, `"ignore"` or `"replace"`) as string literals, as the compiler picks the codec, and raise
  `UnicodeDecodeError` or `UnicodeEncodeError` with CPython's message. `bytearray` is rejected, as a buffer
  that changes in place would share its storage; build a `list[int]` and call `bytes(items)`. A `str` and a `bytes` never
  mix: `"a" + b"b"` and `b"a" == "a"` are errors, as `python -b` and mypy treat them.
- f-strings format `int`, `float`, `bool` and `str` with CPython's format spec mini-language: fill, alignment,
  sign, `#`, `0`, width, `,` and `_` grouping, precision and the types `bcdoxX` and `eEfFgG%`. Output matches
  CPython's `format`, and a random test compares the two. A spec is a literal, `!s` and `!r` are the conversions,
  and the `z` option, the `n` type, and zero padding together with grouping are rejected. A list, dict, set, tuple,
  optional or object field shows what `print` shows, and takes a spec only after `!s`, as CPython's `object.__format__`
  rejects one.
- `int` has `bit_length()`, `bit_count()`, `conjugate()`, `as_integer_ratio()`, the attributes `real`, `imag`,
  `numerator` and `denominator`, `n.to_bytes(length, "big" | "little", signed=...)` and
  `int.from_bytes(b, "big" | "little", signed=...)`; the byte order is a string literal, as the codec of `encode` is,
  and `"big"` when left out, and an `int` that does not fit 64 bits stops with `OverflowError`, so `from_bytes` of more than eight significant
  bytes does. `is_integer()` of an `int` exists from CPython 3.12. `float` has `is_integer()`, `hex()`,
  `float.fromhex(s)`, `as_integer_ratio()` (an `int` ratio that fits 64 bits, `OverflowError` for infinity and
  `ValueError` for `nan`, as CPython raises), `conjugate()`, `real` and `imag`. `hash(x)` of an `int`, `bool` or
  `float` is CPython's hash; of a `str` it is rejected, because CPython's changes in every run.
  `format(x, "spec")` and `format(x)` are the f-string `f"{x:spec}"` with a literal spec, and `ascii(x)` is
  `repr(x)` with each character above 127 escaped as `\xNN`, `\uNNNN` or `\UNNNNNNNN`. `memoryview`, `id`, `slice`,
  `vars`, `globals`, `locals`, `eval`, `exec` and `compile` are rejected with their reason.
- `"...".format_map(d)` with a literal template and a dict held in a variable is the f-string with each field read
  as `d["name"]`, so a missing key raises `KeyError`; a positional field is rejected, as CPython does.
- `"...".format(...)` and `"..." % values` with a literal template become the f-string they mean before type
  checking, so they cost nothing at run time and their fields are checked as f-string fields are:
  `"{} of {:>6}".format(n, name)`, `"{0.x} {1[k]}".format(p, d)`, `"%d left" % n`, `"%-5s|%05.1f" % (name, r)`.
  A template whose fields do not match its arguments is rejected with CPython's message. A `format` call that reads
  its arguments out of order, twice or not at all takes only variables and literals, because CPython evaluates
  each argument once first. All the arguments are evaluated before the first is formatted, so a list, dict or object
  given to the template cannot change while a later argument is evaluated: `"{} {}".format(xs, xs.pop())` is
  rejected. `%` takes `diouxXeEfFgGrs` with flags, width and precision, but no precision on integers, no `%c`, `%a`,
  `*` or `%(name)s`; a single value that is a tuple is rejected, as CPython formats its items. A template held in a
  variable is rejected, because its fields cannot be checked when compiling.
- `str(x)` and `repr(x)` take any value `print` takes and give the text `print` writes for it, `repr` quoting a
  string as CPython does; the text is written into a buffer by the same code as `print`, as CPython's `repr` of a
  list calls each item's `repr`.
- A dict keeps insertion order, as CPython does. `d[k]` is a place like a list element: `d[k] += 1` and
  `d[k].append(x)` change it in place, and naming it borrows it. `d[k] = v` adds or replaces, `k in d`, `del d[k]`,
  `d.pop(k)`, `len(d)` and `d.copy()` work as in CPython. `d.get(k)` gives `V | None` and `d.get(k, default)` gives
  `V`, for values that never change (`int`, `float`, `bool`, `str` and tuples or optionals of them); the value found
  is copied, as a `str` is copied where a move would be rejected. For a list, dict or object value, `d.get(k)` lends
  the stored value, because CPython returns the stored object itself: `x = d.get(k)` borrows it as `d[k]` would, a
  change through `x` changes the dict, and `d` cannot change while `x` is used, as Rust's `HashMap::get` returns
  `Option<&V>` and `get_mut` `Option<&mut V>`. The borrow is a pointer that is null when the key is missing. Such a
  `get` cannot be moved or bound to an annotated name, because each would need its own copy.
  `d.get(k, default)` of a list, dict, set or object value, whose type is not optional, gives the stored value when
  `k` is there and the default otherwise, as CPython does: `for other in edges.get(node, [])`,
  `xs = d.get(k, [])`, `len(d.get(k, {}))` and `d.get(a, {}).get(b, 0)` read it, and a name bound to it borrows
  either the stored value or a hidden variable that holds the default, so `d` cannot change while the name is used.
  A default that is a variable or a field is borrowed as it is, any other default is made when the call runs if it
  calls something, as CPython evaluates the arguments, and only when `k` is missing otherwise. The result cannot be
  moved, returned or stored, and a change through it, `d.get(k, []).append(x)`, is rejected because it would reach
  the stored list only when `k` exists; `d.setdefault(k, []).append(x)` stores the default.
  `d.setdefault(k, v)` adds `v` when `k` is missing and is then the place `d[k]`: `groups.setdefault(k, []).append(x)`
  changes the stored list, `x = d.setdefault(k, [])` borrows it, and `v` is evaluated and moved in either case, as
  CPython evaluates it; Rust's is `entry(k).or_insert(v)`. `d.update(other)` takes a dict of the same type, replaces
  the values of the keys it has and adds the rest in order, as CPython does; it copies `other`, or moves its entries
  when nothing else holds it, and lists, dicts or objects that `other` still holds are rejected, as in `extend`.
  `d.update(pairs)` takes a list of `(key, value)` tuples the same way, and `d.update(a=1, b=2)` takes `str` keys, alone
  or after one dict or list display, as `d.update({"a": 1, "b": 2})` or `d.update(other | {"a": 1})`. An iterator
  (`zip`, `enumerate`, `items()` or a generator expression) is rejected, because CPython adds its entries one by
  one while it runs and stops with the entries before an exception already in `d`; `d.update(dict(zip(a, b)))` builds
  the dict first and a fix writes it.
  `d.clear()` empties the dict. `d.popitem()` removes and gives the last `(key, value)` entry, and raises
  `KeyError: 'popitem(): dictionary is empty'` on an empty dict. `d.pop(k, default)` gives the removed value or
  `default`, which is moved in and dropped when the key is found, and `d.pop(k, None)` gives `V | None`; a dict whose
  values are already optional rejects it, because a stored `None` could not be told from a missing key.
  `d | e` makes a new dict with the keys of `d` in their order and the values of `e` where both have a key, and
  `d |= e` changes `d` as `d.update(e)` does, also for `d |= d`. Both take dicts of one type; a dict whose values are
  lists, dicts or objects is moved in from a function call or a display, and rejected for a variable that still holds
  it, because CPython puts the same objects in both dicts.
  `dict.fromkeys(xs, v)` is `{k: v for k in xs}` for a constant or a variable `v`, which is evaluated once, as in
  CPython; a list, dict or set display is rejected, because CPython stores one object under every key, and so is a
  call, a property or an item that a `__getitem__` of the program gives. Without a value it makes a dict of `None`, which a dict cannot hold, so only `list(dict.fromkeys(xs))`,
  `tuple`, `sorted` and `set` of it work, which keep the keys of `xs` once each in their order.
  `keys()` and `values()` can only be looped over, except that `a.keys() & b.keys()`, `|`, `-`, `^` and the
  comparisons of two key views, or of a key view and a set, give a set of the keys as `set(a) & set(b)` does,
  in the order of that set, which for `&` can differ from the order CPython gives a key view's result.
  Removing a key takes constant time and keeps the order of the rest, as in CPython.
- Inside `for k in d`, `d[k]` can change, but adding or removing keys is rejected; CPython raises `RuntimeError` when
  a loop adds a key.
- A set of `int`, `bool` or tuples of them iterates and prints in CPython's order, because `codegen/sets.py` builds the same
  table as CPython's `setobject.c`: the same hash (a tuple's is CPython's `tuplehash`), ten linear probes before a perturbed jump, deleted slots reused, growth at
  three fifths full, `pop` from the same search finger, one growth for all the items of `set(d)` of a dict and of
  `{*s}` of a set or dict, an `IntEnum` member hashed as its value, and `copy`, `|`, `&`, `-` and `^` walking the
  tables in the same order. A display of three or more constants is built as the frozenset constant CPython's compiler makes, so
  `{1, 2, 3}` and `{1, 2, n}` can order differently, as they do in CPython; CPython 3.11 to 3.13 rebuild that
  constant once more, and the generated code follows the CPython that runs typethon. A set of `str` or
  `bytes` prints in another order in each process, as in CPython: both hash a text with SipHash-1-3 and a random key, so
  a client that picks the keys of a dict cannot make them collide, and `PYTHONHASHSEED` set to a number fixes the key, to
  the same one as CPython's, so a set of ASCII `str` prints in CPython's order then. A float, or a tuple holding
  one, is no key, because `nan` is not equal to itself, as Rust's `f64` is not `Hash`.
- Sets take `add`, `discard`, `remove` (`KeyError` when missing), `pop`, `clear`, `copy`, `len`, `|`, `&`, `-`, `^`
  and their in-place forms, `<`, `<=`, `>`, `>=` as subset tests, `==`, set comprehensions and `set(x)` of a list,
  set, `str` or generator expression. `union`, `intersection`, `difference`, `update`, `intersection_update` and
  `difference_update` take one or more sets or lists, applied left to right as CPython applies them;
  `symmetric_difference`, its `_update` form, `issubset`, `issuperset` and `isdisjoint` take one. A loop over a set cannot add or
  remove items, as CPython raises `RuntimeError` when the size changes.
- `frozenset[T]` is a set that never changes, with the items a `set` takes. `frozenset(x)` takes what `set(x)` takes
  (a list, tuple display, set, `str` or generator expression) and `frozenset()` needs a known type, as `set()` does:
  `NAMES: frozenset[str] = frozenset()`. It takes `in`, `len`, iteration, `copy`, `|`, `&`, `-`, `^`, `<`, `<=`, `>`,
  `>=`, `==`, `isdisjoint`, `issubset`, `issuperset`, `union`, `intersection`, `difference` and `symmetric_difference`
  as a `set` does, and prints as `frozenset({1, 2})` and `frozenset()`. When a set and a frozenset meet, the result has
  the type of the left operand, as in CPython, and `==` and the order tests between them compare items. `add`,
  `discard`, `remove`, `pop`, `clear` and the `_update` methods are rejected, because a frozenset has none; `fs |= other`
  and its siblings bind the name to a new frozenset, as CPython does. A frozenset is a value like a `str`: it is copied
  where a move would be rejected, so using it twice or storing it in two places shares nothing, and it is a dict key or
  a set item, with CPython's order-independent `frozenset` hash, so a set of frozensets prints in CPython's order. A
  frozenset iterates in the order of its table: `frozenset(s)` of a set copies the table as CPython does, and `frozenset`
  of a list adds the items in order. A module constant may be `frozenset` of a display or tuple of literals and
  earlier constants, such as `KEYWORDS = frozenset({"if", "else"})`; as with any constant, each use builds the frozenset
  where it is read.
- A `T | None` value is used as `T` after `if x is not None:`, in the `else` of `if x is None:`, and after
  `if x is None: return` (or `break`, `continue`, `raise`) or `assert x is not None`, as mypy narrows it.
  The tests combine with `and`, `or` and `not` the way mypy combines them: after `if a is None or b is None: return`, both are `T`, and
  `a is not None and a > 0` checks `a > 0` only when `a` holds a value. `y if x is not None else z` narrows `x`
  in `y`, and `while x is not None:` narrows `x` in the loop body. Narrowing applies to a variable and to a chain of
  fields on one, such as `self.next` or `h.first.tag`, as mypy and Kotlin narrow a member path. It ends where the
  path or a field above it is assigned, passed as `inout`, the receiver of a method that takes `self` as `inout`,
  or borrowed into another name, because each of those may store `None` into it. A path of a module value also ends at a
  call, `await` or `yield` during which code that runs can store another value there, through `global` or a method of the
  object, so using it after that is rejected until it is tested again; storing a value that is never `None` does not end
  it. The right side of `n.next.value = f(n)` counts as such a call. A call that reads the object keeps
  it. A loop is not narrowed on a path that its body assigns or hands to a call, since the next iteration would see
  the change. Passing a narrowed path where `inout[T | None]` is taken ends its narrowing and passes the optional.
  A list element is not narrowed, because its index may change between the test and the use. `x if c else None`
  has type `T | None`.
  Moving a narrowed variable moves the whole variable. Rust's `Option<T>` and Swift's optionals have the same
  layout: a flag and the value, with no heap allocation.
- A `T` passed where a read `T | None` parameter is taken is lent, not copied: the callee sees an optional that holds the caller's value, as Rust passes `Some(&x)` to an `Option<&T>` parameter, and a subclass object is lent the same way where `Base | None` is taken. An `own[T | None]` parameter takes the value itself.
- A class may hold itself, or a class that holds it, as `T | None`: `next: Node | None` makes a linked list and
  `left: Tree | None` a tree. Such an optional keeps its object on the heap, as Rust's `Option<Box<T>>` and Swift's
  `indirect enum` do, because the object cannot contain a copy of itself; every other optional keeps its value
  inline. A class that holds itself through a field that is never None, or through a tuple, is rejected, because
  no such object can be built.
- A method takes `self` as a read borrow; `self: inout[Self]` changes the object and `self: own[Self]` consumes it,
  with `Self` from `typing` (PEP 673). Plain `self` takes the mode its body needs, as any parameter does. `obj.m(obj.n)` works for an
  `inout` receiver, as Rust's two-phase borrows allow `v.push(v.len())`. An augmented assignment to a list item or dict
  value holds that place until its value is computed, which may read anything, so `self.index[w][d] += self.weight()`
  works for lists, dicts and classes with `__getitem__`, and `d[k] += f(d)` is rejected when `f` changes `d`: CPython
  binds the target before the value runs, and holding it is how that binding stays valid without a reference count.
  Every augmented assignment works out the object, the index and the key once, in CPython's order: the target from left
  to right, then the value, then the store, so `xs[pick()].v += w` calls `pick` once whether `v` is an `int`, an object
  with `__add__` or a property. A value that gives the variable or field on the way to the target another value, as
  `self.node.n += self.renew()` does when `renew` assigns `self.node`, or `s += f()` when the nested function `f`
  changes the text `s` with `nonlocal`, is rejected: work out the value in a local first. An `int` keeps the value it had
  before the call, as in CPython. The store changes the list or dict it reaches into, so after `old = rows[0].tags`
  the statement `rows[0].tags += (9,)` leaves `old` as it was: a `str`, a tuple, a `Decimal` or a `frozenset` is copied
  into `old`, and into the variable of a loop over the list, and a value that can change is rejected while `old` is
  still used, as is any item an `enumerate`, a `zip` or a loop over `items()` gave. Across an `await`, `self.text += await fetch()` is rejected only when another task can
  reach the object through a module value and assigns the field.
  Of the special methods only those listed in the next item are supported; any other, such as `__hash__`, `__format__`
  or the in-place `__iadd__`, is rejected.
- A class may define these special methods, each called as CPython calls it, with `self` and every other parameter read
  only and the types CPython requires: `__str__` and `__repr__` (`-> str`), used by `print`, `str`, `repr` and f-strings,
  where `str` falls back to `__repr__`, containers, optionals and other dataclasses show an object by `__repr__`, and a
  `__repr__` replaces the one `@dataclass` writes (a `@dataclass` subclass writes its own again, as CPython does);
  `__len__` (`-> int`, a negative result is `ValueError`) and `__bool__` (`-> bool`), used by `len(x)`, `bool(x)` and a
  condition, where `__bool__` comes first; `__eq__` and `__lt__` (`other` is the class itself, and `__eq__`
  may take `other: object` when it starts with `if not isinstance(other, C): return NotImplemented`, which is always false here, or returns `isinstance(other, C) and ...`; `==` through a base is rejected when a subclass has an `__eq__` of its own), used by `==`, `!=`, `<` and `>` (`a > b` is `b.__lt__(a)` where the class has no `__gt__`, and `a < b` is `b.__gt__(a)` where it has no `__lt__`, as CPython reflects it), by `in`,
  `index`, `count` and `remove` of a list of the class, by `==` of containers that hold it and by `list.sort()`;
  `__enter__` and `__exit__`, which a `with` calls, `__contains__` (`x in obj`), `__getitem__` (`obj[key]`, one key, which may change `self` as `defaultdict` does and may lend the item it returns), `__setitem__` (`obj[key] = value`) and `__delitem__` (`del obj[key]`), which may change `self`, and `__call__` (`obj(...)`, whose parameters
  may be `inout` or `own`); `__iter__` (`-> Iterator[T]`, usually a generator), which `for x in obj`, the loops of a comprehension
  and the builtins that loop over their argument, such as `list(obj)`, `sorted(obj)`, `max(obj)` and `", ".join(obj)`, call; and `__add__`, `__sub__`, `__mul__`, `__truediv__`,
  `__floordiv__`, `__mod__`, `__pow__`, `__matmul__`, `__and__`, `__or__`, `__xor__`, `__invert__`, `__neg__` and `__pos__` (`+obj`), whose result is whatever they return, their reflected
  forms `__radd__`, `__rsub__`, `__rmul__` and the rest, which `3 * v` calls when `int` has no way to take a `v` (the
  operands run in their written order), `__le__`, `__gt__` and `__ge__`, which `<=`, `>` and `>=` call and
  which are rejected for a class that has none of them and the other ordering methods, `__abs__`, `__int__` and
  `__float__`, which `abs`, `int` and `float` call (`__int__` returns `int` and `__float__` returns `float`), and
  `__del__` (`-> None`), which runs when the object is dropped, in the order the compiler drops the variables of
  a function, which is the order they were first assigned, as CPython clears them, and an object without a name is
  dropped as soon as the value made from it is ready, so `n += Guard().size()` runs it before `n` is stored, and `print(Guard().name)` or a loop over
  `Guard().names` copies the field first when it is a text, a tuple or a list, set or dict of such values, so a change
  `__del__` makes to that field is not seen. Two orders differ from CPython: an object without a name whose field holds
  lists or objects lives until its statement or loop ends, and when a later argument of a call raises, every object made
  for that call ends before the handler runs, where CPython keeps the `self` of the method that raised until the handler
  ends. An exception `__del__` raises is lost, as
  CPython prints and ignores it, and an object whose fields were moved out one by one never runs it. An
  operator on two objects calls the method as an ordinary method call, so a class with subclasses calls the method of
  the object's own class, and `obj += x` is `obj = obj + x`, for a variable, a field, a property with a setter and an item of a list, a dict
  or an object with `__getitem__` and `__setitem__`. `min` and `max` of such a class without `key=`, a chained
  comparison and a class with `__eq__` as a dict key or set item are rejected, and so
  is a class with a special method in an extension module that Python imports, because Python would not call it. A method that raises inside
  `print`, `str`, `list.sort()` or a container comparison raises there, as in CPython, and the text of an object is built
  before anything of it is written, so `print([a, b])` writes nothing when `b.__repr__` raises.
- A method may take one of the decorators `@staticmethod`, `@classmethod` and `@property`, beside `@abstractmethod`,
  `@override` and a decorator the program defines. `@staticmethod` has no `self` and is called as `Cls.m()` or `obj.m()`.
  `@classmethod` takes `cls`, the class whose copy of the method runs, so `cls(...)` builds
  one of that class. `@property` takes only `self` and is read as `obj.name`; a property cannot share its
  name with a field of its own class. `@name.setter` follows the
  property it sets, takes `self`, which it may change, and a value of the type the property gives, and returns None;
  `obj.name = value` calls it, as in CPython, where `obj` is a variable, a field or an item of a list or dict
  (`accounts[1].balance = 3`), and `__init__` may use a setter
  once every field is set. A subclass that
  redefines the property without a setter hides the setter of its base, and that is rejected, since CPython refuses
  the assignment there. `obj.n += 1` calls the property and then its setter. `@functools.cached_property` is rejected,
  because it writes its result into the object when it is first read, which a read-only borrow of `self` cannot do. An extension module
  gives Python callers a static method and a read-only attribute for each; a setter stays inside the module.
- `class Item(BaseModel):` with `from pydantic import BaseModel, Field` is a `@dataclass` class whose `__init__` takes the
  fields by keyword, as pydantic's does, and checks them when the object is built; the types need no check, because
  every argument already has the type of its field. `x: int = 0`, `Field(default=...)` and `Field(default_factory=list)`
  fill a missing keyword at each call with a new value, so `tags: list[str] = []` gives each object its own list, as
  pydantic copies it. `Field(...)` or `Annotated[T, Field(...)]` takes `alias`, `validation_alias`, `serialization_alias`,
  `title`, `description`, `examples`, `deprecated`, `exclude`, `frozen`, `gt`, `ge`, `lt`, `le`, `multiple_of`,
  `min_length`, `max_length` and `pattern`; a violated limit raises `ValidationError`, a `ValueError` whose text is
  pydantic's, `1 validation error for Item` with each field's message, `type`, `input_value` and `input_type` and
  the link to the error's page under the installed pydantic's version. A caught error has `error.errors()`, an `Any`
  that holds the list of dicts with `type`, `loc`, `msg`, `input`, `ctx` and `url`, and `error.error_count()`,
  `error.json()` and `error.title`. A field may have the name of a builtin, such as `bytes`, `type`, `id` or `list`; an
  annotation after a field with a default that names the same type, `date: date | None = None`, is rejected, because
  CPython reads the default there. Every limit, `pattern` included, is
  checked by the same rules when a model is built in the program and when it is read from JSON; a default that a call
  leaves out is neither checked nor passed to a validator, unless `validate_default=True`. `pattern` applies to `str`
  and `EmailStr` fields, and a `Decimal` field also takes `max_digits` and `decimal_places`. A limit, `pattern`, `title`, `description`, `alias` or `default` in `Field`, `Query`, `Path`,
  `Body` and the other markers of FastAPI, in `StringConstraints` and in `conint` and its kin is a literal or a module
  constant built from literals and operators, `ge=LOWEST` or `le=MAX * 2`, also one imported from a file of the
  program; `examples` and `json_schema_extra` may name a module-level list or dict of literals, and a plain default
  `limit: int = PAGE` shows its value in the OpenAPI document. `model_config =
  ConfigDict(...)` or a class keyword reads `extra` (`"ignore"`, `"forbid"` or `"allow"`), `frozen`, `populate_by_name`,
  `from_attributes`, `str_strip_whitespace` for `str` and `str | None` fields, `alias_generator` (`to_camel`,
  `to_pascal`, `to_snake`), `title` and `json_schema_extra`, a dict of literals that the OpenAPI schema of the model
  holds (`{"examples": [...]}`); an argument that names no field is rejected where pydantic ignores it, and an
  aliased field is set by its alias unless `populate_by_name` is on. `@field_validator("a", "b")` in `after` or `before`
  mode takes `cls` and the value, which has the type of the field, and returns it; `before` runs before the limits and
  `after` after them, and a `ValueError` or `AssertionError` in either becomes the field's error. `@model_validator(mode=
  "after")` reads the fields as `self.name` and returns `self` as its last statement; it runs once every field passed.
  `@computed_field` above `@property` is a property; it takes `alias=`, `repr=`, `title=`, `description=` and a
  `return_type=` equal to the annotation, and its value is written after the fields, read by `by_alias`, left out by
  `exclude_computed_fields=True` and `round_trip=True`, and listed in the `-Output` schema as a required, read-only
  property. `Field(init=...)` is read and ignored, as it is for a `BaseModel`. A model may extend a model, be generic
  (`class Page(BaseModel, Generic[T])`, `class IntPage(Page[int])`, `class Wrapped(Page[T], Generic[T])`, a
  `TypeVar(bound=BaseModel)`), and a generic model is used as `Page[Item]` in annotations, calls, `response_model=`
  and request bodies, named `Page[Item]` in `repr` and in errors and `Page_Item_` in the schema; `class Page[T]`
  (PEP 695) and a plain base class beside `Generic[T]` are rejected. A model may hold models and name itself
  (`children: list["Node"] = []`, `parent: "Node | None" = None`). `x.model_dump_json(by_alias=, exclude_none=, indent=,
  round_trip=, exclude_computed_fields=)`, with `include=` and `exclude=` as a set of names or a dict of names to
  `True`, a set or a dict, written as a literal, `"__all__"` taking a set or a dict for every item of a list, value of a dict or
  field of a model beside the ones it names; the names under a dict or an `Any` that holds an object are its keys, and a
  list has items only under `"__all__"`; a list position (`{0: ...}`) and
  `"__all__": True` are rejected; and
  `Item.model_validate_json(text)` read and write JSON as pydantic does, with its conversions, validators and error text, and `x.model_copy(update=u)`, with
  a dict display of string keys or any `Any` value, such as `x.model_dump()`, copies every field as `deep=True` does and sets
  the fields `u` names, without validating them, as pydantic does; a model with a list, dict or set field of
  `int`, `float`, `bool` or `str` that no statement of the program changes in place (`m.tags.append(...)`,
  `m.tags[i] = ...`, `m.tags += ...`, `m.tags` passed to a function other than a model, `len`, `sorted` and the
  like) shares nothing observable, so `deep=True` is not needed there; a model with an object field, or a list
  that the program changes in place, needs `deep=True`, because CPython's copy shares those fields and typethon never
  shares. `x.model_dump(by_alias=, exclude_none=, exclude_defaults=, exclude_unset=)` gives an `Any` with the
  fields as the JSON types; a model with a `set`, `tuple`, `bytes`, `datetime`, `date`, `time`, `timedelta`,
  `Decimal`, `UUID` or enum field, or a model that holds one, takes `mode="json"` and requires it, because the
  Python values of those fields are not JSON types. `Item.model_validate(x)` reads an `Any`, such as a dict display,
  as `model_validate_json` reads text, with its error text, and `Item(**x)` and `Item(a=1, **x)` read the `Any` and
  the keywords the same way, a key given twice raising `TypeError` as CPython does. `@field_serializer("a", "b")` on a
  method that takes `self` and the value and writes its return type, and `@model_serializer` on a method that takes only
  `self` and writes its return type, are the plain-mode serializers of pydantic: JSON, `model_dump_json`,
  `model_dump` and a route's answer write the field, or the whole model, as the method returns it, and the OpenAPI
  schema of the answer (`-Output`) follows the return type, with no `default`, as pydantic's does. `when_used` is
  `"always"` or `"json"`; a `"json"` serializer is skipped by `model_dump()`, which is `mode="python"`, and applies to
  `mode="json"` and to every answer. A subclass takes the serializers of its base, and the last one named for a field
  wins. `mode="wrap"`, a `return_type=` on these two decorators, `SerializationInfo`, `"unless-none"`, a serializer of a `RootModel` and a
  `model_serializer` together with `response_model_include` are rejected. `x.model_fields_set` is a `set[str]` of the
  fields the call gave and `model_copy(update=)` set; a program that reads it cannot assign a field of such a model,
  since pydantic would add the field to the set. `NAME = TypeAdapter(T)` at module level, where `T` is any type that a
  field may have, gives `NAME.validate_json(text)`, `NAME.validate_python(x)` (which takes an `Any`, as
  `Model.model_validate` does), `NAME.dump_json(value, indent=, by_alias=, exclude_none=, exclude_defaults=,
  exclude_unset=)` and `NAME.dump_python(value, mode=, by_alias=, ...)` with the conversions and error text
  of a field, the title of an error being the type as pydantic-core names it (`list[Item]`, `dict[str,int]`); the
  adapter is not a value, so `config=`, `Annotated` limits, other methods and a `TypeAdapter` made inside a function
  are rejected. `Item.model_construct(name=...)` stores its keywords
  without checking them, `Item.model_json_schema(mode=)` is the schema pydantic writes, made at compile time and
  read as an `Any`, and `Item.model_fields` is read only where its keys are, as in `list(Item.model_fields)`,
  `for name in Item.model_fields` and `"name" in Item.model_fields`. `dict` of
  pydantic v1, `use_enum_values`, `strict`, `revalidate_instances`, `coerce_numbers_to_str`, `InstanceOf`,
  `SkipValidation`, `WrapSerializer`, `WrapValidator`, `model_validator` in another mode, a validator that gets the raw
  input and the other `Field` arguments are rejected with their reason. `ConfigDict(str_to_lower=True)`,
  `str_to_upper`, `str_min_length` and `str_max_length` apply to each `str` and `str | None` field as pydantic does
  (strip, then the limits, then the case, then the validators; a `Field` limit replaces the one of the config), and are
  rejected for a field that holds `str` inside another type; a subclass keeps them. `validate_default=True` checks a
  default too, when the model is read from JSON and when it is built by a call. `extra="allow"` keeps the keys no
  field names in `model_extra` (also `__pydantic_extra__`), a `dict[str, Any]` that a call fills from its keywords that
  name no field and a JSON read from its undeclared keys, written after the fields; a subclass and its base agree on
  it, and a `RootModel` cannot allow extras. `validate_assignment=True` checks `m.x = v` and `m.x += v` with the checks of the field
  and raises `ValidationError`, leaving the field unchanged; a model with a `model_validator` is
  rejected. A model field of a class of the program that is no model, dataclass or enum needs
  `arbitrary_types_allowed=True`. A `@field_validator` takes `info: ValidationInfo`, where `info.data["x"]`,
  `info.data.get("x")` and `"x" in info.data` read the field `x` declared before the checked one, `info.field_name`
  is the field's name and `info.context` is `None`; `@field_validator("*")` checks every field.
  `PositiveInt`, `NegativeInt`, `NonNegativeInt`, `NonPositiveInt`, their `Float` forms, `conint`, `confloat`,
  `constr` (`min_length`, `max_length`, `pattern`, `strip_whitespace`), `condecimal` (the limits of `Decimal`),
  `Annotated[str, StringConstraints(min_length=, max_length=, pattern=, strip_whitespace=)]`, `conlist` and `conset`
  are the same limits as
  `Field(gt=0)` and the others, with the same errors, on a field's whole type or on `T | None`; inside `list[...]` or
  another union they are rejected, as are `strict=True`, `to_lower` and `to_upper`; outside a model, in a function
  signature, they are the plain type, as in CPython, and on a route parameter they are the `Query(gt=0)` of it.
  `SecretStr` holds a `str` that `print` and `repr` write as `**********` and `SecretStr('**********')` (`''` when
  empty), reads from a JSON string, writes as `"**********"` and gives the text from `get_secret_value()`; a model
  call that passes a text literal for such a field wraps it, and a text in a variable is wrapped with
  `SecretStr(text)`; its default is `SecretStr(...)` or `None`, and limits on it are rejected. A name that starts with
  `_` in a model body, as `_hits: int = 0` or `_log: list[str] = PrivateAttr(default_factory=list)`, is a private
  attribute: it needs a default, is not a field (not in `repr`, JSON or the schema), is set before the validators
  run, belongs to `==` as pydantic's does and may be assigned in a frozen model. `class Tags(RootModel[list[str]])`,
  or `RootModel[int]` with `root: int = Field(ge=0)`, is a model of one field `root`: `Tags(["a"])` or `Tags(root=[...])`
  builds it, `repr` writes `Tags(root=['a'])`, JSON is the value itself and an error has no `root` in its location.
  `Field(discriminator="kind")` on `Cat | Dog` or `Cat | Dog | None`, where every member has a `Literal` text field
  `kind`, reads the member its tag names and reports `union_tag_not_found` and `union_tag_invalid` with pydantic's
  text, and the errors of a member carry its tag in the location, as `pet.dog.bark`; the schema is `oneOf` with the
  `discriminator` mapping. A union without a discriminator is read as before, by pydantic's smart mode.
  `model_config = ConfigDict(val_json_bytes="base64", ser_json_bytes="base64")` reads a `bytes` field of JSON, in this model
  and in the lists and optionals it holds, from base64 (the URL-safe alphabet first, then the standard one) with
  `bytes_invalid_encoding` and the crate's message for bad input, and writes it as URL-safe base64 with padding; the schema
  adds `contentEncoding: "base64"`. `"hex"` is rejected, and a `bytes` field has `format: "binary"` only as a `File()`.
  `validation_alias=AliasChoices("a", "b")` reads the first of the keys a JSON object holds, reports an error at the
  key it read, writes the first one with `by_alias`, and a call `Model(b=...)` sets the field and reports an error
  at the key it was given, as it does for `populate_by_name=True`.
  `print(x)` writes `name='a' price=1.0` and
  `repr(x)` writes `Item(name='a', price=1.0)`, with computed fields last, as pydantic does; a
  frozen model's field cannot be assigned. A model's fields, limits, aliases and validators are what the OpenAPI and
  JSON stages read.
- `Annotated[T, AfterValidator(f), BeforeValidator(g), PlainSerializer(h, return_type=U, when_used="json")]` on a
  model field takes a function of the program, a one-parameter lambda or a method of `str` (`str.strip`, `str.lower`,
  ...), called as a `@field_validator("name")` of the mode `after`
  or `before` is: the `after` ones in the order written, and the `before` ones from the last to the first, as pydantic
  wraps each validator around the ones above it; `PlainSerializer` writes the field as `h` returns it, as a
  `@field_serializer` does, and its schema in `/openapi.json` has the type `return_type` or the return type of `h` and
  shows the field's default as `h` writes it, worked out at compile time, so a default is rejected there when `h` is not
  one `return` of literals, `str` methods and builtins over its value; a lambda in `PlainSerializer` needs
  `return_type=`. `Name = Annotated[str, AfterValidator(f)]` at module level is used as the whole annotation of a
  model field and nowhere else. `Field(repr=False)` leaves the field out of
  `repr(model)` and `str(model)`, `Field(json_schema_extra={...})` merges its literal keys into the field's schema, and
  `validate_by_name=True` is `populate_by_name=True`.
- `class Settings(BaseSettings):` with `from pydantic_settings import BaseSettings, SettingsConfigDict` is a model whose
  call reads its fields when the program runs, as pydantic-settings does: `Settings(a=1)` takes the keywords first,
  then the environment variables, then the `.env` files of `env_file` (a text or a tuple of texts, the later file
  winning, relative to the working directory), then the defaults, and the result is read as `model_validate` reads JSON,
  so a value has pydantic's lax conversions from text (`"8000"` to `8000`, `"yes"` to `True`) and a wrong one raises
  `ValidationError` with its text and `input_type=str`. The variable of a field is `env_prefix` and the field name,
  and for a field with `alias=`, `validation_alias=` or `AliasChoices(...)` the alias alone, with no prefix; names are
  compared without case unless `case_sensitive=True`, but a variable is found only when it is written in the case of
  the name, in upper case or in lower case, where pydantic-settings also finds `Path_Info`; `env_ignore_empty` skips an
  empty value. A `list`, `set`, `tuple`, `dict` or model field is read as JSON, and a text that is not JSON raises
  `SettingsError` (`from pydantic_settings import SettingsError`) with `error parsing value for field "tags" from source
  "EnvSettingsSource"` (`"DotEnvSettingsSource"` for the file); a field whose type is a union with such a type keeps the
  text instead. The default `extra` is `"forbid"`, so a key of a `.env` file that no field reads raises
  `extra_forbidden` as pydantic-settings does, and `extra="ignore"` skips it. A `.env` line is `KEY=value`,
  `export KEY=value`, `KEY='text'` or `KEY="text\n"` (with the escapes of python-dotenv), a value may hold `${NAME}`
  and `${NAME:-default}`, `#` starts a comment, and a key without `=` has no value. `_env_file=` and the other
  underscore arguments of the call, `env_nested_delimiter`, `secrets_dir`, `env_parse_none_str`, `env_parse_enums`,
  `settings_customise_sources`, `~` in a path, an `env_file_encoding` other than UTF-8 and a call with `**` are rejected.
  A function `@lru_cache def get_settings() -> Settings: return Settings()` works as a dependency, and `FastAPI(title=,
  summary=, description=, version=, openapi_url=, docs_url=, redoc_url=)` takes any expression, such as
  `settings.app_name`, `f"{settings.app_name} API"` or `"/docs" if settings.debug else None`, worked out once when the
  server starts (a description that is empty then is written as `""`, where FastAPI leaves it out; a url that is empty
  or `None` then is not served, as in FastAPI). The options of a middleware take one too. Any other option that reads a
  field of a `BaseSettings` object, `root_path` among them, is rejected, because its value is not known when the program
  is compiled.
- `import json` gives `json.dumps(x, indent=, ensure_ascii=, sort_keys=, separators=, default=)` and `json.loads(text)`. `x` is a `dict`
  with `str` keys, a `list`, a `str`, an `int`, a `float`, a `bool` or an `Any`; `indent` is an `int` or `None`, and
  the keywords are literals, `separators` being `(",", ":")` or `(", ", ": ")`, and `(",", ": ")` with `indent`;
  `default=` names a function, `str` or one of the program, that is called for each date, `Decimal`, `UUID`, `Path`, set,
  `bytes` or object written in the call, also inside its lists, dicts and comprehensions, where its type is known: a
  `list[date]` in a variable is written `[d for d in days]`, and an `Any` that holds such an object still raises
  `TypeError`; the text is `json.dumps`' own, with its separators, key order and `\uXXXX`
  escapes. `json.loads` gives an `Any`, and its error is a `ValueError` with the text of `JSONDecodeError`.
  `json.JSONDecodeError`, `json.dump`, `json.load` and the other keywords are rejected.
- `from pydantic import EmailStr, NameEmail` check an address with the syntax rules of `email-validator` 2.x as
  pydantic calls it without a DNS lookup (`check_deliverability=False`): an `EmailStr` is a `str` that a model or route
  reads, lower-cases after the `@`, and a text it refuses raises `ValidationError` with `value is not a valid email
  address: An email address must have an @-sign.` or another reason of the package, of type `value_error` with no
  documentation link, and `ctx` `{"reason": ...}` in a `422` answer. A name in front, `Fred <fred@example.com>`, is
  dropped; a `NameEmail` keeps it as `name` and `email`, writes `Fred <fred@example.com>` (the name in quotes when it
  holds `@`), `NameEmail(name='Fred', email='fred@example.com')` for `repr`, and takes `NameEmail(name, email)` in
  code. The schema is `{"type": "string", "format": "email"}` or `"format": "name-email"`. An `EmailStr` is a field
  alone, optional, the item of a `list` or a route parameter, body or answer; in a `set`, `dict`, `tuple` or another
  union it is rejected, and outside a model, in a function signature, it is the plain `str`. Non-ASCII addresses are
  read with these differences: no Unicode normalization (NFC is taken as given), the domain is folded with a table
  of the running CPython's lower case and the IDNA 2008 rules are the letter, digit and mark classes, without the
  bidirectional rule, so the text of an IDNA error may differ; an IPv6 address in brackets gives its reason in
  CPython's wording.
- `FilePath`, `DirectoryPath`, `NewPath`, `ImportString`, `Color`, `PaymentCardNumber`, `Strict*`, `AllowInfNan`,
  `FiniteFloat`, `Json`, `Base64*`, `ByteSize`, `PastDate` and the other date limits, `conbytes` are rejected at the
  import with their reason.
- `from pydantic import HttpUrl` (also `AnyUrl`, `AnyHttpUrl`, `AnyWebsocketUrl`, `WebsocketUrl`, `FileUrl`, `FtpUrl`,
  `PostgresDsn`, `CockroachDsn`, `AmqpDsn`, `RedisDsn`, `MongoDsn`, `KafkaDsn`, `NatsDsn`, `MySQLDsn`, `MariaDBDsn`,
  `ClickHouseDsn` and `SnowflakeDsn`) gives a value that holds the URL as the `url` crate normalizes it, which pydantic-core
  does: lower case scheme and host, the default port dropped, a `/` path added, percent encoding, punycode for a
  non-ASCII host, and IPv4 and IPv6 hosts in their canonical form. `HttpUrl("http://EXAMPLE.com:80")` is
  `http://example.com/`; a text pydantic rejects raises `ValidationError` with `Input should be a valid URL, ...`,
  `URL scheme should be 'http' or 'https'` or `URL should have at most 2083 characters`, and the same errors are
  `422` answers, `1 validation error` texts and `ctx` of a model or route that reads one. `scheme`, `username`,
  `password`, `host`, `port` (the default of the scheme when none is written), `path`, `query` and `fragment`,
  `unicode_host()`, `unicode_string()`, `encoded_string()`, `str(x)`, `repr(x)` (`HttpUrl('http://example.com/')`),
  `len(x)` and `==` (of the same class) work as pydantic's; `Annotated[AnyUrl, UrlConstraints(max_length=,
  allowed_schemes=, host_required=, default_host=, default_port=, default_path=)]` takes literals. A URL is a model
  field, an item of a collection or a route parameter, body or answer, and its schema is `{"type": "string",
  "minLength": 1, "format": "uri"}` with `maxLength` where the type has one (`multi-host-uri` for `PostgresDsn`,
  `MongoDsn` and `NatsDsn`). `query_params()`, `build()`, `hosts()`, ordering, hashing, `host` of a multi-host type
  (pydantic has none at run time) and `preserve_empty_path` are rejected, and a string is not accepted where a URL is
  expected: write `HttpUrl("...")`. `unicode_string()` keeps the user name and password, which pydantic 2.14 cuts. Hosts are folded with a table of Latin, Greek and Cyrillic letters and the
  full-width forms, not with the whole of UTS 46.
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
  and `split("")` raise the exception CPython raises there (`IndexError`, `ZeroDivisionError`, `ValueError`, `KeyError`,
  `MemoryError`), and an `int` result outside 64 bits raises `OverflowError`, so `except` catches each. One that no
  handler catches stops the program with `panic at line N` and exit code 101, with the message the CPython that runs
  typethon gives: `1 // 0` says `integer division or modulo by zero` under 3.11 to 3.13 and `division by zero` under
  3.14, and `chr(2**40)` raises `OverflowError` under 3.11 and 3.12. CPython would give a larger integer
  where this language raises; it never gives a wrapped one, as Swift traps on overflow. An exception unwinds as a Rust
  panic does: each function on the way out drops what it owns, so the program leaves no allocation behind before it
  prints the message. A size too large to compute, as in `[0] * 2**62`, raises `MemoryError`, and so does a list, dict or
  string that cannot grow; any other allocation the system refuses and running out of stack stop at once, as Rust aborts
  on both.
- Recursion stops only when the stack runs out, with `panic: stack overflow, the recursion is too deep` and exit
  code 101. CPython raises `RecursionError` at 1000 frames, so a program that recurses deeper than that runs here and
  fails under CPython. Freeing a long chain of objects, such as a linked list of a million nodes, never runs out of stack:
  past 100 nested objects the rest wait in a list, as CPython's trashcan holds them. `copy.deepcopy`, `==` and `repr` of
  such a chain do recurse.
- Output is buffered and written when the buffer fills and at exit. A write that fails stops the program with
  `panic: failed writing to stdout: Broken pipe` (or the system's reason) and exit code 101, as Rust's `print!`
  panics; CPython raises `BrokenPipeError`. A write interrupted by a signal is retried and a full non-blocking pipe
  is waited on, so the output is never cut short.
- `float` arithmetic and `math` functions follow IEEE 754 and never stop the program: `1.0 / 0.0` is `inf`,
  `0.0 / 0.0` and `math.sqrt(-1.0)` are `nan`. CPython raises an exception in these cases. The same holds for the
  other float functions of `math`: `math.log(0.0)` is `-inf`, `math.asin(2.0)` and `math.fmod(1.0, 0.0)` are `nan`,
  `math.exp(1000.0)` and an overflowing `math.pow` are `inf`, `math.log(8.0, 1.0)` is `inf`, `math.fsum` of an
  `inf` and a `-inf` is `nan` and of values whose sum overflows is `inf`. A negative tolerance of `math.isclose`
  is an argument error, not a float result, so it raises `ValueError` as in CPython. `1e300 ** 2` is `inf`
  where CPython raises `OverflowError`, and `(-8.0) ** 0.5` is `nan` where CPython gives a complex number.
- `print` and `str` of a `float` give CPython's `repr`, the shortest digits that read back as the same float and,
  among those, the closest. A normal float takes its digits from Raffaello Giulietti's Schubfach algorithm, which
  JDK 19's `Double.toString` uses, with its 617 powers of ten computed by the compiler from Python's exact integers;
  a subnormal float tries each length from one digit up with `snprintf` and `strtod`, because JDK states Schubfach
  with at least two digits, and CPython prints the smallest subnormal as `5e-324`.

## Several files

A program may be several files, as every package is. The file given to `typethon` is the entry. When its folder has no
`__init__.py`, CPython runs it as a script and finds the other files in that folder; when it does, the entry is the
module `pkg.entry` of that package, found from the folder above the top package, as `python -m pkg.entry` and
`uvicorn pkg.entry:app` find it, so `app/main.py` of a package `app` may write `from app.models import Item` and
`from .routers import items`. The imports read are `import mod`, `import mod as m`, `import pkg.mod`,
`from pkg.mod import name as other`, `from . import mod`, `from .mod import name` and `from ..mod import name`, with a
package that has an `__init__.py` or a folder that has none, and a name a package re-exports with its own import. Each
file is read once, when CPython would run its imports, one statement at a time, and every file is joined into one
program in that order, so a function, class, constant or module value of one file is used by another as if it stood in
it, and the order in which module values are built is the order CPython runs the files. Each file keeps its own names:
two files may define the same function, class or constant, and a message, a `repr` and a stub show each as it was
written. A name a file uses without defining or importing it is rejected when another file defines it, as CPython would
raise `NameError`, and a rejected program names the file each error is in, with `file` in the JSON output and `--fix`
writing each fix to its own file.

- A web program works over its files: the app, its routers, `include_router(items.router)`, the dependencies and the
  models may each be in a file of their own, and the route, schema and operation names are the ones written.
  Imports of modules that are not files of the program are joined into one list, so one local name imported as two
  different things in two files, such as `Path` from `pathlib` in one and from `fastapi` in another, is rejected.
- Imports that cycle are accepted when CPython accepts them: `import ping` and `import pong` in each other, used only
  inside functions. A `from a import name` that CPython runs before `name` is defined, such as one in a cycle, is
  rejected as CPython raises `ImportError` there.
- `if TYPE_CHECKING:` may hold imports only. What it imports is a type in annotations under
  `from __future__ import annotations` and in quoted annotations, and a name CPython would not have at run time.
- `__all__` limits what `from mod import *` brings in, as in CPython; without it, a star import brings every name that
  does not start with `_`.
- A script entry cannot import itself by name and a relative import in it is rejected, as CPython rejects one in a
  script. An import of a file of a package needs the folder above the package, which is where the compiler looks.
- A docstring at the top of any file is accepted and does nothing, and `if __name__ == "__main__":` runs only in the
  entry; the guard of another file is left out.
- An extension module of several files is built from the entry as `NAME.py`: the functions and classes it makes
  visible to Python are the entry's, and the files it imports are compiled into it, so two modules built from the
  same files hold distinct classes.
- Two classes of the same name in two files are different classes, and a web program with two such models gives the
  names of their schemas as one, so it is rejected until one is renamed.

`tests/run/projects` holds one program for each of these and `tests/ui/projects` one rejected program for each error.

## Regular expressions

`import re`, `import re as regex` and `from re import compile` give the functions below. A pattern that is a string
literal, a module constant (`PATTERN = re.compile(r"...")`, `TEXT = r"..." + r"..."`) or a local variable assigned once
from either, with `flags` of `re.I`, `re.M`, `re.S`, `re.X`, `re.A`, `re.U` or `|` of them, is compiled before the program
runs, with CPython's own parser, and one CPython rejects is a compile error that carries CPython's message. Any other
`str`, such as a line of a settings file or `rf"\b{re.escape(word)}\b"`, and any other `int` of flags, is compiled when
the call runs, to the same steps for the same matcher. `re.L`, `re.T` and `re.DEBUG` are rejected.

- `re.compile`, `re.match`, `re.fullmatch`, `re.search`, `re.finditer`, `re.findall`, `re.split`, `re.sub`, `re.subn`
  and `re.escape` work as in CPython on the text's code points, so `start`, `end` and `span` count characters. A
  `Pattern` takes `match`, `fullmatch`, `search`, `finditer` and `findall` with `pos` and `endpos`, `split`, `sub` and
  `subn`.
- A bad pattern text raises `re.error` (`re.PatternError`) where it is compiled, with CPython's message in `str(e)` and
  its `msg`, `pattern`, `pos`, `lineno` and `colno`. Each call with a text compiles it again, because typethon keeps no
  hidden cache: write `p = re.compile(text)` once before a loop.
- `re.error` also stops a pattern text that CPython accepts and the matcher does not: a back reference with
  `IGNORECASE`, `\N{...}`, a count above 2147483646, groups nested more than 250 deep, more than 100000 characters, and
  a pattern that compiles to more than 100000 steps. So compiling a hostile pattern takes a bounded stack and memory.
- A `re.Pattern[str]` whose text the compiler cannot see, which was compiled at run time or came in as an argument, has
  one type for every number of groups. Its `findall` gives `list[str]` and raises `re.error` when the pattern has more
  than one group, where CPython gives tuples: loop over `finditer` and read `m.groups()`. Its `split` gives `list[str]`
  and raises `re.error` when a group took no part, where CPython gives `None`. A group number that the pattern does not have
  raises `IndexError`, as in CPython.
- For a pattern the compiler can see, `findall` gives `list[str]` with at most one group and a list of tuples with one
  `str` for each group with more, `list[tuple[str, str]]` for two, with `""` for a group that did not take part, so
  `for key, value in P.findall(text)` and `dict(P.findall(text))` work; where the loop variable is itself looped over or
  joined, as in `"".join(t) for t in P.findall(text)`, it is a `tuple[str, ...]`. Its `split` gives `list[str]` when
  every group takes part in every match, or there is none, and `list[str | None]` otherwise.
- `sub` and `subn` take a template with `\1` and `\g<name>`, or a function or lambda of the `Match`, and `subn` gives
  `tuple[str, int]`. A literal or constant template for a pattern the compiler can see is checked at compile time; any
  other is read when the call runs and raises `re.error` or `IndexError` as in CPython.
- An empty match is found as CPython 3.7 and later find it: `re.sub("x*", "-", "abxd")` is `-a-b--d-`, an empty match
  next to a non-empty one counts, and `split`, `findall` and `finditer` agree.
- A `Match` has `group`, `groups`, `groupdict`, `start`, `end`, `span`, `m[k]`, `lastindex` and `lastgroup`. `group()`
  and `group(0)` give `str`. A group that takes part in every match gives `str`, so `int(m.group(1))` needs no test: one
  that is not optional (`?`, `*`, `{0,n}`), not under a repeat that may run zero times, not in one branch of `|`, not in
  a conditional group and not in a negative look-around. Any other group gives `str | None`; test it with `is not None`.
  The compiler knows the pattern of a match held in a variable by following its assignments, `:=`, loops over
  `finditer`, and the calls that pass it to a function or give a function to `sub`; where it does not, as for a match
  returned by a function, stored in a field or made by a `re.Pattern[str]` parameter or a pattern compiled at run time,
  and for a parameter that also takes such a match, every group but 0 is `str | None`.
  For a known match `m["name"]` works, `m.group(1, 2)` gives a tuple, `m.groups()` gives a tuple of known length, so
  `key, value = m.groups()`, `y, m = map(int, m.groups())` and `f(*m.groups())` work, and `m.groups()` in a loop or
  given to `join`, `list` or `map` gives a `tuple[str, ...]`, or `tuple[str | None, ...]` when a group may be missing.
  `m.groupdict()["name"]`, and a variable that holds `m.groupdict()` and is only read by key or looped over, hold `str`
  values when every named group takes part in every match. For other matches `"name"` is allowed in `group`, `start`,
  `end` and `span` only as a literal or a constant, and `m["name"]` is rejected. `expand`, `string`, `re`, `pos`,
  `endpos`, `regs`, `Pattern.scanner`, `groupindex` and `re.purge` are not available.
- The matcher supports groups, named groups, non-capturing and scoped flags, alternation, greedy, lazy and possessive
  repeats, atomic groups, `^ $ \A \Z \b \B`, back references without `IGNORECASE`, look-ahead, look-behind of a fixed width,
  and conditional groups `(?(1)a|b)`. A repeat has the empty-iteration rule of `sre`. The search keeps its state in
  two arrays on the heap, never in recursion, and stops with a `MemoryError` after four million pending choices.
- A pattern such as `(a+)+$`, for which CPython's time doubles with each character of a text that does not match, takes
  time in proportion to the length of the text here, with the same matches and groups. The matcher backtracks as `sre`
  does until it has taken more steps than the pattern has words times the text has characters, then starts that attempt
  again and remembers which states failed. What it remembers takes at most 256 MiB, and a search that needs more raises
  `MemoryError`; a counted repeat of a group, such as `(?:ab?){2,1000}`, needs one state for each count. A pattern with a
  back reference, a conditional group, a look-around, an atomic group or a possessive repeat takes as long as in
  CPython, and so does one whose counts multiply to more than two billion states.
- `\B` on an empty string follows the CPython that builds the program (a match from 3.14, none before).

## Command line programs

`import argparse` (or `from argparse import ArgumentParser`) reads a parser when the program is compiled, as `re` reads a
pattern. The compiler runs the `argparse` of the CPython it runs on over the calls it finds, so CPython checks them and
supplies the defaults, the destination names, the help, usage and version texts, and the program parses the command line
at run time with typethon code that follows `argparse.py`. A parser is built by statements at the top level, in `main()`
or in a helper that ends with `return parser`, and every option is written out: text, numbers, truth values, lists, the
names of module constants, `argparse.SUPPRESS`, `OPTIONAL`, `ZERO_OR_MORE`, `ONE_OR_MORE` and a formatter class. A value
computed at run time is rejected as `unsupported-syntax`. A parser is used only through its methods: it is not stored in
a list, passed as an argument or returned from anything but a builder helper.

- `ArgumentParser(prog=, usage=, description=, epilog=, formatter_class=, add_help=, allow_abbrev=, argument_default=)`,
  `add_argument` with `action` (`store`, `store_const`, `store_true`, `store_false`, `append`, `count`, `help`,
  `version`, `argparse.BooleanOptionalAction`), `nargs` (`"?"`, `"*"`, `"+"`, a number, `argparse.PARSER` of sub-commands),
  `const`, `default`, `type`, `choices`, `required`, `help`, `metavar`, `dest` and `version`, `add_mutually_exclusive_group`,
  `add_argument_group`, `add_subparsers(dest=, required=, title=, description=, help=, metavar=)` with `add_parser(name,
  help=, aliases=, ...)` and `set_defaults`. `type` is `int`, `float`, `str`, `Path` or a function of the program with one
  `str` parameter and a return annotation of `int`, `float`, `str` or `bool`, which may raise `ValueError`, `TypeError` or
  `argparse.ArgumentTypeError`.
- `parser.parse_args()` reads `sys.argv[1:]` and `parser.parse_args(list)` the list. It gives an object of a class the
  compiler writes with one typed field per destination: `args.count` is an `int`, `args.name` a `str`, `args.files` a
  `list[str]`, and a field with no default and no `required` is `T | None`. `parser.error(message)`,
  `parser.exit(status=0, message=None)`, `parser.print_help()`, `parser.print_usage()`, `parser.format_help()` and
  `parser.format_usage()` work as in CPython,
  and an error prints the usage, `PROG: error: MESSAGE` and exits with 2, `--help` and `--version` print and exit with 0.
  `parser.error` and `parser.exit` never return, so the path of the caller ends there.
  A destination that one sub-command gives as an `int`, `float`, `str` or `bool` and another as the same type or `None`
  is `T | None`, and plain `T` where the program knows the command: under `if args.command == "add":`, `in ("add", "a")`,
  `case "add":`, and in a function `set_defaults(func=add)` names.
  `args: argparse.Namespace` in a signature names that class, when the program has one parser. `set_defaults(func=cmd)`
  with a function of the program makes `args.func(args)` call it, as long as the call is written so.
- The scan is `argparse`'s own: `--opt=value`, `-ovalue`, clusters such as `-vvx`, `--` , negative numbers, prefixes of
  long options when `allow_abbrev` is true, `nargs` matched as its patterns do, mutually exclusive groups, required
  arguments, `choices`, and the messages of each error.
- The help, usage and version texts are made when the program is compiled, with `COLUMNS=80` and no colors, so they are
  wrapped at 80 columns wherever the program runs, as CPython does on a terminal of that width. A parser without `prog=`
  shows the name of the program as `os.path.basename(sys.argv[0])` does, which wraps the usage as the program's name
  does at run time only when it is as short as the placeholder; give `prog=` for text that must not change.
- Differences: the fields of a sub-command that was not chosen hold their defaults, where CPython has no attribute, so
  `print(args)` shows all of them; a `type=` function is called once per value, and an error of one is reported when the
  value is read, in the order the values appear. Rejected with a reason: `parse_known_args`, `namespace=`, `parents=`,
  `argparse.FileType`, `nargs=argparse.REMAINDER`, `append_const`, `extend`, `argparse.SUPPRESS` as a default, a float
  `type` with an int default, two arguments of one parser with one destination, and two parsers whose destination has
  two types that differ by more than `None`.

## Web programs

A module with `app = FastAPI(...)` is a server: the names of `fastapi`, `starlette` and `uvicorn` are known to the compiler
as `math` is, and routes, parameters and dependencies are worked out at compile time. It answers with the bytes FastAPI
answers with: `tests/web` runs each program under both and compares status, headers and body, `/openapi.json` and the
documentation pages included. Anything outside the lists below is rejected with an error that names it.

- `FastAPI(...)` takes `title`, `summary`, `description`, `version`, `openapi_url`, `docs_url`, `redoc_url`,
  `openapi_tags`, `servers`, `terms_of_service`, `contact`, `license_info`, `dependencies`, `responses`, `lifespan`,
  `default_response_class`, `generate_unique_id_function`, `root_path` and `root_path_in_servers`, and
  `APIRouter(...)` takes `prefix`, `tags`, `dependencies`, `responses`, `deprecated`, `include_in_schema`,
  `default_response_class` and `generate_unique_id_function`, beside the options the items below add; texts, numbers and
  dicts are literals or module constants, except the texts and urls that `FastAPI(...)`
  may read from a `BaseSettings` object. A tag may be a member of an `Enum`, a
  `responses` key a number or a string such as `"default"` and `"4XX"`, and a dict display may spread another with
  `**`. A `generate_unique_id_function` is a function of the route whose one `return` reads only `route.name`, `path`,
  `path_format`, `tags`, `summary`, `operation_id`, `methods` and `deprecated` and string methods; it is worked out at
  compile time and wins in the order route, `include_router`, router, app. `app.include_router(router, ...)` copies
  the routes the router holds at that line, and the tags, dependencies and responses of the app, the `include_router`
  call, the router and the route are merged in that order, as FastAPI merges them.
  The `url` of `contact`, `license_info` and `externalDocs` and the `email` of `contact` are written as pydantic normalizes
  them (`https://Example.com` becomes `https://example.com/`); a URL that is not `http`, `https`, `ws`, `wss`, `ftp` or
  `mailto`, one with a user name or a host outside ASCII, and an address outside ASCII are rejected.
- A program may declare several `FastAPI` apps. The one that `uvicorn.run(...)` names serves, else the one no other app
  mounts, else the one called `app`; every other app must be mounted, in the served app or in an app it mounts.
  `app.mount("/sub", sub)` takes a text path (empty, or starting with `/`, with `{name}` and `{name:int}` parameters, at
  most seven) and an app declared above it, and puts it among the routes of `app` where the call stands, so the first of
  the routes and mounts that matches the path answers, as in starlette. A request under the prefix goes to the sub-app,
  which answers its own 404, 405 and slash redirect with its own `exception_handler`s, dependencies, `title`, `servers`
  and documentation options: its `/openapi.json`, `/docs`, `/docs/oauth2-redirect` and `/redoc` sit under the prefix and
  its document names the prefix in `servers`, as FastAPI does from the `root_path` of the request. `request.scope["root_path"]`
  is the prefix, `request.url` the whole path, `request.base_url` the root of the served app, and `request.path_params`
  holds the parameters of the mount path before those of the route. One app may be mounted at several paths; mounts nest
  four deep. Rejected: an app mounted in itself, a mounted app's `lifespan` or `on_event` (starlette's `Mount` runs none),
  a `root_path` on a mounted app, `request.app.state` in a program of several apps, a `servers` list on an app mounted at a path with parameters, and any `request.scope[...]` key other than `root_path`,
  `path`, `method`, `type` and `scheme`.
- `@app.get`, `post`, `put`, `patch`, `delete`, `head`, `options`, `trace`, `api_route(methods=[...])` and
  `app.add_api_route(path, function, ...)` take `status_code` (a number or `status.HTTP_...`; `status.WS_...` is the close code it names), `summary`,
  `description` (else the docstring), `response_description`, `operation_id`, `tags`, `dependencies`, `responses`,
  `deprecated`, `include_in_schema`, `name`, `callbacks`, `openapi_extra`, `response_model` with its `_exclude_none`, `_exclude_unset`,
  `_exclude_defaults`, `_by_alias`, `_include` and `_exclude` options, and `response_class` of `JSONResponse`,
  `HTMLResponse`, `PlainTextResponse`, `RedirectResponse`, `Response` or a class an item below describes.
- `@app.webhooks.post("name")` (and the other methods) on a function with a model body adds an entry under `webhooks` of
  the OpenAPI document, and `callbacks=router.routes` of a router that only holds such functions adds `callbacks` to the
  operation; neither function runs. `openapi_extra` is merged into the operation last, as FastAPI does.
- A route's `return` writes the answer, so it may give a parameter, a module value, part of either, a `Response` or any
  value of the return type without a copy, and each `return` of a route without a return type may give another type.
  When the return type or `response_model` names models, the value may be another model, a list, an optional or a
  `dict[str, ...]` of them, as FastAPI validates the value against the model: the answer is the value written as JSON
  and read as the model, so `UserInDB` returned for `UserOut` loses the fields `UserOut` lacks, and
  `response_model_exclude_unset` sees the fields the value held. A route with `response_model=M` and no return type may
  return a dict display or any value that fits `M`.
- A parameter is classified as FastAPI classifies it: a name in the path is a path parameter, a scalar or a list of
  scalars a query parameter, a model, `dict`, `set` or a `list` of models a body, `UploadFile` a file, and
  `Annotated[T, Query(...)]`, `Path`, `Header` (underscores become hyphens), `Cookie`, `Body(embed=True)`, `Form`,
  `File`, or the same call as the default says otherwise; `Query`, `Header`, `Cookie` and `Form` also fill a model from its
  fields. An alias such as `UserDep = Annotated[User, Depends(current)]` stands for what it names. Several bodies are read
  under their names. `Query`, `Path`, `Header`, `Cookie` and the body markers also take `include_in_schema=False`,
  which leaves a parameter out of `/openapi.json`, and `openapi_examples={"name": {"summary": ..., "value": ...}}`,
  which the document shows as the examples of the parameter or of the body. A `list` cookie is one value, as in FastAPI,
  where a `list` query parameter, header or form field takes every occurrence. A `Header` model reads each field from
  the header of its name with hyphens, reports a violation under that name, and a model with `extra="forbid"`
  rejects every other header. `Form(discriminator="kind")` on `Person | Company` or `Person | Company | None` reads the
  form fields into the member its tag names (a nullable one is `None` when no field of any member is sent), reports
  `union_tag_not_found` and `union_tag_invalid`, and lists the body in `/openapi.json` as FastAPI does, with `oneOf` and the
  `discriminator` mapping. `FastAPI(max_body_size=N)` (also on `APIRouter(...)`, `include_router(...)` and a route, the
  innermost wins) answers a body over `N` bytes with 413 `{"detail": "Content Too Large"}` where the route reads a body,
  and with a plain 413 where it does not and the `Content-Length` is over `N`; `form_limits={"max_fields": 1000,
  "max_files": 1000, "max_part_size": 1048576}` merges per key and ends a form over a limit with 400 and starlette's text.
  A mounted app does not inherit the limit. The server takes at most 256 MiB of body and answers 413 above that. The
  bodies of all connections together take at most a quarter of the memory of the machine, or of the container when its
  cgroup (v1 or v2) allows less: one that does not fit is answered with 503, and its connection closes. A request whose
  head takes more than 30 seconds, or whose body falls 30 seconds behind a rate of 500 bytes a second, is cut off. A body
  that is over the limit of its route, or over 64 KiB for a path or method no route has, is answered from the head or the
  chunk that goes over, before the rest is read, and the connection closes; a program that has middleware or
  exception handlers and reads a body with `await request.body()` or `await request.json()` outside its route functions
  gets the whole body first. Errors are
  collected in FastAPI's order (dependencies, path, query, header, cookie, body) into the 422 body. An `int` is 64 bits
  wide, so a larger number in a request is an `int_overflow` error, and a `\\ud800` escape without its pair is invalid
  JSON, because a `str` holds only text UTF-8 can write.
- `Depends(f)`, `Depends(instance)` of a module constant whose class defines `__call__`, `Security(f, scopes=[...])`, `Annotated[C, Depends()]` for a class and `dependencies=[...]` run in
  FastAPI's order, each function once per request unless `use_cache=False`. `Depends(f, scope="lifespan")` (on the app, a
  router, a route or a parameter) runs once at startup, before the app's own `lifespan`, in the order FastAPI solves it
  (the dependencies of the app, then of each route, a dependency's own lifespan dependencies first), and each request
  reads the value it gave; a `yield` runs its end at shutdown. Its parameters are lifespan dependencies too, it takes
  no `use_cache=False`, no override, and a mounted app cannot have one, because Starlette never runs that app's
  lifespan. A `def` or `async def` that yields once is
  written into the route around the rest of it, as `with` would hold it, so what follows the `yield` runs after the
  handler and an exception of the handler is raised at the `yield`. As in FastAPI, it runs after the answer is sent and
  after the background tasks, so an exception there is only logged, and with `Depends(f, scope="function")` it runs before
  the answer is sent. A dependency that yields cannot use one with `scope="function"` unless it has that scope too, and
  one with `scope="function"` comes after those without it, both compile errors. In a mounted app with middleware of its
  own, and under a middleware that reads the request after `call_next` in a program that uses `request.state` or a
  session, the code after the `yield` still runs before the answer is sent. One dependency under two parameters is one
  object under both names, neither of which the route gives another value. A dependency may leave out its return type, as
  any function may: the route takes the type its `return` gives, or `yield` for a generator, and `None` when it gives
  nothing. A route parameter without a type is a `str` (or the type of its default literal), `commons=Depends(C)` of a
  class `C` is a `C`, and an exception handler's `request, exc` take `Request` and the exception class its decorator
  names, `HTTPException` for a status. A bare `dict` or `list` in a model field, parameter or return type is
  `dict[str, Any]` or `list[Any]`, as in FastAPI. An empty `{}` that `update` first fills takes the type of that
  argument. A cached function (`@lru_cache`, `@cache`) leaves out its return type when every `return` is the same
  class call or literal.
  The callee is a function, a class, an instance of a program class that has `__call__` (`Depends(pager)`) or a method of
  such an instance (`Depends(scale.scaled)`); a method that yields is rejected. `app.dependency_overrides[f] = g` and
  `app.dependency_overrides = {f: g}` at the top of the module replace `f` by `g`, a function, class or instance of the
  program: `g` takes its own parameters from the request, `f` stays in `/openapi.json`, the cache key stays `f`'s, and `g`
  may not read a body.
- `app.state.x`, `request.app.state.x` and `request.state.x` are typed fields: the type is the one written in
  `app.state.x: T = v` or the type of the first assigned value (a literal, an f-string, a program class, a call of a
  function with a return type), and a value that gives none (`[]`) asks for the annotation. A field that is never assigned is
  an error. `app.state.x` is assigned at the top of the module, before the `yield` of the lifespan, at the top of a startup
  handler or in a handler; a read that no such assignment precedes in every run raises `AttributeError("'State' object has
  no attribute 'x'")`, a 500 as in FastAPI. `request.state.x` is assigned in a dependency or handler and read later in the
  same request. A lifespan yields its state as `yield {"db": db}`, read as `request.state.db`; a request only reads it.
  Fields are not deleted, and the state object itself is not a value.
- `FastAPI(root_path="/api")` serves each route at the path with or without the prefix, as FastAPI does, puts `/api` first in
  `servers` of `/openapi.json` unless `root_path_in_servers=False` or the list names it, points the documentation pages
  at `/api/openapi.json`, and `request.base_url` ends in `/api/`. The root starts with `/` and does not end with it.
- `Request` has `method`, `url`, `base_url`, `headers`, `query_params`, `path_params`, `cookies`, `client`,
  `await request.body()` and `await request.json()`, which reads the type of the variable it is assigned to. A
  `response: Response` parameter takes `status_code`, `headers[...]`, `headers.append`, `set_cookie` and `delete_cookie`; its
  `status_code` is `None` until it is set, as in FastAPI, while that of any other response is an `int`, 200 where none was
  given. `Response`, `JSONResponse`, `PlainTextResponse`, `HTMLResponse` and `RedirectResponse` calls take their content,
  `status_code`, `headers` and `media_type`. `HTTPException`, a class based on it, `RequestValidationError` (with `exc.errors()` and `exc.body`), `@app.exception_handler(E)`
  and `http_exception_handler` and `request_validation_exception_handler` of `fastapi.exception_handlers` work as in FastAPI; the 404, 405 with `Allow`, slash redirect and 500 answers are
  starlette's. `starlette.exceptions.HTTPException` is the base of FastAPI's: a handler for it answers the router's own 404
  and 405 too, and a handler for FastAPI's `HTTPException` answers only what the program raises. A route without a
  return type writes what a variable holds as `jsonable_encoder` and `json.dumps` do (a `Decimal` as a number, a `NaN` or
  infinity as a 500), and one with a return type writes it as pydantic does. An `{n:int}`, `{x:float}` or `{u:uuid}`
  convertor gives the parameter that type, so a `str` parameter there is a 422.
- `jsonable_encoder(value)` gives a copy of a value of `int`, `float`, `bool`, `str`, list and dict types, which
  `JSONResponse` writes, and an `Any` that holds the JSON of a model, a dataclass object, an enum member or a list, set,
  tuple, dict or optional of them, as `model_dump(mode="json", by_alias=True)` writes a model, so `items[item_id] =
  jsonable_encoder(item)` stores a dict in a `dict[str, Any]` and `return jsonable_encoder(item)` answers what FastAPI
  answers; its options are rejected, because they change what is written.
- `BackgroundTasks.add_task(f, ...)` keeps the arguments and runs `f` on the event loop after the answer, `lifespan=` and
  `@app.on_event("startup")` and `("shutdown")` run around the server, and `uvicorn.run(app, host=, port=, log_level=,
  access_log=)` under the `__main__` guard gives the defaults of the program's command line.
- A handler runs on the event loop, whether `def` or `async def`; FastAPI runs a `def` in a thread, which shows only when it
  blocks.
- `fastapi.security` is written as in FastAPI: `OAuth2PasswordBearer(tokenUrl=...)`, `OAuth2AuthorizationCodeBearer`,
  `HTTPBearer`, `HTTPDigest`, `HTTPBasic(realm=...)` and `APIKeyHeader`, `APIKeyQuery` and `APIKeyCookie`, each assigned to
  a module name and used as `Depends(name)` or `Security(name, scopes=[...])`, with `scheme_name`, `description`,
  `auto_error` and the options of its class as literals. A missing or wrong credential is the 401 answer `Not
  authenticated` with FastAPI's `WWW-Authenticate` (`Bearer`, `Digest`, `Basic` or `Basic realm="..."`, `APIKey`), or
  `None` with `auto_error=False`; a `HTTPBasic` header that is not base64 of `user:password` is a 401 either way. `HTTPBearer`,
  `HTTPDigest` and `HTTPBasic` give `HTTPAuthorizationCredentials` or `HTTPBasicCredentials`, a scheme may be written
  inside `Depends(...)`, and a class of the program may extend one of these classes and define only
  `make_not_authenticated_error(self)` as `return HTTPException(...)` that does not read `self` (its name is then the
  scheme's name in `/openapi.json`, as FastAPI uses the name of the class), and `OAuth2PasswordRequestForm`
  and `OAuth2PasswordRequestFormStrict` read the form of the token route with `scopes` split as FastAPI splits it. A
  `SecurityScopes` parameter of a dependency holds the scopes of every `Security` on the way down to it, a dependency
  that uses scopes runs once for each set of scopes, and `/openapi.json` lists the schemes under `securitySchemes` and
  the scopes of each operation. A scope has no space in it. `OpenIdConnect(openIdConnectUrl=...)` gives the whole
  `Authorization` header as a `str` and lists an `openIdConnect` scheme; `HTTPBase(scheme=...)` gives
  `HTTPAuthorizationCredentials` of any scheme word, answers a 401 with the scheme word in title case, and lists an `http`
  scheme. A scheme that is not in this list is rejected.
- `StreamingResponse(content, status_code=, headers=, media_type=)` takes a call of a generator or async generator of
  the program (a function of the module, one nested in the route function, a method, or a variable assigned from such a
  call or annotated `AsyncIterator`), a list or any iterable of `str` or `bytes`. Written as `return
  StreamingResponse(...)` in a route function, it streams as starlette does: the head is sent first, then each chunk as
  the generator makes it (a chunk of a generator that waits arrives when it is made, so an endless feed answers), then
  the end. The answer is chunked for an HTTP/1.1 client and, without a `content-length`, raw until the connection
  closes for an HTTP/1.0 client; a `content-length` in `headers` is counted, and data beyond or short of it ends the
  answer with an error as h11 does. The generator runs in the frame of the route, so a dependency that yields is still
  open while it runs and a background task starts after the last chunk. A client that leaves cancels the generator at
  its next `await`, so its `finally` runs, and `await request.is_disconnected()` is true after that; a slow client holds
  the generator back once 64 KiB are unsent. An exception inside the generator after the head was sent ends the
  connection without the closing chunk. A `return` inside `try` or `with` is left first, and then the stream runs, as
  CPython sends the response after the function returned; this holds for one such `return` outside a loop, and any other
  stays collected. The response may also be kept in a variable and returned later (`response = StreamingResponse(...)`,
  then `response.headers[...] = ...`, `response.status_code`, `response.media_type`, `response.set_cookie(...)`, and
  `return response`), when the name is assigned once, is used for nothing else and every `return` of it is outside
  `try`, `with` and loops; a `return a if c else b` where a branch is a `StreamingResponse`, and `return helper(x)` of a
  top-level function whose body is one `return StreamingResponse(...)` (its parameters used once each, and called with
  arguments that make no call) stream the same way. Several guarded returns of streams, a helper of any other shape, an
  exception handler's stream and a stream returned from an `except` or `finally` are collected before anything is sent:
  the answer is one chunk, a generator that raises gives a 500 instead of a cut answer, and a stream that never ends is
  not supported. `sse_starlette` is rejected; write a route that yields with `EventSourceResponse`, as below.
  With middleware the stream is live too: the layers run when the route reaches its head, change its status and
  headers, and the head is sent when the outermost layer returns that response; the chunks follow from the route, which
  runs on after the layers have returned, so a client that leaves, a slow client, `HEAD`, a declared `content-length`,
  an exception in the middle of the stream and a kept connection behave as without middleware. An exception the route
  raises before its head reaches the layers as it does for any answer, and a layer that returns a response of its own
  (or raises) drops the route, closing its generator and dependencies. A user middleware that reads the request after
  `call_next` returns cannot see what the route does after its head, so when the program keeps `request.state` or a
  session, a stream stays collected if any user middleware mentions `request` after `call_next` other than as its
  argument or as the attribute base of a read before it. A layer that reads or changes `response.body` or the body
  iterator of a streamed response is not supported.
- A route function that yields is streamed as FastAPI 0.168 streams it, one item at a time as the generator makes it, with
  the head sent first. Without `response_class`, each item is validated as the item type of `-> Iterable[Item]`,
  `Iterator`, `Generator`, `AsyncIterable`, `AsyncIterator` or `AsyncGenerator` and written as one compact JSON line of
  `application/jsonl`; with no annotation the item is written as `json.dumps` writes it, after a model or a dict is
  made JSON, with a space after `,` and `:` and `\uXXXX` for non-ASCII. `/openapi.json` lists `itemSchema` of the
  item type (`{}` with no annotation). A `response_model` makes the item untyped, as in FastAPI, and
  `response_model_include` and `response_model_exclude` are rejected. `response_model_by_alias`,
  `response_model_exclude_unset`, `response_model_exclude_defaults` and `response_model_exclude_none` apply to each item.
  An item that is not the item type is an error at compile time; a dict for a model is not reshaped.
  `yield from` is written as a loop of the same lines.
- `response_class=EventSourceResponse` on a route that yields sends `text/event-stream; charset=utf-8` with
  `cache-control: no-cache` and `x-accel-buffering: no`. A plain item is `data: ` and its JSON (typed as above, or as
  `json.dumps` writes it); `yield ServerSentEvent(data=, raw_data=, event=, id=, retry=, comment=)` writes `: comment`
  lines, `event:`, `data:` (a `data` that is a model is written compact, anything else with `json.dumps`, a `raw_data`
  as it is), `id:`, `retry:` and the empty line, splitting a text at `\n`, `\r\n` and `\r`, and raises `ValueError`
  for both `data` and `raw_data`, a line break in `event` or `id`, a `\0` in `id` and a negative `retry`. A
  `ServerSentEvent` is written only as the operand of `yield` in the route function, not in a helper generator, a
  variable or an annotation. After 15 seconds without an item, the comment `: ping` is sent; the `float` that
  `fastapi.routing._PING_INTERVAL = 1.5` assigns at the top of the module sets the seconds, as it does in FastAPI. The
  operation lists `itemSchema` of `type: object` with `data`, `event`, `id` and `retry`, and with the item type as the
  `contentSchema` of `data` (and `required: [data]`) when the route is typed. The route may take any method and a
  `Last-Event-ID` header parameter.
- `response_class=StreamingResponse`, or a class of the program that derives from it and sets only `media_type = "..."`,
  on a route that yields sends each `str` or `bytes` the generator yields as a chunk, with that `media_type` as its
  `content-type` (none for `StreamingResponse` itself); an unannotated generator is read as `bytes` where it yields
  `.encode(...)`, `.read(...)` or a `bytes` literal, and as `str` otherwise. `yield from` goes through. In all three
  kinds a client that leaves cancels the generator, a dependency that yields stays open until the stream ends, background
  tasks start after it, and an error in a parameter before the first item answers 422. A `Response` parameter's status
  and headers are not merged into a stream.
- `FileResponse(path, status_code=, headers=, media_type=, filename=, content_disposition_type=)` is written in the
  route function itself, as it reads the `Range`, `If-Range` and method of its request. It sends the headers of
  starlette 1.11.2 (`content-type` guessed with `mimetypes`, `accept-ranges`, `content-disposition`, `content-length`,
  `last-modified` and an `etag` made as starlette makes it), one range as 206, several as `multipart/byteranges` with a
  random boundary, 400 for a malformed range and 416 for one past the end. The whole file is read into memory, a
  missing file raises `RuntimeError` as in starlette, and a range number is read as ASCII digits with an optional sign.
- `app.mount(path, StaticFiles(directory="...", html=False, follow_symlink=False))` serves a folder as starlette does:
  405 with `Allow: GET, HEAD` for another method, 404 for a missing file, a folder or a path outside the folder, 304 for
  a matching `If-None-Match` or an `If-Modified-Since` in the usual `Sun, 06 Nov 1994 08:49:37 GMT` form, and with
  `html=True` a folder's `index.html` (redirecting to the path with a slash), and `404.html`. It is a route of the app,
  not a sub-application, so it is matched in the order of `get`, `post` and `mount` calls. `packages=` is rejected and
  `check_dir` is not checked, since a missing folder gives 404.
- `FastAPI(swagger_ui_parameters={...}, swagger_ui_init_oauth={...}, swagger_ui_oauth2_redirect_url=...,
  openapi_external_docs={...}, separate_input_output_schemas=False, strict_content_type=False)` take literals. The
  parameters are merged into Swagger UI's defaults and `initOAuth` is called as `get_swagger_ui_html` writes it; a
  `swagger_ui_oauth2_redirect_url` of `None` leaves the redirect page and its option out. `separate_input_output_schemas=False`
  gives every model one schema, except a model with a computed field. `strict_content_type=False` (also on `APIRouter(...)`
  and on a route) reads a JSON body that comes without a `Content-Type`. `telemetry` and
  `route_class` are rejected with their reason, as are `get_openapi`, `app.openapi = f`, `app.openapi_schema`, a subclass of `Request`, `APIRoute` or a response class that does more than the
  `orjson` class below. `response_class=UJSONResponse` writes the answer as `ujson.dumps(content, ensure_ascii=False)`
  does: compact, each `/` as `\/`, a control character as `\u00xx`, other text as it is. An answer whose type holds a float or
  `Any` is rejected when the program is built, since typethon does not repeat the float rules of `ujson`.
  `response_class=ORJSONResponse` and a class of the program that derives from `Response` or `JSONResponse`, sets
  `media_type = "application/json"` and has `def render(self, content: Any) -> bytes` returning
  `orjson.dumps(content, option=...)` (asserts before the `return` are left out) write the answer as `orjson` does: compact,
  `/` and text as they are, a float with the shortest digits and the exponent as `1e16`, `null` for a float that is not
  finite. `option` is `orjson.OPT_INDENT_2`, `OPT_SORT_KEYS`, `OPT_APPEND_NEWLINE` or `OPT_NON_STR_KEYS` joined with `|`
  (`OPT_SERIALIZE_NUMPY` has no effect); any other option, `default=` and any other `render` are rejected. Without
  `OPT_NON_STR_KEYS`, an answer that holds a dict with a key that is not `str` is rejected when the program is built, as
  `orjson` raises for it. `import orjson` is removed when only such a class uses it. `get_swagger_ui_html(...)`, `get_redoc_html(...)` and `get_swagger_ui_oauth2_redirect_html()`
  called in a route are worked out when the program is compiled, as the pages of `/docs` and `/redoc` are, and answer
  the same bytes as `HTMLResponse` of FastAPI's page: their arguments are literals, module constants, `app.title`,
  `app.openapi_url`, `app.swagger_ui_oauth2_redirect_url`, `app.swagger_ui_parameters`, `app.swagger_ui_init_oauth` and
  the like read from the options of `FastAPI(...)`, joined with `+`; an argument that is known only when the program runs
  is rejected. `app.swagger_ui_oauth2_redirect_url` may also be the path of a route.
- `response_class=FileResponse` on a route that returns a path sends that file as `FileResponse(path)` does. A route
  with `response_model=None` may return a `Response` or a value (`-> JSONResponse | dict`); without it, FastAPI itself
  rejects the annotation, and so does typethon.
- `app.frontend("/", directory="dist", fallback="auto", check_dir=True)` (also on an `APIRouter`, served at the prefix of
  `include_router`) serves a built frontend as FastAPI does: the routes, their slash redirects and 405 answers come
  first; then the folder, with a folder's `index.html` (redirecting to the path with a slash), 405 for another method
  when the file exists and 404 when it does not, and the fallback: `404.html` answers 404 for any missing path, and
  `index.html` answers 200 to a request whose `Accept` names `text/html` or `application/xhtml+xml` with a quality
  other than 0; `"auto"` uses `404.html` and then `index.html` if the folder has them, and `None` answers 404. Of several
  frontends the longest path wins. `check_dir` checks the folder and a named fallback file when the app starts, and
  `FASTAPI_ENV=development` does not turn the check off; with `check_dir=False` a missing folder is a 500 on each request,
  as starlette checks it at the first request. `dependencies` of the app or router that holds a frontend are
  rejected, as FastAPI runs them only for GET and HEAD.
- `request.scope.get("root_path")` reads the same keys as `request.scope[...]`; another key is rejected.
- In a served program, a function that uses `TestClient`, `pytest` or `httpx.ASGITransport`, and that nothing else
  calls, is left out, with `client = TestClient(app)` and the imports only they used, so a file with its tests beside the
  app compiles; `app.dependency_overrides[f] = g` at the top of the module stays.
- `from pydantic.dataclasses import dataclass` is the standard `dataclass`: the web boundary checks it as it checks a
  model, and a call that gives a wrong type is a compile error. `from pydantic import BaseModel as Base` is read as
  `BaseModel` when the program uses `BaseModel` under no other meaning; `pydantic.v1` is rejected.
- A standard-library `@dataclass` that a route reaches is read as `pydantic.dataclasses.dataclass` is: a parameter or
  return annotation of a route function, of a function passed to `add_api_route` or of a function named in
  `Depends(...)`, a `response_model=`, and, through its fields and bases, every class those name, also inside `list`,
  `dict` and optional types. FastAPI hands such a class to pydantic, so the body is checked as a model's is, with
  `dataclass_type` where an object is expected, and the OpenAPI document holds its schema. A dataclass no route reaches
  stays the plain `@dataclass`, with all its options. The program may build the class itself, and then, as for a
  pydantic dataclass, a wrong type is a compile error, where CPython's `@dataclass` checks nothing. A routed class takes no
  decorator options (`frozen`, `order`, `slots`, `eq=False` and the rest belong in `model_config` of a `BaseModel`),
  no `__post_init__`, no `InitVar` and no `field(init=False)`: each is rejected with the reason.
- Middleware wraps the routes in starlette's order: the last one added is the outermost, and an exception a middleware
  raises is not handled by an exception handler but by the `Exception` one, as starlette's is. `@app.middleware("http")`
  and the `dispatch` of a class based on `BaseHTTPMiddleware` are `async def (request, call_next)` that call
  `await call_next(request)` with the request they took, and nothing else with `call_next`; a class is made again for
  each request, so it keeps nothing in `self`, and a module value keeps what lasts. A class with `async def __call__(self,
  scope, receive, send)` (pure ASGI middleware) is rejected, and `dispatch` of a `BaseHTTPMiddleware` class is the form to
  write. `CORSMiddleware` (`allow_origin_regex` too, a text written out, matched with `fullmatch` through the `re` module's
  patterns, so it may be read as `re.fullmatch` reads it), `TrustedHostMiddleware` (a Host header in square brackets, which
  is an IPv6 address, is read as invalid) and `HTTPSRedirectMiddleware` are written from their options.
  An option of these, of `GZipMiddleware` and of `SessionMiddleware`, and an argument of a class of the program, may be any
  expression, such as `allow_origins=settings.origins`: it is worked out once, when the server starts, at the line that adds
  the middleware, and a list is a `list[str]`. Only `allow_origin_regex` stays a text written out, because the pattern is
  compiled with the program. `add_middleware` itself is not written under an `if`.
  `TrustedHostMiddleware` and `HTTPSRedirectMiddleware` check a WebSocket handshake as well, with a 400 or a redirect to
  `wss://`; other middleware lets it through.
  `FastAPI(middleware=[Middleware(cls, **options), ...])` (`Middleware` from `fastapi.middleware` or
  `starlette.middleware`) is a list written out whose first entry is the outermost, and a later `app.add_middleware` or
  `@app.middleware("http")` wraps it, as in starlette. A mounted app has its own middleware and exception handlers,
  which wrap only its routes; the middleware of the app that mounts it wraps the mount too. A class cannot be the
  middleware of two apps.
  `GZipMiddleware(minimum_size=, compresslevel=, exclude_content_types=)` compresses with the system zlib as starlette
  does: not an answer that has a `content-encoding`, is 206 or is of an excluded type, and a body of `minimum_size` or
  more when the request's `accept-encoding` holds `gzip`; it adds `vary: Accept-Encoding` to every answer it considers
  and `content-encoding` and the new `content-length` to the compressed one. An answer without `content-length`, such
  as a `StreamingResponse`, is decided at its first body chunk as starlette's `GZipResponder` does: each chunk is
  compressed and flushed with a sync flush as it is made, and the end is the final block, so a live feed arrives chunk
  by chunk; a type in `exclude_content_types`, such as `text/event-stream`, stays plain, and a stream with no body at
  all stays uncompressed without a `vary` header (with `minimum_size=0` it is compressed with its `content-length`).
  An exception before the first chunk of a compressed stream gives the plain 500 of the server, which closes the
  connection, where starlette's keeps it. The bytes
  equal CPython's only when its zlib and the one linked (`-lz`) write the same deflate stream. `compresslevel` is from
  -1 to 9, and `thread_minimum_size` is accepted and ignored.
  `SessionMiddleware(secret_key=, session_cookie=, max_age=, path=, same_site=, https_only=, domain=, partitioned=)`
  gives `request.session`, which holds JSON values as `dict[str, Any]` does: `session["k"] = v`, `session["k"]`,
  `session.get(k, default)`, `session.pop(k, default)` (a pop without a default is rejected, as CPython's would raise
  `KeyError`), `k in session`, `del session[k]`, `session.clear()`, `session.update({...})`, `setdefault`, `keys`,
  `values`, `items` and `len`. The cookie is signed as itsdangerous's `TimestampSigner` signs it (the base64 of
  `json.dumps(session)`, the time and an HMAC-SHA1), read back with the same checks, and set with starlette's flags
  only when the session was changed; an answer has `vary: Cookie` when the session was read or changed. `request.session` is a field of `request`, so a `request` that a function changes through it is an `inout`
  parameter, and without the middleware `request.session` is an unknown attribute.
- `@app.websocket(path)`, `@router.websocket(path)` and `app.add_api_websocket_route` make a WebSocket route, an `async def`
  whose parameters are read as a route's are: path, query, header and cookie parameters and dependencies, with
  a failure closing the socket with 1008, or answering 403 before `accept`. `WebSocket` has `accept(subprotocol=,
  headers=)`, `receive_text`, `receive_bytes`, `receive_json`, `send_text`, `send_bytes`, `send_json`, `close(code,
  reason)`, `async for x in websocket.iter_text()` and `iter_bytes()`, `url`, `headers`, `query_params`, `cookies`,
  `path_params` and `client`; `WebSocketDisconnect(code, reason)` and `WebSocketException(code, reason)` work as in
  Starlette. The protocol is RFC 6455 as uvicorn answers it: handshake, ping and pong, fragments, masking, UTF-8
  and close-code checks, a 16 MiB message limit and a keepalive ping every 20 seconds. `receive_json` reads the type of
  the variable it is assigned to, as `request.json()` does. A `WebSocket` is a copyable handle, so the usual
  `ConnectionManager` may keep it in a list while its route still uses it, and a handle whose connection has ended behaves
  as a disconnected socket. A send never waits: it queues the frame, and a connection that falls 64 MiB behind is dropped.
  An `HTTPException` a WebSocket route raises ends the connection as any other unhandled exception does, and no exception
  handler of the program is called for one. Not supported: `permessage-deflate` (an extension offered by the client is not accepted), `iter_json`,
  `HTTPConnection`, and a WebSocket route with a request body, `Request`, `Response`
  or `BackgroundTasks` parameter, which is an error.
- Exception handlers are `@app.exception_handler(E)`, `app.add_exception_handler(E, f)` and
  `FastAPI(exception_handlers={E: f})`, where `E` is a class, `Exception` (which answers an error nothing else handles, as
  starlette's `ServerErrorMiddleware` does) or a status code written out as a number or `status.HTTP_...`. A handler for a
  status code is tried first for an `HTTPException` of that code, then the handler of its class; `500` is `Exception`'s.
  An exception that a handler raises goes to the `Exception` handler, after a first try at the other handlers when a route
  raised it. `except HTTPException` around code that raises starlette's passes it on, and is rejected where a later
  clause or a tuple would catch it.
  A status code handler together with a handler for a class based on `HTTPException` is rejected.
- `request.url_for("name", **path_params)` gives the `URL` of the route named by `name=` or by its function, with the
  scheme and host of `request.base_url`, `app.url_path_for("name", **path_params)` and `router.url_path_for(...)` give
  its path. The name is a text written out, and a name no route has or path parameters that are not exactly the route's
  are a compile error, where starlette raises `NoMatchFound`. The convertors `str`, `int` and `path` work, with
  starlette's assertions for a `/` in a `str`, an empty `str` and a negative `int`; a value with `?` or `#` raises.
  `url_for` resolves in the app that is served, as `scope["router"]` is, and `websocket` routes give `ws` or `wss`.
- `Response(..., background=BackgroundTask(f, x, k=y))` and `JSONResponse(..., background=tasks)` of a
  `BackgroundTasks()` built by hand run after the answer, in the order they were added. It is accepted where the response
  is returned (`return Response(..., background=...)`), and a route that also takes a `BackgroundTasks` parameter and
  returns such a response is rejected, as FastAPI drops the parameter's tasks.
- Rejected with a reason: `Jinja2Templates` and `TemplateResponse`, `run_in_threadpool`, `EventSourceResponse` and
  `ServerSentEvent` anywhere but as the `response_class` of a route that yields and as `yield ServerSentEvent(...)`, and `app.routes`, `app.router` and `app.router.lifespan_context` read in a function
  (`app.dependency_overrides` is assigned at the top of the module only).
- Not supported yet: `app.mount` of anything but a `FastAPI` app or `StaticFiles`.

## sqlite3

`import sqlite3` gives a typed `sqlite3`: the program is linked with the system's `-lsqlite3` only when it imports the
module, and an extension module cannot import it. `from sqlite3 import connect` and `import sqlite3 as db` work too, and a
name not listed here is rejected with the list of what exists.

- `sqlite3.connect(path, timeout=5.0, isolation_level="", uri=False)` takes a path or `":memory:"` and gives a
  `sqlite3.Connection`; `timeout` is a `float`, and `detect_types` other than 0 raises `NotSupportedError`. A statement
  that changes data starts a transaction first, as in CPython 3.11, and `conn.commit()` ends it; `isolation_level=None`
  turns the implicit `BEGIN` off, so each statement commits at once. The attribute `conn.isolation_level` cannot be set
  after the connection opens.
- `Connection` has `execute`, `executemany`, `executescript`, `cursor`, `commit`, `rollback`, `close`, `in_transaction`
  and `total_changes`. `execute` and the other query methods of a connection make a cursor and give it back, as CPython does.
  A cursor has `execute`, `executemany`, `executescript`, `close`, `fetchone`, `fetchall`, `fetchmany`, `rowcount`
  and `lastrowid` (`int | None`). Not supported: `sqlite3.Row` and `row_factory`, `for row in cur`, `description`,
  `arraysize`, `create_function`, `register_adapter`, `iterdump` and `backup`; each is an error that names it.
- `with conn:` commits when the body ends and rolls back when it raises, and does not close the connection, as in CPython.
  `with sqlite3.connect(path) as conn:` is the same and needs `as` and no other manager in that `with`. Close the
  connection yourself, `finally: conn.close()`.
- A parameter list is a tuple, a list or a `dict[str, T]` of `int`, `float`, `bool`, `str`, `bytes` and `None`
  (`T | None`); `executemany` takes a list of those. The values are bound as SQLite's five types, a `bool` as `0` or `1`,
  and the messages for too few or too many values, a missing name and two statements in one call are CPython's.
  Anything else, such as a `Decimal` or an enum, is a compile error: pass `.value` or a `str`.
- A column has no type in the program, so a row is read into the type it is assigned to, as TypeScript's `JSON.parse`
  result is cast and Rust's `row.get::<T>()` names `T`: `row: tuple[int, str] | None = cur.fetchone()` and
  `rows: list[tuple[int, str]] = cur.fetchall()` (also `fetchmany(n)`), where each column is `int`, `float`, `str` or
  `bytes`, or one of them `| None` for a column that may be NULL. A `NamedTuple` is not a row type, because CPython
  gives a plain tuple. A call without that type is a compile error. At run time each row is checked before it is built: a different number of columns, or
  a value of another SQLite type than the annotation says (a NULL for `int`, text for `int`, an integer for
  `float`, which CPython gives as an `int`), raises `sqlite3.DataError` with `column 1 (name) holds None, but the row type says str`. A `bool`
  column is read as `int`.
- `sqlite3.Error`, `Warning`, `InterfaceError`, `DatabaseError`, `DataError`, `OperationalError`, `IntegrityError`,
  `InternalError`, `ProgrammingError` and `NotSupportedError` form CPython's hierarchy, and SQLite's result codes map to
  them as CPython maps them, with SQLite's own message, as `UNIQUE constraint failed: users.name`. A closed
  connection or cursor raises `ProgrammingError` with `Cannot operate on a closed database.` or `... cursor.`. A
  program may not define a name of this list, nor `SqliteConnection`, `SqliteCursor` or `SqliteScope`.
- A cursor uses its connection, so a cursor that is still read later keeps a shared loan of it: `conn.close()` while
  `cur.fetchall()` follows is a `borrow-conflict`. A cursor cannot outlive the connection it was made from.
- A FastAPI dependency may open and close the connection as `def get_db(): conn = sqlite3.connect("app.db"); try: yield
  conn; finally: conn.close()`, and a route takes `db: sqlite3.Connection = Depends(get_db)`.

## SQLModel

`from sqlmodel import Field, Session, SQLModel, create_engine, select` (and `col`, `and_`, `or_`, `desc`, `asc`) gives
the typed subset of SQLModel that FastAPI's SQL tutorial uses, over SQLite files, worked out at compile time as the
routes of a FastAPI app are. A program that imports it is linked with `-lsqlite3` as one that imports `sqlite3`. It
reads as the tutorial does:

```python
class HeroBase(SQLModel):
    name: str = Field(index=True)
    age: int | None = Field(default=None, index=True)


class Hero(HeroBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    secret_name: str


engine = create_engine("sqlite:///database.db")
SQLModel.metadata.create_all(engine)
with Session(engine) as session:
    hero = Hero(name="Deadpond", secret_name="Dive Wilson")
    session.add(hero)
    session.commit()
    session.refresh(hero)
    heroes = session.exec(select(Hero).where(Hero.age > 3).offset(0).limit(10)).all()
```

- A class of `SQLModel` is a pydantic model (see above) without the SQL keywords of its `Field`s: `primary_key`,
  `index`, `unique` and `foreign_key="team.id"` stay for the table, and `Field(...)` keeps `default`,
  `default_factory` and the pydantic keywords for a class that is not a table. A class with `table=True` is a table:
  its name is the lowercase class name or `__tablename__`, its columns are its fields (the fields of its bases first,
  in their order), their types are `int`, `str`, `float`, `bool` or `bytes` with `| None` for a nullable column, and
  it has exactly one `primary_key` that is `int`, `int | None` or `str`. An `int | None` key that is `None` when the
  row is added is assigned by SQLite. A table has no limits on its fields, as SQLModel's table models validate
  nothing, and is not extended by another table. `create_all` writes `CREATE TABLE IF NOT EXISTS` and `CREATE INDEX IF
  NOT EXISTS` in the order the foreign keys need, and a table name or column that SQLAlchemy would quote is an error.
- `create_engine(url)` takes a `sqlite:///FILE` url; `connect_args` is dropped and `echo=False` is the only `echo`,
  because `echo=True` logs through `logging` with timestamps. Every `Session(engine)` opens its own connection to the
  file, and `close()` or the end of its `with` closes it, which rolls back what was not committed, as SQLAlchemy does.
  An in-memory database (`sqlite://`, `:memory:`) is an error: each connection would hold another database.
- `session.get(Hero, key)` gives `Hero | None`. `session.exec(select(Hero)...)` is read through `.all()`,
  `.first()`, `.one()` and `.one_or_none()` (`one` raises `NoResultFound` and `MultipleResultsFound` with
  SQLAlchemy's messages), through `for hero in session.exec(...)`, or as `results = session.exec(...)` that is read
  with `.all()` or a `for`. `select(Hero)` takes `where` (several arguments are joined by `AND`), `order_by`,
  `offset` and `limit`, each once at most, and is kept in a variable that is assigned once, with the names it reads
  assigned once too. A condition compares a column with a value or another column of the same table (`==`, `!=`,
  `<`, `<=`, `>`, `>=`, with the column on either side), joined by `&`, `|`, `and_`, `or_` or `~` on a comparison; it
  may also be `like`, `startswith`, `endswith`, `contains`, `in_` of a list written out, `not_in`, `is_` and `is_not`
  with `None`, `between`, a `bool` column on its own, or `col(...)`. Every value is a bound `?`, as in SQLAlchemy.
  `==` and `!=` with a value that is `None` when the query runs find the rows with and without `NULL`, as SQLAlchemy's
  `IS NULL` does; `<`, `<=`, `>` and `>=` with one find no row, where SQLAlchemy raises `ArgumentError`.
  Not supported, each with an error: a join or a second table, a column in `select`, `group_by`, `having`,
  `distinct`, `and` and `or` between conditions (CPython raises `TypeError` on them), and a query
  built by steps in `if` and loops.
- `session.add(hero)`, `session.delete(hero)` and `session.refresh(hero)` are statements. `add` writes at once: a
  `None` key is inserted and set from SQLite's `lastrowid`, a key that is in the table updates the columns that differ
  from the stored row, one `UPDATE` for each, and a key that is not in it is inserted. `refresh` reads the row into
  the object, and `delete` deletes it. `add_all([a, b])` takes a list written out. `commit`, `rollback`, `close` and
  `flush` are the connection's. Nothing else of a `Session` is supported, and each other method is an error.
- An object read from the session is a copy: `session.get` twice gives two objects, and a change is written only by
  `session.add` (SQLAlchemy writes it at `commit` through its identity map), so a function that changes an object that
  `session.get`, `first`, `one` or a loop over `exec` gave it, and never hands it to `session.add`, is an error. These
  differ from SQLAlchemy and are not detected: the key of an added object is set before `commit` where SQLAlchemy
  sets it at the flush, an object read after `commit` is not expired or detached, two objects of one row that are both
  changed and added leave the last one added, and `a is b` of two reads of one row is false.
- `Hero.model_validate(hero_create)` of a model object, `hero.model_dump(exclude_unset=True)`,
  `hero.sqlmodel_update(data)` with the `dict` of a `model_dump`, and a `Hero` or `list[Hero]` as the answer of a route
  declared `HeroPublic` work as the models above do. A dependency `def get_session(): with Session(engine) as session:
  yield session` may leave out its return type, which is `Iterator[Session]`.
- Not supported: `Relationship`, `sa_column` and the other `sa_*` keywords, `nullable`, `datetime`, `Decimal`, `UUID`
  and enum columns, `session.exec` of anything but `select`, `session.execute`, `scalars`, `merge`, `expunge`, `query`,
  `begin`, async sessions and `echo=True`.

## Tokens and password hashes

- `import jwt` (PyJWT), `from jwt.exceptions import InvalidTokenError` and python-jose's `from jose import JWTError, jwt`
  give `encode` and `decode` for HS256, HS384 and HS512, written in typethon over the natives of `crypto/digest.h`.
  `jwt.encode(payload, key, algorithm="HS256", headers=None)` writes PyJWT's bytes: the header
  `{"alg":...,"typ":"JWT"}` with sorted keys and the payload with the separators `,` and `:`, both as base64url without
  padding, signed with HMAC. The payload is a `dict[str, Any]`, and `exp`, `iat` and `nbf` written as a dict display key or as
  `claims["exp"] = value` may be a `datetime`, which becomes whole UTC seconds as `calendar.timegm(utctimetuple())` does
  (a naive `datetime` is taken as UTC), or an `int`.
  `jwt.decode(token, key, algorithms=[...], options=None, audience=None, issuer=None, subject=None, leeway=0)` returns
  the payload as a `dict[str, Any]` and checks the parts in PyJWT's order: the three segments and their base64, the header
  JSON, the `alg` against `algorithms` and the signature, the payload JSON, `options["require"]`, then `iat`, `nbf`, `exp`,
  `iss`, `aud`, `sub` and `jti`, with PyJWT's messages and classes (`DecodeError`, `InvalidSignatureError`,
  `ExpiredSignatureError`, `ImmatureSignatureError`, `InvalidAudienceError`, `InvalidIssuerError`, `InvalidIssuedAtError`,
  `InvalidAlgorithmError`, `MissingRequiredClaimError`, `InvalidSubjectError`, `InvalidJTIError`, `InvalidTokenError` and
  `PyJWTError`); `verify_signature`, `verify_exp`, `verify_nbf`, `verify_iat`, `verify_aud`, `verify_iss`, `verify_sub`,
  `verify_jti`, `strict_aud` and `enforce_minimum_key_length` in `options` are read. A key is a `str`; an empty one, a PEM or
  SSH public key and a JWK raise `InvalidKeyError`, and the warning PyJWT gives for a short key is not printed.
  python-jose's `decode` has its own rules: every claim is checked even with `verify_signature` off, `options` also takes
  `verify_at_hash`, `leeway` and `require_NAME`, `access_token=` is compared with the `at_hash` claim, the key may be the
  text of a JWK or a JWK set, and it raises `JWTError`, `ExpiredSignatureError`, `JWTClaimsError` and `JWKError` with its
  messages. Without `algorithms` it allows the three HMAC algorithms. An option neither library has, written as a key of a
  dict display, is rejected when the program is compiled, because the library would ignore it.
- A literal `algorithm` or `algorithms` (or a module constant of one) other than HS256, HS384 and HS512 is rejected when the
  program is compiled; a computed one raises `NotImplementedError` at the call for RS, ES, PS and EdDSA names, as
  typethon has no public-key signatures yet. After four positional arguments the rest are keywords. A
  dict display with an `exp`, `iat` or `nbf` key in a program that imports `jwt` or `jose` is written through the seconds
  conversion, so `{"exp": 5.5}` of a `float` is not accepted. Not supported: bytes keys, a `timedelta` or `float` `leeway`,
  `detached_payload`, `json_encoder` and `PyJWKClient`.
- `import bcrypt` gives `hashpw`, `gensalt(rounds=12, prefix=b"2b")` and `checkpw` of the OpenBSD algorithm:
  `$2b$12$` followed by the 22 characters of the salt and the 31 of the hash, `$2a$`, `$2b$` and `$2y$` read, a password of
  more than 72 bytes refused as bcrypt 5 refuses it, and a NUL byte or a bad setting a `ValueError`. The Blowfish tables are
  the hexadecimal digits of pi, computed by the compiler. `from passlib.context import CryptContext` takes
  `schemes=["bcrypt"]` (another scheme is rejected), `deprecated="auto"` and `bcrypt__rounds=`, and has `hash`, `verify`,
  `verify_and_update`, `identify` and `needs_update`; `from pwdlib import PasswordHash` takes
  `PasswordHash.recommended()` or `PasswordHash((Argon2Hasher(), BcryptHasher()))` written so, with `hash`, `verify` and
  `verify_and_update`, which gives a new hash when the old one was made by another hasher or with other costs. A password of
  more than 72 bytes for bcrypt is `HashGenerationError` or `HashVerificationError`, and a string that is no whole hash is
  `UnknownHashError`. Argon2id of RFC 9106 (`$argon2id$v=19$m=65536,t=3,p=4$salt$hash`, 16 byte salt, 32 byte hash) is
  written in C with BLAKE2b from the same tables of primes; its lanes run one after the other, and `verify` reads Argon2d,
  Argon2i and Argon2id strings of version 16 or 19. Comparisons take the same time whatever the bytes. The defaults use
  64 MiB while they hash, freed afterwards.
- The C of these is emitted only for a program that uses it, and `jwt`, `jose`, `pwdlib`, `passlib` and `bcrypt` are not
  imported at run time, so an extension module may use them.

## Hashing, encoding and random bytes

- `import hashlib`, `hmac`, `secrets` and `base64` give typed functions that run in the compiled program with no
  Python behind them: `hashlib.md5`, `sha1`, `sha224`, `sha256`, `sha384`, `sha512`, `new` and `pbkdf2_hmac`, the object
  they give with `name`, `digest_size`, `block_size`, `update`, `digest` and `hexdigest`, `hmac.new`, `hmac.digest` and
  `hmac.compare_digest`, `secrets.token_bytes`, `token_hex`, `token_urlsafe`, `randbelow` and `compare_digest`, and
  `base64.b64encode`, `b64decode`, `standard_b64encode`, `standard_b64decode`, `urlsafe_b64encode`,
  `urlsafe_b64decode`, `b16encode` and `b16decode`, each giving the bytes CPython gives and raising what it raises.
  `hmac.new` takes its `digestmod` and `hmac.digest` its digest as a text or as `hashlib.sha256` written out.
- Other names of these modules, such as `hashlib.blake2b` or `base64.b32encode`, are rejected when the program is
  compiled. `hashlib.new` and `hmac.new` with the name of an algorithm CPython has but typethon does not, such as
  `sha3_256`, raise `NotImplementedError` at the call, and an unknown name raises `ValueError: unsupported hash type NAME`.
  The SHA and MD5 constants are computed by the compiler from the first primes and from sines, not copied from a table.
