# The compiler in Rust

The plan that moves the compiler from Python to Rust and libraries out of the compiler, decided on 2026-12-31. The Concept in
`CLAUDE.md` holds the rules.

## Why

About 150,000 lines of the compiler are Python, and 61,000 of them serve single libraries such as FastAPI and pydantic. Measured on an
Apple M3 Pro: building `print(1)` takes 0.57 s, checking four real programs of about 1,000 lines 2.2 to 6.6 s, and the whole test suite 11.6
minutes. Of the time of the suite, 59 % was the compiler, 21 % running programs and 19 % the C compiler.

## Who writes what

| part | language |
|---|---|
| the compiler | Rust, with a parser of Python that exists, such as the one of ruff |
| lists, dicts, sets, texts, JSON, CSV, HTTP and the rest of the standard library | typethon |
| calls of the system, values that cross to Python, cryptography | Rust |

`list[T]` is typethon because its code is made for each `T`, which a compiled Rust library does not know. It needs commands that take, read,
write and free raw memory. Only the standard library may use them. Rust opens `unsafe` to every program; typethon does not, so a memory error
can only come from the standard library, the compiler or a called C extension. The output goes through C at first, as today.

## Speed is part of the design

Each cause of today's slowness has one answer, and none of them is added later:

| cause today | answer |
|---|---|
| each program analyses its libraries again | a library is checked and compiled once and stored, as rustc's `rlib`; a generic function is stored as checked MIR |
| the compiler runs in Python | Rust, with trees in arenas named by numbers |
| each program compiles the text of the runtime | the runtime is compiled once and linked |
| a changed line compiles everything again | results are stored for each function; callers read only its signature |
| the tests start one compiler for each program | one process checks all programs, and each test covers one rule |

A stage is not done while it misses its times. The times are measured at every stage and written here.

## Order

1. Today's compiler is frozen: only wrong results and memory errors are fixed.
2. The smallest language in Rust: functions, numbers, `if`, loops, and a module that Python imports. Its times decide whether the plan holds.
3. Classes, ownership, generics, and lists, dicts, sets and texts in typethon.
4. Calls of installed Python packages.
5. Libraries as typethon packages. How a library writes code from a class, as pydantic does, gets a design of its own first.
6. When the new compiler passes the tests of the language, the old one is deleted.
