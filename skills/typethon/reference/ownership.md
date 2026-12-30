# Ownership and contracts

## Contracts

`from typethon import inout, own, borrow`, and `from typing import Self` for a method. Under CPython they change nothing.

```python
from dataclasses import dataclass, field
from typing import Self

from typethon import borrow, inout, own

LOG: list[str] = []


@dataclass
class Item:
    name: str
    n: int = 0


@dataclass
class Shelf:
    items: list[Item] = field(default_factory=list)

    def add(self: inout[Self], item: own[Item]) -> borrow[Item]:
        self.items.append(item)
        item = self.items[-1]
        return item

    def find(self, name: str) -> borrow[Item | None]:
        for item in self.items:
            if item.name == name:
                return item
        return None

    @property
    def first(self) -> borrow[Item]:
        return self.items[0]


def bump(items: inout[list[Item]]) -> None:
    for item in items:
        item.n += 1


def note(text: str) -> None:
    global LOG
    LOG.append(text)


def main() -> None:
    shelf = Shelf()
    shelf.add(Item("a")).n = 5
    shelf.add(Item("b"))
    bump(shelf.items)
    found = shelf.find("b")
    if found is not None:
        found.n = 9
    note(shelf.first.name)
    print(shelf, LOG)


if __name__ == "__main__":
    main()
```

- The contract goes around the whole type: `own[Config | None]`, `borrow[Item | None]`, `own[Callable[[int], int]]`.
  Inside a `Callable` it goes around the parameter: `Callable[[inout[Store], str], None]`.
- A caller that hands its own parameter on needs the same contract: if `f` calls `bump(items)`, `f` takes `inout` too.
- An overriding method writes the contract of the method it overrides.
- `__init__` and `__post_init__` write no `inout` on `self`. A setter, `__setitem__` and `__delitem__` do. A setter that keeps its value writes `own[T]` on it.
- Numbers, texts and tuples of them need no `own` and no `borrow`. `text = text.strip()` on such a parameter is accepted.
- A list, dict, set or object parameter takes no whole new value. Write `ordered = sorted(xs)`, not `xs = sorted(xs)`.

**`inout`**
- The argument is a variable, a field, an element, or a new value that only the call holds, such as `drain([1, 2])`.
- The parameter has no default, except `sys.stdin`, `sys.stdout` or `sys.stderr`, and one value is not passed twice in a call that changes it.
- Do not write `inout[int]` or `inout[str]`: CPython does not change the caller's number or text. Return the new value.
- A function that returns the parameter itself writes `-> borrow[T]`.
- To add to a list in a dict, write `d.setdefault(k, []).append(v)`. `d.get(k, []).append(v)` is rejected.

**`own`**
- Pass a copy of an element, of a loop variable over a stored list, and of a field of a parameter without `own`.
- A field of an object that a local variable owns can be handed over. After that, neither the field nor the object is used.

**`borrow`**
- Every `return` gives a stored value or `None`, not a part of a local or of an `own` parameter. If one path returns a new
  object, drop `borrow` and return a copy on the other paths.
- A part of a module value is lent the same way: `def find(key: str) -> borrow[Item]: return ITEMS[key]`. The function
  also writes `global ITEMS` when a caller changes the result, as in `find("a").count += 1`.
- While the caller uses the result, it cannot change the object the result came from in another way, nor a module value
  that can hold such an object.
- To change the result, the caller must be allowed to change the source: its own parameter is then `inout`.
- The result cannot be stored in another container or object without a copy.

**`global`**
- A function that changes a module value writes it: for `COUNT += 1` and `NAME = value`, and for `LOG.append(x)` and
  `table[k] = v`. A function that only calls such a function does not.
- A nested function or lambda cannot use a `NAME` that the function around it gives a new value. The `global NAME` of the
  outer function also covers a nested function that changes it in place.
- A module value cannot be handed over: store `PRIMES.copy()`. A module value used in a loop cannot be changed by a call there.

## Handing over

These hand `x` over: `[x]`, `rows.append(x)`, `d[k] = x`, `self.f = x`, `Box(x)` when the field keeps it, an `own` parameter.
`ys = xs` alone does not: both names show one object.

```python reject=moved-value
def main() -> None:
    xs = [1]
    rows = [xs]
    rows.append([2])
    print(xs, rows)


if __name__ == "__main__":
    main()
```

