from typethon.codegen.headers import RE_MODULE, RE_RUN_TIME, REGEX, REGEX_COMPILER, header
from typethon.codegen.intrinsics import c_string
from typethon.codegen.regex import unicode_definition, words_table
from typethon.codegen.unicode import table
from typethon.middle.program import Program
from typethon.middle.regex_compile import (
    CASED_LIMIT,
    MAXGROUPS,
    RUN_TIME_COMPILER,
    RUN_TIME_PATTERN,
    Regex,
    case_partners,
    cased_ranges,
)

TABLES = "tt_rx_unicode_tables"
MODEL_TABLES = "tt_model_unicode_tables"
MATCHES = "tt_model_matches"
COMPILER_USES = {"repr", "isidentifier", "isalpha"}


def program_tables(k: int, regex: Regex) -> list[str]:
    linear = [words_table(f"tt_rx_linear_{k}", regex.linear)] if regex.linear else []
    return [words_table(f"tt_rx_code_{k}", regex.code), *linear, names_table(k, regex)]


def names_table(k: int, regex: Regex) -> str:
    items = ", ".join(c_string(name)[0] for name in regex.names)
    return f"static const char *const tt_rx_names_{k}[] = {{{items}}};"


def program_entry(k: int, regex: Regex) -> str:
    pattern, size = c_string(regex.pattern)
    more = TABLES if regex.unicode else "NULL"
    linear = f"tt_rx_linear_{k}" if regex.linear else "NULL"
    counts = f"{size}, {regex.groups}, {regex.flags}"
    return f"{{tt_rx_code_{k}, {linear}, {more}, {pattern}, {counts}, tt_rx_names_{k}}}"


def compiles_patterns(prog: Program) -> bool:
    return RUN_TIME_COMPILER in prog.funcs


def regex_uses(prog: Program) -> set[str]:
    return COMPILER_USES if compiles_patterns(prog) else set()


def flat_table(name: str, pairs: list[tuple[int, int]]) -> str:
    return table(name, [value for pair in pairs for value in pair])


def pattern_compiler() -> list[str]:
    limits = f"#define TT_RP_MAXGROUPS INT64_C({MAXGROUPS})\n#define TT_RX_CASED_LIMIT {CASED_LIMIT}"
    tables = [flat_table("tt_rx_cased", cased_ranges()), flat_table("tt_rx_partners", case_partners())]
    return [limits, *tables, *map(header, REGEX_COMPILER)]


def run_time_functions(prog: Program, tables: bool) -> list[str]:
    if RUN_TIME_PATTERN not in prog.funcs:
        return []
    more = f"#define TT_RX_MORE {TABLES if tables else 'NULL'}"
    return [more, header(RE_RUN_TIME), *(pattern_compiler() if compiles_patterns(prog) else [])]


def reads_unicode(regexes: list[Regex]) -> bool:
    return any(r.unicode for r in regexes)


def matcher(name: str, tables: bool) -> list[str]:
    return [header(REGEX), *([unicode_definition(name)] if tables else [])]


def regex_functions(prog: Program) -> list[str]:
    if prog.regexes is None:
        return []
    found = prog.regexes
    tables = compiles_patterns(prog) or reads_unicode(found)
    out = matcher(TABLES, tables)
    for k, regex in enumerate(found):
        out += program_tables(k, regex)
    entries = [program_entry(k, regex) for k, regex in enumerate(found)] or ["{0}"]
    out.append(f"static const tt_rx_prog tt_rx_progs[] = {{{', '.join(entries)}}};")
    return [*out, header(RE_MODULE), *run_time_functions(prog, tables)]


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
