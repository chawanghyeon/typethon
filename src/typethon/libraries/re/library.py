import ast

from typethon.codegen.intrinsics import c_string
from typethon.codegen.unicode import table
from typethon.libraries.re.matcher import REGEX, matcher, reads_unicode, words_table
from typethon.libraries.re.module import lower_re
from typethon.libraries.re.patterns import Compiled
from typethon.libraries.re.prelude import NATIVES, RE_MODULE, RE_RUN_TIME, REGEX_BUILD
from typethon.libraries.re.regex_compile import (
    CASED_LIMIT,
    MAXGROUPS,
    RUN_TIME_COMPILER,
    RUN_TIME_PATTERN,
    Regex,
    case_partners,
    cased_ranges,
)
from typethon.middle.library import Emitted, Expansion, Header, Library, Part, Phase, Picked, Stage, Support, Variant
from typethon.middle.types import BYTES

REGEX_PARSE = "text/regex_parse.h"
NAME = "re"
TABLES = "tt_rx_unicode_tables"


def by_name(kind: str, method: str) -> Variant:
    return Variant(f"{kind}.${method}_named", 0, "which", Picked.TEXT)


def match_variants(kind: str) -> dict[str, tuple[Variant, ...]]:
    whole = Variant(f"{kind}.$whole", 0, "which", Picked.NOTHING)
    placed = {f"{kind}.{name}": (by_name(kind, name),) for name in ("start", "end", "span")}
    return {f"{kind}.group": (whole, by_name(kind, "group")), **placed}


VARIANTS = {
    "$re_compiled": (Variant("$re_compiled_text", 0, "pattern", Picked.TEXT),),
    "$re_subn_f": (Variant("$re_subn_s", 1, "repl", Picked.TEXT),),
    "RePattern.sub": (Variant("RePattern.$sub_text", 0, "repl", Picked.TEXT),),
    "RePattern.subn": (Variant("RePattern.$subn_text", 0, "repl", Picked.TEXT),),
    "$re_escape": (Variant("$reb_escape", 0, "text", Picked.TYPE, (BYTES,)),),
    **match_variants("ReMatch"),
    **match_variants("ReBytesMatch"),
}
COMPILER_USES = frozenset(("repr", "isidentifier", "isalpha"))


def program_tables(k: int, regex: Regex) -> list[str]:
    linear = [words_table(f"tt_rx_linear_{k}", regex.linear)] if regex.linear else []
    return [words_table(f"tt_rx_code_{k}", regex.code), *linear, names_table(k, regex)]


def names_table(k: int, regex: Regex) -> str:
    items = ", ".join(c_string(name)[0] for name in regex.names)
    return f"static const char *const tt_rx_names_{k}[] = {{{items}}};"


def program_entry(k: int, regex: Regex) -> str:
    pattern, size = c_string(regex.pattern)
    more = TABLES if regex.unicode or regex.lowers else "NULL"
    linear = f"tt_rx_linear_{k}" if regex.linear else "NULL"
    counts = f"{size}, {regex.groups}, {regex.flags}"
    return f"{{tt_rx_code_{k}, {linear}, {more}, {pattern}, {counts}, tt_rx_names_{k}}}"


def flat_table(name: str, pairs: list[tuple[int, int]]) -> str:
    return table(name, [value for pair in pairs for value in pair])


def pattern_compiler() -> list[Part]:
    limits = f"#define TT_RP_MAXGROUPS INT64_C({MAXGROUPS})\n#define TT_RX_CASED_LIMIT {CASED_LIMIT}"
    tables = [flat_table("tt_rx_cased", cased_ranges()), flat_table("tt_rx_partners", case_partners())]
    return [limits, *tables, Header(REGEX_PARSE), Header(REGEX_BUILD)]


def run_time_parts(emitted: Emitted, tables: bool) -> list[Part]:
    if RUN_TIME_PATTERN not in emitted.functions:
        return []
    more = f"#define TT_RX_MORE {TABLES if tables else 'NULL'}"
    return [more, Header(RE_RUN_TIME), *(pattern_compiler() if RUN_TIME_COMPILER in emitted.functions else [])]


def support(emitted: Emitted) -> Support:
    if not isinstance(emitted.kept, Compiled):
        return Support()
    found, compiles = emitted.kept.regexes, RUN_TIME_COMPILER in emitted.functions
    tables = compiles or reads_unicode(found)
    out = matcher(TABLES, tables, compiles or any(regex.lowers for regex in found))
    for k, regex in enumerate(found):
        out += program_tables(k, regex)
    entries = [program_entry(k, regex) for k, regex in enumerate(found)] or ["{0}"]
    out.append(f"static const tt_rx_prog tt_rx_progs[] = {{{', '.join(entries)}}};")
    parts = [*out, Header(RE_MODULE), *run_time_parts(emitted, tables)]
    return Support(parts, COMPILER_USES if compiles else frozenset())


def compile_patterns(tree: ast.Module, expansion: Expansion) -> None:
    found = lower_re(tree, expansion.errors)
    if found is not None:
        expansion.kept[NAME] = found


LIBRARY = Library(
    NAME,
    NATIVES,
    variants=VARIANTS,
    typing_names={"Match": "Match", "Pattern": "Pattern"},
    support=support,
    headers=(
        Header(REGEX, late=True),
        Header(RE_MODULE, needs=(REGEX,), late=True),
        Header(RE_RUN_TIME, needs=(RE_MODULE,), late=True),
        Header(REGEX_PARSE, needs=(RE_RUN_TIME,), late=True),
        Header(REGEX_BUILD, needs=(REGEX_PARSE,), late=True),
    ),
    stages=(Stage(Phase.ENUMS, compile_patterns),),
    packages=("re",),
    pure=("re.compile",),
    writes=("ReBytes*", "ReError", "ReMatch", "RePattern", "ReTemplate"),
)