In `__init__`, read a kept parameter through its field:

```text
def __init__(self, paths: own[list[str]]) -> None:
    self.paths: list[str] = paths
    paths = self.paths
    self.sizes: list[int] = [len(path) for path in paths]
```

## A list of someone else's items

`[u for u in users if u.active]`, `users[1:]`, `sorted(users, key=...)` and `{u.name: u for u in users}` borrow their items.
Such a list can be read, sorted and reversed in the function. It cannot be appended to, stored or returned, and `users`
cannot change while it is used. A list of numbers or texts has no such limit.
Filtered into its own name, `users = [u for u in users if u.active]`, the list keeps its items and stays an ordinary list.

```python
import copy
from dataclasses import dataclass


@dataclass
class User:
    name: str
    active: bool


def active(users: list[User]) -> list[User]:
    return copy.deepcopy([u for u in users if u.active])


def main() -> None:
    users = [User("a", True), User("b", False)]
    names = [u.name for u in users if u.active]
    users.append(User("c", True))
    print(names, len(active(users)))


if __name__ == "__main__":
    main()
```

## While something reads it

- A loop variable that holds a list or an object may be changed in place (`row.append(0)`, `p.x = 1`), but takes no new
  value. While the loop changes items, the list itself is not read: work out `len(rows)` before it.
- `xs[0], xs[1] = xs[1], xs[0]`, and `best = item` inside a search loop, need no copy.
- `rest, node.after = node.after, None` takes a part out as a new value goes in, without a copy. The new value may be what a
  call makes, as `made(name)`, and the old one may go into another field, as `self.head, old.after = old.after, None`.
- Work out an index or key that changes the container first: `key = self.next(); self.grid[0][key] = v`.
- A test such as `if self.last is not None:` ends when the field is assigned or its object is passed to be changed. Keep
  the value in a local, or test again.

## Structures

A tree owns its children: `children: list[Node]`, `left: Node | None = None`. A graph, a parent pointer or a doubly linked
list has nodes with several owners. Keep all nodes in one `list[Node]` or `dict[int, Node]` and store indices or keys.

## Functions as values

A generator and a function with a `borrow` result cannot be passed or stored as a
`Callable`. A lambda or nested function that is returned or stored copies the texts and numbers it reads, and the lists
and objects it reads are handed over to it. One that reads a loop variable is rejected, so make it in a function:

```python
from collections.abc import Callable


def adder(n: int) -> Callable[[int], int]:
    return lambda x: x + n


def main() -> None:
    adders = [adder(i) for i in range(3)]
    print([f(10) for f in adders])


if __name__ == "__main__":
    main()
```

## Generators and `async`

- A class that extends `Mapping[K, V]`, `MutableMapping[K, V]`, `Sequence[T]`, `MutableSequence[T]`, `Set[T]`, `Iterable[T]` or
  `Iterator[T]` gets the methods CPython gives it. Where the values can change, write `__getitem__(self, key: K) -> borrow[V]`.
- A generator is annotated `-> Iterator[T]` (`AsyncIterator[T]`), or `-> Generator[T, None, R]` where it ends with `return value`,
  which `x = yield from g()` reads. Its iterator stays in the variable or
  loop that made it: it is not passed, returned or stored. Pass a list instead.
- A coroutine is awaited, or passed directly to `asyncio.create_task`, `gather` or `wait_for`.
- A function that takes an `async def` writes `Callable[[A], Awaitable[T]]`, and `await f(x)` calls it. One that starts it as a
  task, or keeps it, takes `own[Callable[[A], Awaitable[T]]]`.
- Tasks share module values only. Write `RESULTS: list[int] = []` or `pool = Pool()` at the top of the file, name it in
  `global` where a function changes it, and pass it: `create_task(work(RESULTS))`, `create_task(pool.run())`. A task that
  changes what it is given takes it as `inout[...]`.
- If one task takes a local and nothing else uses it again, the task's parameter is `own[...]`. Pass a copy of an item or
  field. A nested `async def` that runs as a task reads only numbers, texts, handles and module values of what is around it.
- An item of a shared value is not held across an `await`. Loop with `for i in range(len(self.rows)):`, or copy first.
