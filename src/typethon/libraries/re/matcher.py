from collections.abc import Sequence

from typethon.codegen.unicode import ranges
from typethon.libraries.re.regex_compile import Regex, lower_pairs
from typethon.middle.library import Header, Part

REGEX = "text/regex.h"
UNICODE_TABLES = "tt_re_unicode_tables"


def words_table(name: str, words: tuple[int, ...]) -> str:
    return f"static int32_t {name}[] = {{{', '.join(map(str, words))}}};"


def code_table(regex: Regex) -> str:
    return words_table("code", regex.code)


def flat(prop: str) -> str:
    return ", ".join(str(v) for pair in ranges(prop) for v in pair)


def lowered_by(lowers: bool) -> str:
    if not lowers:
        return ""
    pairs = ", ".join(str(v) for pair in lower_pairs() for v in pair)
    found = "int64_t k = tt_lower_bound(l, TT_LEN(l) / 2, 2, c); "
    return (
        f"if (category == 6) {{ static const uint32_t l[] = {{{pairs}}}; {found}"
        "return k < TT_LEN(l) / 2 && l[2 * k] == c ? l[2 * k + 1] : c; } "
    )


def unicode_definition(name: str = UNICODE_TABLES, lowers: bool = False) -> str:
    tables = " ".join(
        f"static const uint32_t {n}[] = {{{flat(p)}}};"
        for n, p in (("d", "isdecimal"), ("s", "isspace"), ("w", "isalnum"))
    )
    pick = "const uint32_t *r = category == 0 ? d : category == 2 ? s : w; "
    count = "int64_t n = category == 0 ? TT_LEN(d) / 2 : category == 2 ? TT_LEN(s) / 2 : TT_LEN(w) / 2; "
    head = f"static uint32_t {name}(int category, uint32_t c)"
    return f"{head} {{ {lowered_by(lowers)}{tables} {pick}{count}return tt_in_ranges(c, r, n); }}"


def reads_unicode(regexes: Sequence[Regex]) -> bool:
    return any(r.unicode or r.lowers for r in regexes)


def matcher(name: str, tables: bool, lowers: bool = False) -> list[Part]:
    return [Header(REGEX), *([unicode_definition(name, lowers)] if tables else [])]
