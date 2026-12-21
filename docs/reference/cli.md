# The command line

`--sanitize` builds with AddressSanitizer and UBSan. The C compiler is `CC` if it is set, otherwise the one CPython was
built with (`sysconfig`'s `CC`), and `CFLAGS` is added after typethon's flags, as setuptools reads them; warnings stay
warnings, so a newer compiler's new warning does not stop an install, while the test suite adds `-Werror`. Two
warnings stay off. Unused functions and parameters: the runtime is emitted whole, whether or not the program calls each
of its functions, and each helper takes the source line whether or not it raises. The helpers of each list, dict, set,
tuple and optional type are emitted only when the program, the runtime or another emitted helper names them, as a
linker's `--gc-sections` keeps only reachable sections; that leaves a fifth less C and the same compile time, since
clang drops an unused static function cheaply. Uninitialized
reads: the borrow checker proves every read follows an assignment, clang's own analysis tripled its memory on long
functions, and `tests/test_emit.py` still runs it on every test program. `mir` prints each function's MIR
before the borrow check, as rustc's `-Zunpretty=mir` does, so a rejected program can be inspected. `build` refuses an output path that would write over the source file or its C, as gcc refuses an input that is
also its output. A rejected program reports every error that does not follow from another, as rustc does: all problems in the
top-level shape, otherwise all problems in class fields and signatures, otherwise the first type error of each
function and the first borrow error of each function that type-checks. It prints each error with its code, its source line and a
mark under the span, as rustc does; `--format json` prints the same errors to stdout as a list of objects with
`code`, `message`, `file`, `start` and `end` (lines and columns from 1, columns in characters, the end exclusive, as
ruff's JSON output and LSP ranges count them), `notes` and `fix`. Each fix is `safe` when the fixed program
behaves under CPython as the original was meant to and there is one way to write it, `unsafe` when it may change
what CPython does or guesses one of several intents, and `display` when only a person can choose, as ruff
classifies its fixes; the help line names the kind. `check --fix` applies the safe fixes to the file and reports
what is left, and `--unsafe-fixes` applies the unsafe ones too. `check --module` checks an extension module
without building it. `typethon explain CODE` prints what a code means, with a rejected program and the accepted one,
as `rustc --explain` does, and `typethon explain` lists every code. C that the compiler rejects is a compiler bug: it is reported as an internal compiler error with exit code 101, as
rustc reports one, and so is an error that names a variable the compiler made rather than one in the program.
