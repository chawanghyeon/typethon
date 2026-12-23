# typethon

`scripts/check` must pass before every commit; the pre-commit hook runs it on the staged files alone, which
`scripts/export-index` copies to `~/.cache/typethon/staged`, so a commit of part of the work tree is checked as
committed, as the pre-commit framework stashes what is unstaged. While editing, run `scripts/check --quick`:
the same lint, type and import checks, the duplicate, layout and `tests/ui` tests, and the `tests/run` and `bench`
programs that changed, in about two seconds. Run `git config core.hooksPath .githooks` once per clone.
`scripts/check-linux` runs it in an Ubuntu container with CPython 3.14, where macOS runs the 3.11 of `.python-version`,
so each commit is checked on both ends of `requires-python`. colima provides `docker` on this machine; the script starts
colima when docker is down and stops it afterward, so the 4 GiB VM does not stay running.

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
