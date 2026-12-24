import unicodedata
from functools import cache

from typethon.codegen.headers import header
from typethon.codegen.unicode import case_changes, table
from typethon.middle.types import ClassT, FormatT

EMAIL = FormatT("str", "EmailStr")
NAME_EMAIL = ClassT("NameEmail")
READERS = ("text/email.h", "text/email_check.h")
LIMIT = 0x110000
KINDS = {"Cc": 5, "Zs": 3, "Zl": 4, "Zp": 4}
LETTERS = {"L": 1, "N": 1, "P": 1, "S": 1, "M": 2}
WORD, SPACE, DOT = 8, 16, 32


def flags_of(code: int) -> int:
    c = chr(code)
    category = unicodedata.category(c)
    kind = KINDS.get(category) or LETTERS.get(category[0]) or 6
    word = WORD if c.isalnum() else 0
    space = SPACE if c.isspace() else 0
    dot = DOT if "002E" in unicodedata.decomposition(c).split() else 0
    return kind | word | space | dot


@cache
def runs() -> tuple[int, ...]:
    found: list[int] = []
    previous = -1
    for code in range(LIMIT):
        flags = flags_of(code)
        if flags != previous:
            found += [code, flags]
            previous = flags
    return tuple(found)


@cache
def lowered() -> tuple[tuple[int, int], ...]:
    return tuple((code, ord(mapped)) for code, mapped in case_changes("lower") if len(mapped) == 1)


def email_definitions() -> list[str]:
    classes, lower = runs(), lowered()
    pairs = [value for pair in lower for value in pair]
    return [
        f"{table('tt_email_runs', list(classes))}\n#define TT_EMAIL_RUNS {len(classes) // 2}",
        f"{table('tt_email_lower', pairs)}\n#define TT_EMAIL_LOWER {len(lower)}",
        *map(header, READERS),
    ]
