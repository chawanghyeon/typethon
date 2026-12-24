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

## Documentation

- [The language](docs/reference/language.md): the six rules with the error and the edit of each, types,
  differences from CPython and libraries.
- [The command line](docs/reference/cli.md): the C compiler, error output, fixes and `typethon explain`.
- [Python modules](docs/reference/modules.md): extension modules, their boundary and the build backend.
- [Architecture](docs/internals/architecture.md): the compiler stages, each modeled on rustc, CPython or another
  compiler, and how a program passes through them.
- [Testing](docs/internals/testing.md): the kinds of tests and the checks every commit passes.
- [Ownership trials](docs/design/ownership-trials.md): real programs written under the ownership rules, and which
  Python habits stay rejected and why.
- [Python habits](docs/design/python-habits.md): plain typed Python run through the checker, and what each rejection
  led to.
- [Target structure](docs/design/structure.md): the plan that brings the compiler in line with the concept, with the state
  of each step
- [Module state](docs/design/module-state.md): module-level values, which are read-only today, and the ways a store
  that handlers change could be allowed.

## Benchmarks

`uv run python bench/run.py` on an Apple M3 Pro with Apple clang 21.0.0, rustc 1.97.1 and CPython 3.11.17:

| program | Typethon | Rust | CPython (estimated) | Typethon / Rust |
|---|---|---|---|---|
| nbody (steps=5,000,000) | 0.116s | 0.119s | 15.9s | 0.97x |
| sort (rounds=50) | 0.596s | 0.502s | 8.2s | 1.19x |
| words (n_words=2,000,000) | 0.204s | 0.183s | 0.5s | 1.11x |
| scan (n_lines=2,000,000) | 0.672s | 0.462s | 4.0s | 1.45x |

`bench/NAME.py` and `bench/rust/src/bin/NAME.rs` do the same work. The Rust side uses the crate a Rust program would:
`serde_json` for JSON, `regex` for patterns, `memchr` for bytes, `chrono` for dates, `rust_decimal` for decimals and `tokio` for tasks.
Each program's size is a literal in its source, and `bench/run.py` rewrites that literal in both sources alike, so both
compilers see the same constant. Each time is the shortest of three runs. CPython runs the program at a smaller size; the estimate
subtracts the interpreter's start-up time, measured with `python -c pass`, scales the rest by the size ratio and
adds the start-up back. `bench/run.py` fails when a program takes over 1.15 times its share of Rust's time in this table.

- typethon hashes texts with SipHash-1-3 and a random key per process, as CPython and Rust's `HashMap` do, so an attacker who
  picks the keys cannot make them collide. Integers it hashes as CPython does, where `HashMap` uses SipHash for them too, which is
  why `set_ops` takes less time than the Rust program.
- `sort` indexes a list by hand: an index may be negative and an `int` that leaves 64 bits raises, which Rust's release build
  does not check.
- In `scan` and `tokenizer`, `src[i]` gives a text of one character, a static one for an ASCII character, where Rust indexes a
  `Vec<char>`.
