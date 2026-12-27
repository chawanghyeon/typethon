import re

from typethon.middle.exceptions import ancestors
from typethon.middle.program import Program


def error_code(name: str) -> str:
    return "TT_" + re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


def exception_code(prog: Program, name: str) -> str:
    bases = prog.exceptions
    return f"(tt_error)(TT_USER + {list(bases).index(name)})" if name in bases else error_code(name)


def error_test(prog: Program, errors: tuple[str, ...], subject: str) -> str:
    bases = prog.exceptions
    names = [n for n in bases.every() if set(ancestors(n, bases)) & set(errors)]
    known = [f"({subject}).error == {exception_code(prog, n)}" for n in names]
    return " || ".join([*known, *(f"TT_IS_ALSO(&({subject}), {exception_code(prog, e)})" for e in errors)])


def raised_test(prog: Program, errors: tuple[str, ...]) -> str:
    return error_test(prog, errors, "tt_raised")
