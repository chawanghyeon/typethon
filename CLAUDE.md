# typethon

## Concept

typethon is a language with Python's syntax whose types and ownership are checked before it runs. It has no garbage collector, is
memory safe and aims at Rust's speed. A Python project replaces one file at a time: Python imports the compiled module, and the
module may call installed Python packages. Compiling existing programs as they are is not a goal; the compiler names each edit a
file needs. The compiler moves from Python to Rust, as `docs/design/rust-compiler.md` plans.

**The first line of a function is its contract. Inside a function the compiler works things out; between functions it
trusts only what is written.** Rust draws the line at the same place. Every rule below follows from it.

1. **Signatures and fields are typed.** Every parameter, result and field has a type. A local variable needs none.
2. **A parameter is read-only.** A function that changes what it is given writes `inout[T]`, a method that changes its
   object writes `self: inout[Self]`, a function that keeps what it is given writes `own[T]`, one that returns a part of
   what it was given or of a module value writes `-> borrow[T]`, and one that changes a module value, or lends a part of it
   that the caller changes, names it in `global`. A function that only calls one of these writes nothing for it.
3. **Each value has one owner, and is changed through one name at a time.** Handing a value over ends the use of the old
   name; to go on using both, write the copy. Numbers, texts and tuples of them never change, so they are shared freely.
   Tasks share module values only: a local that a task reads is handed over with `own`.
4. **A value of unknown shape exists only at the edge.** `Any` is a JSON value from outside. It enters a typed variable or
   a model, which checks it, before the program computes with it.
5. **A rejection comes with its edit.** Every error says what to write and where, and `check --fix` writes it wherever
   there is one answer.
6. **Python's syntax keeps Python's meaning.** A typethon file is a normal `.py` file, and an operator gives Python's answer or
   stops, never another answer silently. Messages, the order of a set and details of libraries may differ.
7. **The compiler knows the language only.** Libraries are packages written in typethon. Only the standard library may use raw
   memory; a program cannot.

When a program is rejected, do not add a rule, an inference or a special case so that it passes. Ask in this order:

1. Do the rules already allow it? Then the compiler has a bug: fix the cause.
2. Do they forbid it? Then keep rejecting it, and make the error and its fix exact.
3. Would a rule have to change? Then stop and ask the user, with the number of places it affects in real programs.

The compiler guesses nothing that a signature leaves out. It reads the body of another function only for a fact that has no
written form, such as which module values the function reads, only to reject a program, and the error names the calls that
lead there. While a lent result lives, every parameter and module value that can hold its type stays borrowed.

## Commits

`scripts/check --quick` must pass before every commit, and a commit that passed it goes to `main` at once. It takes about a
minute on macOS with four workers and runs the lint, type and import checks, the tests of the repository's own rules, the error
of every program of `tests/ui` when the compiler changed, the programs and test modules that changed or use a library that
changed, and the programs of `tests/support/representatives.txt`, which `tests/support/chosen.py` picks. The pre-commit hook runs it on
the staged files alone, which `scripts/export-index` copies to `~/.cache/typethon/staged`, so a commit of part of the work tree is
checked as committed, as the pre-commit framework stashes what is unstaged. Run `git config core.hooksPath .githooks` once per clone.
`scripts/check` runs everything but the programs of `tests/support/covered.txt`, whose every line of the compiler and function of
the runtime another program reaches too. It runs in the background once at the end of each larger piece of work, and a failure is
fixed before anything else is done. `scripts/check --all` also runs those, and each program with `-O3`, once when all the work is
done. No hook and no server runs them. `scripts/check-linux` runs `scripts/check` in an Ubuntu container with CPython
3.14, where macOS runs the 3.11 of `.python-version`, so both ends of `requires-python` are checked, once when all the work is
done. colima provides `docker` on this machine; the script starts colima when docker is down and stops it afterward, so the
4 GiB VM does not stay running. Results are kept by content, so a check that already passed is not run again.

## Compiler stages and tests

The stage table and the test kinds live in the docs, one place for people and agents alike:

@docs/internals/architecture.md

@docs/internals/testing.md

## Enforced rules

- Cyclomatic complexity 10, at most 6 returns, 12 branches, 50 statements and 5 arguments per function (ruff).
- Every parameter and return value is annotated (ruff `ANN`), and `ty check` passes.
- No `_name` functions, methods or classes; a module boundary is the unit of privacy.
- No comments or docstrings, except `# noqa` and `# type: ignore`.
- At most 1000 lines per file.
- No C call in `runtime/` passes a variable's address to a nested call in one argument and reads the variable in another,
  because C11 6.5.2.2p10 leaves the order of argument evaluation unspecified: x86_64 gcc evaluates right to left.
  `tests/repo/test_layout.py` checks it.
- A `str` that a failing call returns points into the literal pool, as Rust's empty `String` holds a dangling non-null
  pointer, because adding even 0 to a null pointer is undefined before C2y and clang 17's UBSan stops the program on it.
  `tests/repo/test_layout.py` checks the runtime and the generated C.
- A node the compiler writes in place of the program's code is made with `placed`, which keeps that code beside its
  position, and a message or fix prints a node with `source_text`, so it never shows code the program does not hold;
  `tree_text` prints the tree itself for generated code. `tests/repo/test_layout.py` fails on `ast.copy_location` or
  `ast.unparse` outside `syntax/astutil.py`.
- Dispatch on AST node kinds with one method per kind (`stmt_If`, `into_BinOp`), as `ast.NodeVisitor` does.
- One implementation lives in one place: `tests/repo/test_duplicates.py` fails when a function fragment of 20 or more AST
  nodes, with local names renamed, appears twice in `src`, `tests` or `bench/run.py`, or when a `runtime/` header line of
  40 or more characters appears twice, or when a string of 40 or more characters between `;`, `{` and `}` in `src`
  (generated C or a message) appears twice or repeats a `runtime/` header line.
