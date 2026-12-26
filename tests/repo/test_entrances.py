import re
from collections.abc import Iterator
from functools import cache
from pathlib import Path

from typethon.libraries.entries import Entry
from typethon.libraries.registry import LIBRARIES
from typethon.middle.types import INT

ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "src" / "typethon"
HOLDERS = [
    *sorted((SOURCE / "runtime").rglob("*.h")),
    *(path for name in ("codegen", "libraries") for path in sorted((SOURCE / name).rglob("*.py"))),
]
FUNCTION = re.compile(r"\bstatic [^;{}=\"]*?\b(tt_\w+)\([^;{}]*\)[\s\"]*\{")
END = re.compile(r"\n\}|\\n\}")
OUTSIDE = re.compile(
    r"\b(?:getenv|getcwd|realpath|readlink|strerror|gai_strerror|hstrerror|strftime|setlocale|nl_langinfo|inet_ntop"
    r"|sqlite3_errmsg|sqlite3_column_text|sqlite3_column_name)\("
    r"|\b(?:d_name|pw_name|pw_dir|gr_name|h_name|h_aliases|ai_canonname|TT_TM_ZONE|abbr|nodename|TT_PROC_ENVIRON"
    r"|tt_args_values)\b"
)
UNCHECKED = re.compile(r"\b(?:tt_fixed_str|tt_str_new|tt_str_known|tt_text_str|tt_str_view|tt_ascii_view)\(")
FIXED = {
    "tt_decctx_rounding",
    "tt_file_name",
    "tt_response_header",
    "tt_str_cstr",
    "tt_tree_class",
    "tt_web_mime_of",
}
WHOLE = re.compile(r"^(?:static |inline )+[\w ]+?[ *]+(\w+)\(([^;{}]*?)\) \{(.*?)(?:^\}|\}$)", re.MULTILINE | re.DOTALL)
NARROW = r"int|unsigned|unsigned int|u?int(?:8|16|32)_t|char|short|pid_t|mode_t|uid_t|gid_t|uInt|socklen_t"
CUT = re.compile(rf"\((?:{NARROW})\)")
NARROWING = re.compile(rf"{CUT.pattern}\{{\d\}}")
PASSED = re.compile(r"(\w+)\(([^()]*)\)")
WHOLE_NUMBER = rf"\((?:{NARROW}|u?int64_t|time_t|long|suseconds_t|size_t|long long)\)"
ROUNDED = {
    "tt_cmp_if",
    "tt_dec_from_float",
    "tt_dt_sp_stamp",
    "tt_dt_stamp_ok",
    "tt_float_to_int",
    "tt_near_int",
    "tt_ratio",
    "tt_rng_sample",
    "tt_shortest",
    "tt_sleep_start",
    "tt_sock_wait",
    "tt_time_sleep",
    "tt_v_float_int",
}
NARROWED = {
    "tt_any_string",
    "tt_bytearray_push",
    "tt_bytearray_store",
    "tt_bytes_has_byte",
    "tt_file_open_encoded",
    "tt_file_open_fd",
    "tt_fmt_units",
    "tt_heard_restore",
    "tt_ldexp",
    "tt_net_span",
    "tt_percent_int",
    "tt_percent_real",
    "tt_percent_wants",
    "tt_rb_set",
    "tt_rb_span_add",
    "tt_rb_word",
    "tt_rx_push",
    "tt_rx_spread",
    "tt_rx_start_at",
    "tt_socket_put",
    "tt_ucd_kind",
    "tt_ucd_name",
    "tt_ucd_number",
    "tt_ucd_numbered_name",
}


def functions(text: str) -> Iterator[tuple[str, str]]:
    for part in re.split(r"(?=\bstatic )", text):
        if found := FUNCTION.match(part):
            yield found[1], END.split(part[found.end() :], maxsplit=1)[0]


def test_text_of_the_system_is_checked_where_it_enters() -> None:
    unchecked = [
        f"{path.relative_to(SOURCE)}: {name}"
        for path in HOLDERS
        for name, body in functions(path.read_text())
        if OUTSIDE.search(body) and UNCHECKED.search(body)
    ]
    assert unchecked == [], "make the `str` with a `tt_outside_` function of runtime/system/outside.h"


