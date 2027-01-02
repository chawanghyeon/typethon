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

- [Install](docs/reference/install.md): from the wheel to a first program, a module that Python imports and a package.
- [The language](docs/reference/language.md): the six rules with the error and the edit of each, types,
  differences from CPython and libraries.
- [The command line](docs/reference/cli.md): the C compiler, error output, fixes and `typethon explain`.
- [Python modules](docs/reference/modules.md): extension modules, their boundary and the build backend.
- [What "safe" means](docs/reference/safety.md): the promise, the condition each type keeps and where values are checked.
- [Architecture](docs/internals/architecture.md): the compiler stages, each modeled on rustc, CPython or another
  compiler, and how a program passes through them.
- [The compiler in Rust, inside](docs/internals/compiler.md): its crates, its stages and its library.
- [Testing](docs/internals/testing.md): the kinds of tests and the checks every commit passes.
- [Ownership trials](docs/design/ownership-trials.md): real programs written under the ownership rules, and which
  Python habits stay rejected and why.
- [Python habits](docs/design/python-habits.md): plain typed Python run through the checker, and what each rejection
  led to.
- [Target structure](docs/design/structure.md): the plan that brings the compiler in line with the concept, with the state
  of each step
- [The compiler in Rust](docs/design/rust-compiler.md): why the compiler moves to Rust and libraries out of it, and in which order.
- [Calls of packages](docs/design/package-calls.md): what a module compiled by the compiler in Rust and an installed package can give each other.
- [Next features](docs/design/next-features.md): what the six rules leave out, as threads, with the programs each stops and a
  recommendation
- [Module state](docs/design/module-state.md): module-level values, which are read-only today, and the ways a store
  that handlers change could be allowed.
- [External libraries](docs/design/external-libraries.md): a proposal, not built: how a program could use packages from PyPI and C
  libraries, with counts, measurements and the questions to decide.

## Benchmarks

`uv run python bench/run.py` on an Apple M3 Pro with Apple clang 21.0.0, rustc 1.97.1 and CPython 3.11.17:

| program | Typethon | Rust | CPython (estimated) | Typethon / Rust |
|---|---|---|---|---|
| nbody (steps=5,000,000) | 0.113s | 0.118s | 16.9s | 0.96x |
| sort (rounds=50) | 0.580s | 0.473s | 8.6s | 1.23x |
| words (n_words=2,000,000) | 0.148s | 0.183s | 0.7s | 0.81x |
| scan (n_lines=2,000,000) | 0.407s | 0.459s | 4.2s | 0.89x |
| sort_key (n_items=600,000) | 0.134s | 0.160s | 0.6s | 0.84x |
| sort_records (n_people=600,000) | 0.066s | 0.130s | 0.9s | 0.51x |
| dict_text (n_keys=600,000) | 0.153s | 0.162s | 0.3s | 0.95x |
| dict_ints (n_values=4,000,000) | 0.127s | 0.121s | 1.1s | 1.05x |
| set_ops (n_ids=1,000,000) | 0.138s | 0.272s | 0.5s | 0.51x |
| objects (n_accounts=3,000,000) | 0.343s | 0.365s | 8.3s | 0.94x |
| text_methods (n_lines=600,000) | 0.193s | 0.429s | 1.2s | 0.45x |
| matrix (n_rounds=5,000) | 0.140s | 0.120s | 7.3s | 1.16x |
| format_numbers (n_lines=800,000) | 0.086s | 0.243s | 0.8s | 0.35x |
| concat (n_words=4,000,000) | 0.221s | 0.365s | 2.0s | 0.61x |
| split_join (n_rows=800,000) | 0.333s | 0.342s | 0.9s | 0.98x |
| json_read (n_orders=100,000) | 0.236s | 0.338s | 0.6s | 0.70x |
| json_typed (n_players=300,000) | 0.214s | 0.169s | 0.3s | 1.27x |
| json_write (n_rows=500,000) | 0.228s | 0.192s | 0.8s | 1.19x |
| regex_find (n_lines=400,000) | 0.154s | 0.223s | 0.6s | 0.69x |
| regex_sub (n_records=500,000) | 0.171s | 0.213s | 1.0s | 0.80x |
| file_read (n_lines=1,500,000) | 0.239s | 0.244s | 0.7s | 0.98x |
| closures (n_values=4,000,000) | 0.140s | 0.112s | 4.6s | 1.25x |
| generators (n_items=9,000,000) | 0.331s | 0.251s | 5.4s | 1.32x |
| async_tasks (n_tasks=510,000) | 0.075s | 0.186s | 6.8s | 0.40x |
| datetimes (n_stamps=900,000) | 0.199s | 0.396s | 2.5s | 0.50x |
| decimals (n_lines=1,000,000) | 0.438s | 0.371s | 1.4s | 1.18x |
| graph (n_nodes=300,000) | 0.135s | 0.105s | 1.0s | 1.29x |
| bytes_scan (n_records=1,500,000) | 0.182s | 0.182s | 2.7s | 1.00x |
| tree (n_keys=400,000) | 0.214s | 0.167s | 1.1s | 1.28x |
| tokenizer (n_lines=450,000) | 0.223s | 0.174s | 4.8s | 1.28x |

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
- `format_numbers` rounds to a fixed number of digits in 128-bit integers and gives every digit CPython gives, where Rust's `{:.2}` runs
  an algorithm for any number of digits.
- In `scan` and `tokenizer`, `src[i]` gives a text of one character, a static one for an ASCII character, where Rust indexes a
  `Vec<char>`.
