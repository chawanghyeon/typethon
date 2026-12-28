import unicodedata
from functools import cache

from typethon.codegen.unicode import case_changes, table
from typethon.middle.types import ClassT, FormatT

EMAIL = FormatT("str", "EmailStr")
NAME_EMAIL = ClassT("NameEmail")
EMAIL_TEXT, EMAIL_CHECK = "text/email.h", "text/email_check.h"
LIMIT = 0x110000
KINDS = {"Cc": 5, "Zs": 3, "Zl": 4, "Zp": 4}
LETTERS = {"L": 1, "N": 1, "P": 1, "S": 1, "M": 2}
WORD, SPACE, DOT, OPEN, BESIDE = 8, 16, 32, 64, 128
SIDES = {"L": 256, "R": 512, "AL": 512, "AN": 1024, "EN": 2048, "NSM": 4096}
KANA = 32768
SCRIPTS = {"GREEK": 8192, "HEBREW": 16384, "HIRAGANA": KANA, "HENTAIGANA": KANA, "KATAKANA": KANA, "CJK": KANA}
IN_LABELS = ("Ll", "Lu", "Lo", "Lm", "Nd", "Mn", "Mc")
ALSO_OPEN = (0x6FD, 0x6FE, 0xF0B, 0x3007)
HAN_MARKS = (0x3005, 0x3007)
GAPS = ((0x1100, 0x1200), (0x20D0, 0x2100), (0x3031, 0x3036), (0xA960, 0xA980), (0xD7B0, 0xD800), (0x1D100, 0x1D250))
SHUT = frozenset((0x640, 0x7FA, 0x302E, 0x302F, 0x303B, *(code for gap in GAPS for code in range(*gap))))
CHECKED_BESIDE = frozenset((0xB7, 0x375, 0x5F3, 0x5F4, 0x30FB, *range(0x660, 0x66A), *range(0x6F0, 0x6FA)))


def label_flags(code: int, category: str) -> int:
    c = chr(code)
    script = KANA if code in HAN_MARKS else SCRIPTS.get(unicodedata.name(c, "").split(" ")[0], 0)
    known = script | SIDES.get(unicodedata.bidirectional(c), 0)
    if code in CHECKED_BESIDE:
        return known | BESIDE
    return known | (OPEN if code in ALSO_OPEN or (category in IN_LABELS and code not in SHUT) else 0)


def flags_of(code: int) -> int:
    c = chr(code)
    category = unicodedata.category(c)
    kind = KINDS.get(category) or LETTERS.get(category[0]) or 6
    word = WORD if c.isalnum() else 0
    space = SPACE if c.isspace() else 0
    dot = DOT if "002E" in unicodedata.decomposition(c).split() else 0
    return kind | word | space | dot | (label_flags(code, category) if kind < KINDS["Zs"] else 0)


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


def host_letters() -> list[str]:
    lower = ((code, ord(mapped)) for code, mapped in case_changes("lower") if len(mapped) == 1)
    return [table("tt_wurl_lower", [value for pair in lower for value in pair])]


def email_classes() -> list[str]:
    classes = runs()
    return [f"{table('tt_email_runs', list(classes))}\n#define TT_EMAIL_RUNS {len(classes) // 2}"]
