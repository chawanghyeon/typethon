# Features outside the six rules

typethon does not build any of these today, because each needs one of the six rules of `CLAUDE.md` to change or a new one.
This page gives, for each, the code before and after, how many real programs it stops, the sentence that would change, what
Rust does and a recommendation. The user decides.

The counts come from 244 programs downloaded from PyPI and GitHub, read as syntax trees without running them. They were
picked among programs whose imports typethon mostly has, so programs built on large packages are under-represented. A program
counts once per feature, also when other errors stop it too.

| feature | programs of 244 | recommendation |
|---|---|---|
| work on several threads | 24 | build next, as a pool that maps a function over values |
| an attribute whose name is known when the program runs | 27 | keep refusing, and have the error write a table |
| one object in two places, parent pointers, `id(x)` | 12 at most | keep refusing |
| integers beyond 64 bits | 4 | wait |
| classes as values | 9 | keep refusing |
| modules as values, `overload`, `return` in `finally` | 1 or 2 each | keep refusing |

## 1. Threads that run at the same time

24 programs: 15 import `threading` and 10 `concurrent.futures`. About 8 only call `map` or `submit` of a pool, about 5 only
take locks, which `check --fix` removes already, and the rest start threads of their own. One uses processes.

Before, `typethon check` refuses the import (`unresolved-import`) and says to call the function in a loop:

```
from concurrent.futures import ThreadPoolExecutor

def size(name: str) -> int:
    return len(name) * 2

def main() -> None:
    with ThreadPoolExecutor(max_workers=4) as pool:
        for n in pool.map(size, ["a", "bc"]):
            print(n)
```

After, the same source compiles and `size` runs on four threads. This is refused, with the parameter or the module value named:

```
COUNTS: dict[str, int] = {}

def count(name: str) -> None:
    global COUNTS
    COUNTS[name] = len(name)

pool.map(count, names)
```

- **Sentence that changes** (rule 3): "Tasks share module values only: a local that a task reads is handed over with `own`"
  gets "A thread shares nothing that changes: a function given to a pool takes `own` or immutable values and names no module
  value in `global`, and neither does anything it calls."
- **What it needs**: counts of shared blocks (`Any`, function values, handles) that are atomic or copied at the border, state
  of the runtime (raised exception, captured output) per thread, and in an extension module the GIL let go while a thread
  computes. `mir/summaries.py` already knows which module values a call reaches.
- **Rust**: the `Send` and `Sync` traits decide what may cross, `thread::scope` lets threads borrow what outlives them, and
  rayon gives `par_iter().map(f)`.
- **Recommendation**: build it as the next large feature, only as `map` and `submit` of a pool. `Thread`, `Lock` and `Queue`
  between threads stay refused. It is the most frequent of these gaps that a program cannot write another way, and the one
  that gives more speed than CPython can.

## 2. An attribute whose name is known when the program runs

27 programs, in 50 places: about 8 read a namespace of `argparse`, 6 pick a method by a command, 4 read a level of `logging`
and 4 loop over fields.

Before, this is `unsupported-syntax`: "the fields of an object are known when the program compiles".

```
def call(self, name: str) -> str:
    cmd = getattr(self, "cmd_" + name, None)
    return "unknown" if cmd is None else cmd()
```

After, if it were built, the name would be looked up among the methods whose type fits. What the program can write today:

```
def call(self, name: str) -> str:
    table: dict[str, Callable[[], str]] = {"run": self.cmd_run, "stop": self.cmd_stop}
    cmd = table.get(name)
    return "unknown" if cmd is None else cmd()
```

- **Sentence that changes** (the Concept): "between functions it trusts only what is written". A method that nothing names
  could be called, so the compiler could not tell which ones the program uses.
- **Rust**: has no such lookup. Programs write a `match` over the names or a map of functions.
- **Recommendation**: keep refusing. Names from a literal, a loop over literals and `argparse` already work. Have the error
  write the table when a literal prefix such as `"cmd_"` names the methods.

## 3. One object in two places

6 programs hand `self` to an object that keeps it, 3 compare by `id(x)` and 3 use `object()` as a mark.

Before, `child.parent = self` is `readonly-parameter`, since the caller still owns `self`.

```
def add(self, child: Node) -> None:
    child.parent = self
    self.children.append(child)
```

After, a shared type would say so in the field:

```
self.parent: Weak[Node] | None = None
self.children: list[Shared[Node]] = []
```

What the program can write today is a list that owns all nodes, with the number of the parent in each:

```
self.parent: int | None = None
```

- **Sentence that changes** (rule 3): "Each value has one owner, and is changed through one name at a time" gets "except a
  value in `Shared[T]`, whose changes are checked while the program runs".
- **Rust**: `Rc<RefCell<T>>`, `Weak<T>` and `Rc::ptr_eq`. A second change at the same time panics.
- **Recommendation**: no. It moves the error from the compiler to the running program, and few programs need it.

## 4. Integers beyond 64 bits

4 programs, in 20 places: two turn a number into the two's complement of 64 bits, one hashes with 64-bit words, one has a constant.

Before, the program compiles and stops with `OverflowError: integer result does not fit in 64 bits`:

```
if value < 0:
    value += 1 << 64
```

After, one of two designs: `int` grows as in CPython, or a type of its own does:

```
word: u64 = u64(value)
```

- **Sentence that changes**: none of the six rules, but the reference, which says that an `int` has 64 bits and stops the
  program beyond them. An `int` that grows needs a branch at each operation and memory that is owned, so `int` would no longer
  be copied freely.
- **Rust**: `u64`, `i128` and `wrapping_add`. Larger numbers are in a crate, `num-bigint`.
- **Recommendation**: wait. If hashing or binary formats become a goal, add `u64` with operators that wrap, not a growing `int`.

## 5. Smaller forms

| form | programs | written today | Rust | recommendation |
|---|---|---|---|---|
| `kind: type[Lead]`, beside the first parameter of `__exit__`, which works | 9 | `kind: Callable[[str], Lead]`, and `Lead` is passed as before | a generic or a function pointer | no: the callable says the arguments, which `type[Lead]` leaves out (rule 1) |
| a module kept in a variable or a list | 2 | a dict of its functions | not possible | no |
| `@overload` | 1 | two functions, or a generic one | traits | no: a second line of contract for one body (rule 1) |
| `count + (x > 3)`, a `bool` counted as a number, outside `sum` | 27 of about 1,000 | `count + int(x > 3)`, which `check --fix` writes as a safe fix | `count + i64::from(x > 3)` | yes or no: no rule forbids it. CPython adds a `bool` as 0 or 1, so nothing is lost by taking it, and a `bool` that is added by mistake is found only while it is refused |
| `return` in `finally` | 1 | the `return` after the `try` | not possible | no: it drops the exception without a word, and CPython 3.14 warns about it |

## Questions

1. Should a thread pool with `map` and `submit` be built next, with the sentence of section 1 added to rule 3?
2. Do sections 2 to 5 stay refused?
3. Is a `bool` a number in arithmetic, as in the fourth line of section 5?