def test_only_text_written_in_the_source_is_taken_unchecked() -> None:
    callers = {name for path in HOLDERS for name, body in functions(path.read_text()) if "tt_fixed_str(" in body}
    assert callers == FIXED, "text that comes from outside goes through runtime/system/outside.h"


def parameters(text: str) -> tuple[str, ...]:
    names = [part.strip() for part in text.replace("\n", " ").split(",")]
    return tuple(re.sub(r"\s*\b\w+$", "", name) for name in names)


def prototypes() -> dict[str, tuple[tuple[str, ...], str]]:
    found = {}
    for path in sorted((SOURCE / "runtime").rglob("*.h")):
        for name, params, body in WHOLE.findall(path.read_text()):
            found[name] = parameters(params), params + "\n" + body
    return found


def declared() -> Iterator[tuple[str, int, str | None]]:
    for overloads in LIBRARIES.natives.values():
        for native in overloads:
            for i, kind in enumerate(native.params):
                limit = native.limits[i] if native.limits else None
                if kind == INT:
                    yield native.c, i, limit.c if limit else None


def test_an_integer_is_declared_with_the_type_and_range_of_its_c_parameter() -> None:
    known = prototypes()
    wrong = [
        f"{c}: parameter {i + 1} is `{known[c][0][i]}` in C and `{limit or 'int64_t'}` in the table"
        for c, i, limit in declared()
        if c in known and known[c][0][i] != (limit or "int64_t")
    ]
    assert wrong == [], "declare the range with a `Limited` type of middle/limits.py"


def entry_tables() -> Iterator[tuple[str, Entry]]:
    for library in LIBRARIES.known:
        for key, derived in library.derived.items():
            held = getattr(derived.emit, "args", ())
            if held and isinstance(held[0], Entry):
                yield key, held[0]


def unlimited(entry: Entry) -> Iterator[str]:
    known = prototypes_once()
    for text in [entry.c] if isinstance(entry.c, str) else [c for kind, c in entry.c.items() if kind == INT]:
        if NARROWING.search(text):
            yield text
        for name, given in PASSED.findall(text):
            for i, part in enumerate(given.split(",")):
                spot = re.fullmatch(r"\s*\{(\d+)\}", part)
                if spot is None or INT not in entry.args[int(spot[1])].kinds:
                    continue
                limit = entry.args[int(spot[1])].limit
                takes = known[name][0][i] if name in known else "int"
                if takes not in (limit.c if limit else "int64_t", "double"):
                    yield text


@cache
def prototypes_once() -> dict[str, tuple[tuple[str, ...], str]]:
    return prototypes()


def test_a_call_written_in_a_table_names_the_range_of_each_integer() -> None:
    wrong = [f"{key}: {text}" for key, entry in entry_tables() for text in unlimited(entry)]
    assert wrong == [], "give the argument `limit=` with a `Limit` of middle/limits.py"


def test_an_integer_is_cut_only_where_it_is_declared() -> None:
    cut = set()
    for name, (_, text) in prototypes().items():
        params, body = text.split("\n", 1)
        wide = "|".join(re.findall(r"\bint64_t (\w+)", params))
        if wide and re.search(rf"{CUT.pattern}(?:{wide})\b(?!\()", body):
            cut.add(name)
    assert cut == NARROWED, "take the parameter as its C type and declare its range in the table of the library"


def test_a_float_becomes_an_integer_only_where_its_range_is_known() -> None:
    cut = set()
    for name, (_, text) in prototypes().items():
        floats = "|".join({"floor", "ceil", "rint", "trunc", "ldexp", *re.findall(r"\bdouble (\w+)", text)})
        if re.search(rf"{WHOLE_NUMBER}\(*(?:{floats})\b", text):
            cut.add(name)
    assert cut == ROUNDED, "use `tt_near_int`, or refuse a value out of range as `tt_seconds_refused` does"
