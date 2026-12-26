# What "safe" means

**A program that the compiler accepts has no undefined behavior, whatever its input is.** It never reads or writes memory outside a
value that is alive, never uses a value after it was freed or given away, never frees one twice, and two of its threads never touch
one value at the same time. It ends with a result, with an exception or with a panic that says why.

This holds because of one rule: **inside typethon there are only valid values.** Every type has a condition, listed below. The
compiler proves that the code of a program keeps it, so the generated C relies on it and does not test it again. A value from
outside is checked where it enters, once, and is refused with an exception when the condition does not hold.

For example, a `str` is always valid UTF-8, so a slice steps over whole characters without looking for broken ones. A file name of
the system may be any bytes. `os.listdir(".")` in a folder that holds the name `b"a\xff"` therefore raises
`UnicodeDecodeError`, and no broken `str` ever exists.

## What each type keeps

| type | what is always true |
|---|---|
| `int` | fits in 64 bits. A result that does not fit raises `OverflowError` |
| `bool` | is 0 or 1 |
| `float` | any IEEE 754 number, `inf` and `nan` included |
| `str` | valid UTF-8, stored with its length in bytes and its number of characters. It may hold a NUL |
| `bytes` | exactly as many bytes as its length says |
| `list[T]`, `tuple[T, ...]` | the first `len` places of its block hold a valid `T` each, and the block is at least that long |
| `dict[K, V]` | the same for its keys and values, no two keys are equal, and the index finds each key |
| `set[T]`, `frozenset[T]` | no two items are equal, and each stands where its hash leads |
| `T \| None` | says whether it holds a value, and holds a valid `T` when it does |
| `A \| B` | its tag names the member it holds |
| `Literal[...]`, an enum | is one of the values that are written |
| `Any` | a whole tree: its texts are valid, no two keys of an object are equal, and a part that two values share is copied before a change |
| a class | each field is valid for its type once `__init__` has set it, and an object that stands for its base has the methods of its own class |
| `Decimal`, `UUID`, `Path` | a number, 128 bits, and a path without `.` parts and doubled `/`, as the class of CPython makes them |
| `Fraction` | in lowest terms, with a denominator above zero |
| `date`, `time`, `datetime`, `timedelta` | in the range of CPython's classes, with a zone that the program has read |
| `Callable[...]`, an iterator, a coroutine | the values it uses live at least as long as it does |
| a file, socket, lock or other handle of a library | its number is its own, or marked as closed. A program cannot read or set the hidden fields that hold it |

## Where values enter

| from | what is checked | what is raised |
|---|---|---|
| the system: arguments, environment variables, names of files, users, hosts and time zones, messages of `sqlite3` | valid UTF-8 | `UnicodeDecodeError`. In the text of an error, each broken byte is shown as `U+FFFD` |
| files, pipes and sockets read as text | the encoding they are read with | `UnicodeDecodeError`, or what `errors=` asks for |
| JSON, a request, a form, a row of `sqlite3` | the type or model that the value enters | `ValueError`, `ValidationError`, the answer 422 or `sqlite3.DataError` |
| a text the program hands to the system | no NUL inside | what CPython raises, mostly `ValueError: embedded null byte` |
| a text that becomes a line of HTTP | no line break inside | what CPython raises |
| an `int` the program hands to a C function | the range of its C type | `OverflowError`, or what CPython raises there |
| Python, in a call of an extension module | the type of the parameter, item by item | `TypeError`, `OverflowError`, or `RuntimeError` for a list or dict whose size changes while it is read |

## What it does not promise

- **A right result.** An index out of range, a deadlock, two tasks that wait for each other or a wrong formula are errors of the
  program, not of memory. They end in an exception, or the program waits.
- **Memory for everything.** A list, dict or text that cannot grow raises `MemoryError`. Where the system refuses any other block,
  the process ends with a message, as a Rust program does. Recursion that fills the stack ends a program with a panic and raises
  `RecursionError` in an extension module.
- **That every block is freed.** Handles that hold each other are kept until the process ends. A leak breaks no condition above.
- **Code that is not typethon.** The C compiler, the system, SQLite, zlib, OpenSSL and CPython are trusted. So is Python code that breaks
  CPython's own rules, as `ctypes` can when it writes into an object that a call is reading.
- **Numbers of files after they are closed.** `os.close(n)` closes whatever file has the number `n` now, as in CPython.

## How it is tested

- Each C function that a program calls is declared with what it does to its arguments: the range of an integer, a text that goes to the
  system, a handle that it keeps, and whether it waits. `tests/repo/test_entrances.py` reads the C and fails when a declaration does
  not match it, or when text of the system becomes a `str` past the one check.
- `tests/compiler/test_bad_values.py` calls each declared function with a NUL in each such text and with integers at and past the ends of
  each range. `tests/server/test_line_breaks.py` puts a line break into every text that an HTTP client takes.
- `tests/fuzz` reads damaged texts, archives and encoded bytes with every parser and compares with CPython.
  `tests/server/test_damaged.py` sends damaged requests to a server and damaged answers to the clients.
- `tests/server/test_failures.py` makes one call of the system after another fail, `malloc` among them.
- The programs of the tests run with AddressSanitizer, UBSan and a count of the blocks that are still allocated at the end.
