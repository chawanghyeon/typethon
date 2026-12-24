from collections.abc import Sequence

from typethon.codegen.unicode import ranges
from typethon.libraries.re.regex_compile import Regex
from typethon.middle.library import Header, Part

REGEX = "text/regex.h"
UNICODE_TABLES = "tt_re_unicode_tables"


def words_table(name: str, words: tuple[int, ...]) -> str:
    return f"static const int32_t {name}[] = {{{', '.join(map(str, words))}}};"


def code_table(regex: Regex) -> str:
    return words_table("code", regex.code)


def flat(prop: str) -> str:
    return ", ".join(str(v) for pair in ranges(prop) for v in pair)


def unicode_definition(name: str = UNICODE_TABLES) -> str:
    tables = " ".join(
        f"static const uint32_t {n}[] = {{{flat(p)}}};"
        for n, p in (("d", "isdecimal"), ("s", "isspace"), ("w", "isalnum"))
    )
    pick = "const uint32_t *r = category == 0 ? d : category == 2 ? s : w; "
    count = "int64_t n = category == 0 ? TT_LEN(d) / 2 : category == 2 ? TT_LEN(s) / 2 : TT_LEN(w) / 2; "
    head = f"static bool {name}(int category, uint32_t c)"
    return f"{head} {{ {tables} {pick}{count}return tt_in_ranges(c, r, n); }}"


def reads_unicode(regexes: Sequence[Regex]) -> bool:
    return any(r.unicode for r in regexes)


def matcher(name: str, tables: bool) -> list[Part]:
    return [Header(REGEX), *([unicode_definition(name)] if tables else [])]
