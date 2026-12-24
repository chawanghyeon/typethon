# Module state

A module-level list, dict, set or object is a module value: built once before `main()` runs and
lent to every function, as `docs/reference/language.md` describes. This note is about the values that handlers change. FastAPI's tutorial keeps `db: dict[int, Item] = {}` at module level and
writes to it from each request handler. Option C is implemented, in
`mir/summaries.py` and `mir/borrowck.py`, without a runtime flag: the compiler works out what each function reads and changes and
rejects every case it cannot allow. In an extension module Python code can call back in from `print`, so there each call
from Python also takes a run-time flag on the changed values it uses, in `codegen/module_uses.py`. The rest of
this note is the comparison that was made before that, so "today" in it means the time before option C.

## What the programs need

| habit | example | what CPython does |
|---|---|---|
| a registry filled while the module loads | `ROUTES: dict[str, int] = {}` and `ROUTES["a"] = 1` at the top level | one dict, changed during import |
| a store changed by handlers | `db[item.id] = item` in `async def create(item)` | one dict shared by every call, every task and every thread |
| a counter | `COUNT = 0` and `global COUNT; COUNT += 1` | one name rebound by whichever call runs |
| a cache | `if k not in CACHE: CACHE[k] = compute(k)` | one dict that grows |

Every one is a mutable object with a name that any function reaches. Rust refuses the same program: a `static` that is
changed needs `Mutex`, `RefCell` in a `thread_local!` or an atomic, because two paths to one value at once is the
aliasing the ownership rules exist to prevent.

## Options

### A. State stays out of globals

The store is an object that `main` or the framework creates and passes down as an `inout` parameter or a field of
a class. The error says so (`pass it as an inout parameter, or keep it in an object`).

- Soundness: nothing new. Exclusive access holds by the existing borrow rules; a generator that holds `inout` keeps
  the loan as it does today.
- CPython: a program written this way runs unchanged under CPython.
- Cost: a FastAPI handler has no place to receive the store from; the framework would have to pass an application
  object into each handler, which `app.state` and `Depends` already do in FastAPI itself.

### B. `Shared[T]`, an explicit wrapper

`db: Shared[dict[int, Item]] = Shared({})` at module level. Reading and changing go through one statement:
`db.read()` gives a shared borrow, `db.write()` an `inout` borrow, and a borrow cannot be named, stored, returned or
held across a `yield` or an `await`. Each statement that uses it takes the borrow, runs, and gives it back, as
`RefCell::borrow_mut` does for the length of one expression; a second `write()` while one is live is a compile error
where the compiler sees both, and a panic where it cannot (a call from inside the statement that reaches the same
`Shared`).

- Generators: a `yield` inside a statement that holds a borrow is rejected, so a suspended generator holds none.
- Closures and lambdas: they read the global by name, so each use is its own statement and borrows for that statement
  only.
- Coroutines: an `await` inside a statement with a live borrow is rejected, so a task that is suspended holds none,
  and the order in which tasks run cannot make a borrow outlive its statement.
- Re-entrancy: `db.write()[k] = f(k)` where `f` itself writes `db` is the dangerous case. The statement evaluates `f(k)`
  first and takes the borrow after, as Python evaluates the right side before the target, so the borrow is not live
  while `f` runs. A method call `db.write().update(f(k))` evaluates `f(k)` as an argument before the borrow is taken for
  the call. The remaining case is a call whose callee changes the same `Shared` while a borrow is live, such as
  `for x in db.read(): g(x)` where `g` writes: the loop holds the borrow, so the compiler rejects the call whenever
  `g` is known to touch `db`, and the runtime checks a flag per `Shared` in the cases it cannot decide, as `RefCell`
  does.
- Threads: `Shared` is single-threaded. Sharing it across threads needs a lock or an atomic that this option does not
  add, so it is sound only where the runtime is one thread, which an extension module under the GIL is.
- CPython: `Shared` is a class in `typethon` that wraps the value; `read()` and `write()` return the value itself, so
  under CPython a program runs with the same semantics and no checks. A program the compiler accepts never reaches the
  states that `RefCell` would panic on.
- Cost: a new type in the language, two methods, a flag per value for the runtime check, and the rule that a borrow
  cannot cross `yield` or `await`.

### C. A plain global with the same rule

`db: dict[int, Item] = {}` is allowed to change, with each use of the name a borrow for one statement, as in B but
without the wrapper. A function that changes a global is marked by the compiler as writing it, and the check from B
runs on every name that is a module value.

- Soundness: the same as B, with the runtime flag attached to every mutable global instead of to the ones the program
  marked. A reader of the code cannot see which globals are changed: `db[k] = v` looks like a local change.
- CPython: runs unchanged.
- Cost: no new type, but every module value becomes a place where a statement can panic and where an `await` is
  rejected, and a function's signature does not tell its callers that it changes a global. The error message of
  today's `readonly-global` loses its one simple rule ("module values are read-only").

## Recommendation at the time

Keep A until a real program needs more, then add B.

1. A costs nothing and keeps the rule readers learn today: a module value is read-only, so a function's reads of
   globals cannot be affected by a call it makes.
2. B makes the one place that can change state visible in the type, `Shared[...]`, and lets a reviewer or an agent
   search for it. C hides the same state behind a name that looks like an ordinary value.
3. B needs the rule that a borrow cannot be held across `yield` or `await`, which is the rule coroutines need anyway;
   so it should come with `async`, not before it. Until `async def` exists, a handler that changes a store has no
   language construct to be written in, and the option A object passed as a parameter covers every program that
   compiles today.
4. FastAPI's `db` example then becomes `db: Shared[dict[int, Item]] = Shared({})`, a one-line change to the program and
   no change to the handlers beyond `db.write()[item.id] = item`.

What to build first when it is time: the `Shared` type and its two methods in the checker, the one-statement borrow
rule in `mir/borrowck.py`, and the runtime flag in `runtime/`; nothing in `validate/module_values.py` changes, since a `Shared`
global is built before `main()` like any other module value, and only the read-only rule gains an exception for the
methods of `Shared`.
