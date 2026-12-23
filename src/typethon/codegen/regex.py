from collections.abc import Sequence

from typethon.codegen.headers import REGEX, header
from typethon.codegen.unicode import ranges
from typethon.middle.program import Program
from typethon.middle.regex_compile import Regex

UNICODE_TABLES = "tt_re_unicode_tables"
MODEL_TABLES = "tt_model_unicode_tables"
MATCHES = "tt_model_matches"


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


def matcher(name: str, tables: bool) -> list[str]:
    return [header(REGEX), *([unicode_definition(name)] if tables else [])]


def pattern_case(k: int, regex: Regex) -> str:
    more = MODEL_TABLES if regex.unicode else "NULL"
    return f"case {k}: return tt_regex_search(tt_model_code_{k}, {more}, s->ptr, s->len);"


def pattern_functions(prog: Program, functions: list[str]) -> list[str]:
    if not any(MATCHES in text for text in functions):
        return []
    codes = [words_table(f"tt_model_code_{k}", regex.code) for k, regex in enumerate(prog.patterns)]
    cases = " ".join(pattern_case(k, regex) for k, regex in enumerate(prog.patterns))
    body = f"(void)line; switch (id) {{ {cases} default: return false; }}"
    matches = f"static bool {MATCHES}(int64_t id, tt_str *s, int line) {{ {body} }}"
    return [*matcher(MODEL_TABLES, reads_unicode(prog.patterns)), *codes, matches]
