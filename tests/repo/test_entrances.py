import re
from collections.abc import Iterator, Mapping
from pathlib import Path

from support.c_calls import Function, callers, calls, handed_on, runtime_functions
from support.c_calls import functions as c_functions
from support.declared import entry_calls, entry_tables

from typethon.codegen.intrinsics import MAY_WAIT, OPENS_PATH, TEMPLATES
from typethon.codegen.text_parts import BYTES_LIST_DEFS, FILE_LIST_DEFS
from typethon.libraries.entries import Entry
from typethon.libraries.registry import LIBRARIES
from typethon.middle.natives import Native
from typethon.middle.types import BOOL, INT, NONE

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
    "tt_digest_name",
    "tt_file_name",
    "tt_response_header",
    "tt_str_cstr",
    "tt_tree_class",
    "tt_web_mime_of",
}
NARROW = r"int|unsigned|unsigned int|u?int(?:8|16|32)_t|char|short|pid_t|mode_t|uid_t|gid_t|uInt|socklen_t"
CUT = re.compile(rf"\((?:{NARROW}|unsigned char|unsigned short)\)")
NARROWING = re.compile(rf"{CUT.pattern}\{{\d\}}")
PER_PROGRAM = {"tt_model_matches"}
WHOLE_NUMBER = rf"\((?:{NARROW}|u?int64_t|time_t|long|suseconds_t|size_t|long long)\)"
ROUNDED = {
    "tt_cmp_if",
    "tt_dec_from_float",
    "tt_dt_ratio",
    "tt_dt_sp_stamp",
    "tt_dt_stamp_ok",
    "tt_dt_stamp_us",
    "tt_float_to_int",
    "tt_fs_instant",
    "tt_near_int",
    "tt_pyhash_float",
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
    "tt_bcrypt_salt",
    "tt_bytearray_push",
    "tt_bytearray_store",
    "tt_blake2_hash",
    "tt_bn_from_digits",
    "tt_bn_shl",
    "tt_bytes_has_byte",
    "tt_encode_char",
    "tt_file_open_encoded",
    "tt_file_open_fd",
    "tt_fmt_units",
    "tt_fs_bits_float",
    "tt_heard_restore",
    "tt_ldexp",
    "tt_net_span",
    "tt_proc_open_pipes",
    "tt_one_byte",
    "tt_percent_int",
    "tt_percent_real",
    "tt_percent_wants",
    "tt_rb_set",
    "tt_rb_span_add",
    "tt_rb_word",
    "tt_rng_getrandbits",
    "tt_rx_push",
    "tt_rx_spread",
    "tt_rx_start_at",
    "tt_socket_put",
    "tt_tm_put",
    "tt_ucd_kind",
    "tt_ucd_name",
    "tt_ucd_number",
    "tt_ucd_numbered_name",
    "tt_uuid_shape",
    "tt_ws_close_frame",
    "tt_ws_send_frame",
    "tt_zi_after",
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


def test_the_c_of_every_native_is_read_here() -> None:
    known = everything()
    unseen = {native.c for overloads in LIBRARIES.natives.values() for native in overloads if native.c not in known}
    assert unseen == PER_PROGRAM, "tests/support/c_calls.py finds no function of this name in the runtime"


def declared() -> Iterator[tuple[str, int, str | None]]:
    for overloads in LIBRARIES.natives.values():
        for native in overloads:
            for i, kind in enumerate(native.params):
                limit = native.limits[i] if native.limits else None
                if kind == INT:
                    yield native.c, i, limit.c if limit else None


def test_an_integer_is_declared_with_the_type_and_range_of_its_c_parameter() -> None:
    known = everything()
    wrong = [
        f"{c}: parameter {i + 1} is `{known[c].params[i]}` in C and `{limit or 'int64_t'}` in the table"
        for c, i, limit in declared()
        if c in known and known[c].params[i] != (limit or "int64_t")
    ]
    assert wrong == [], "declare the range with a `Limited` type of middle/limits.py"


def unlimited(entry: Entry) -> Iterator[str]:
    known = runtime_functions()
    for text in [entry.c] if isinstance(entry.c, str) else [c for kind, c in entry.c.items() if kind == INT]:
        if NARROWING.search(text):
            yield text
        for name, given in calls(text):
            for i, part in enumerate(given):
                spot = re.fullmatch(r"\s*\{(\d+)\}", part)
                if spot is None or INT not in entry.args[int(spot[1])].kinds:
                    continue
                limit = entry.args[int(spot[1])].limit
                takes = known[name].params[i] if name in known else "int"
                if takes not in (limit.c if limit else "int64_t", "double"):
                    yield text


def test_a_call_written_in_a_table_names_the_range_of_each_integer() -> None:
    wrong = [f"{key}: {text}" for key, entry in entry_tables() for text in unlimited(entry)]
    assert wrong == [], "give the argument `limit=` with a `Limit` of middle/limits.py"


def test_an_integer_is_cut_only_where_it_is_declared() -> None:
    cut = set()
    for name, f in runtime_functions().items():
        wide = "|".join(given for given, kind in zip(f.names, f.params, strict=True) if kind == "int64_t")
        if wide and re.search(rf"{CUT.pattern}\(*[^;,()\[]*\b(?:{wide})\b(?!\()", f.body):
            cut.add(name)
    assert cut == NARROWED, "take the parameter as its C type and declare its range in the table of the library"


def test_a_float_becomes_an_integer_only_where_its_range_is_known() -> None:
    cut = set()
    for name, f in runtime_functions().items():
        text = f.text()
        floats = "|".join({"floor", "ceil", "rint", "trunc", "ldexp", *re.findall(r"\bdouble (\w+)", text)})
        if re.search(rf"{WHOLE_NUMBER}\(*(?:{floats})\b", text):
            cut.add(name)
    assert cut == ROUNDED, "use `tt_near_int`, or refuse a value out of range as `tt_seconds_refused` does"


TAKERS = {"tt_cstr", "tt_known_cstr", "tt_path_cstr", "tt_text_cstr", "tt_host_cstr"}
WAITING = {
    *("accept", "connect", "recv", "recvfrom", "send", "sendto", "poll", "epoll_wait", "kevent", "nanosleep"),
    *(
        "open",
        "openat",
        "opendir",
        "read",
        "write",
        "fsync",
        "fopen",
        "fread",
        "fwrite",
        "fgetc",
        "fgets",
        "fflush",
        "fclose",
    ),
    *("getc", "getc_unlocked", "getchar"),
    *("getaddrinfo", "getline", "gethostbyaddr", "gethostbyname", "system", "waitpid"),
    *("sqlite3_exec", "sqlite3_open_v2", "sqlite3_prepare_v2", "sqlite3_step"),
    *("ssl_connect", "ssl_read", "ssl_write", "select", "sleep", "usleep", "flock", "readdir", "tcsetattr"),
    *("getpwnam", "getpwuid", "getgrgid", "getgrnam", "pread", "pwrite", "wait", "wait4"),
}
NOT_IN_MODULES = ("server/web", "server/send.h", "system/sqlite.h", "client/http_async.h")
ON_LOOP = ("aio/", "server/http.h", "server/http_request.h", "server/stream.h", "server/websocket.h")
MOVING = {"read", "write", "pread", "pwrite", "recv", "recvfrom", "send", "sendto", "ssl_read", "ssl_write"}
SAID = {
    "tt_err_line",
    "tt_py_soon",
    "tt_py_signalled",
    "tt_out_failed",
    "tt_out_write",
    "tt_panic_exit",
    "tt_write_error",
}
KEPT = re.compile(r"(?:(?:->|\.)\w+|\]) = \*?(\w+)(?:->obj)?[;,}]")
SHARED = re.compile(r"\brefs\+\+")


def everything() -> dict[str, Function]:
    beside = [path.read_text() for path in HOLDERS if path.suffix == ".py"]
    known = dict(runtime_functions()) | c_functions("\n".join([*FILE_LIST_DEFS, *BYTES_LIST_DEFS, *beside]))
    for _, entry in entry_tables():
        known |= {} if entry.helper is None else c_functions(entry.helper())
    return known


def test_a_text_that_goes_to_the_system_is_declared() -> None:
    known = everything()
    taken = handed_on(known, TAKERS)
    wrong = [
        f"{name}: argument {i + 1}"
        for name, overloads in LIBRARIES.natives.items()
        for native in overloads
        for i in range(len(native.params))
        if ((native.c, i) in taken) != (i in native.passed)
    ]
    declared = {(key, i) for key, entry in entry_tables() for i, a in enumerate(entry.args) if a.passed}
    found = {
        (key, int(part[1:-1]))
        for key, _, name, given in entry_calls()
        for i, part in enumerate(given)
        if (name, i) in taken and re.fullmatch(r"\{\d\}", part)
    }
    wrong += [f"{key}: argument {i + 1}" for key, i in sorted(declared ^ found)]
    assert wrong == [], "write `AS_SYSTEM` or `passed(...)` for a text the C hands on to the system, and only there"


def test_a_text_reaches_c_only_past_the_check_for_a_nul() -> None:
    copied = {name for name, f in runtime_functions().items() for called, _ in calls(f.body) if called == "tt_cstr"}
    assert copied == {"tt_known_cstr", "tt_time_format"}, "use `tt_text_cstr`, `tt_path_cstr` or `tt_host_cstr`"


def test_a_float_is_read_with_a_point_in_every_locale() -> None:
    reading = {name for name, f in runtime_functions().items() for called, _ in calls(f.body) if called == "strtod"}
    assert reading == {"tt_text_float"}, "`strtod` takes the decimal point of the locale: use `tt_text_float`"


def bounded(f: Function, size: str) -> bool:
    if re.fullmatch(r"sizeof .*|\d+|[A-Z_]+|tt_io_most\(.*\)", size):
        return True
    cast = re.fullmatch(r"(?:\(size_t\))?(\w+)", size)
    return cast is not None and re.search(rf"\bint {cast[1]}\b", f.text()) is not None


def test_the_system_is_given_no_size_past_what_it_takes() -> None:
    wrong = [
        f"{name}: {called}({', '.join(given)})"
        for name, f in runtime_functions().items()
        for called, given in calls(f.body)
        if called in MOVING and len(given) > 2 and not bounded(f, given[2])
    ]
    assert wrong == [], "macOS refuses a read or write past INT_MAX: give the size through `tt_io_most`"


def waiting_first(known: Mapping[str, Function]) -> set[str]:
    return {
        name
        for name, f in known.items()
        if not f.file.startswith(ON_LOOP) and any(called in WAITING for called, _ in calls(f.body))
    }


def test_a_call_that_waits_is_declared() -> None:
    known = everything()
    waiting = callers(known, waiting_first(known), SAID)
    wrong = [
        name
        for name, overloads in LIBRARIES.natives.items()
        for native in overloads
        if native.waits != (native.c in waiting)
    ]
    held = {key for key, _, name, _ in entry_calls() if name in waiting | WAITING}
    wrong += sorted(held ^ {key for key, entry in entry_tables() if entry.waits})
    assert wrong == [], "write `waits` for a call whose C may wait for the system, and only there"


KEEPS_PYTHON_WAITING = {
    *(
        "tt_proc_read_some",
        "tt_proc_write_some",
        "tt_socket_get",
        "tt_socket_put",
        "tt_socket_accept",
        "tt_socket_reach",
    ),
    *("tt_socket_greet", "tt_proc_open_end", "tt_proc_exec", "tt_file_give", "tt_zi_slurp"),
    *("tt_sock_known_as", "tt_fs_sock_host", "tt_fs_account", "tt_fs_account_id", "tt_fs_expanduser", "tt_fs_username"),
    *("tt_net_raw", "tt_net_io", "tt_net_conn_alive", "tt_net_do_tls", "tt_net_do_connect"),
}


def waits(called: str, given: list[str]) -> bool:
    return called in WAITING and any(given) and "WNOHANG" not in given


def test_python_goes_on_while_a_call_waits() -> None:
    held = set()
    for name, f in runtime_functions().items():
        if f.file.startswith((*ON_LOOP, *NOT_IN_MODULES, "core/")):
            continue
        let_go = [text for called, given in calls(f.body) if called == "TT_WAITED" for text in given]
        inside = [call for text in let_go for call in calls(text) if waits(*call)]
        if len(inside) < sum(waits(*call) for call in calls(f.body)):
            held.add(name)
    assert held == KEEPS_PYTHON_WAITING, "write a call that may wait as `TT_WAITED(call)`, which lets the GIL go"


def kept_by(f: Function) -> set[int]:
    held = {found[1] for found in KEPT.finditer(f.body)} & set(f.names)
    return {i for i, name in enumerate(f.names) if name in held and "*" in f.params[i]}


def keeps_as_declared(f: Function, native: Native) -> bool:
    stored = kept_by(f)
    shares = native.result in (NONE, BOOL, INT) and SHARED.search(f.body) is not None
    return stored <= native.kept and bool(native.kept) == bool(stored or shares)


def test_the_calls_of_a_file_are_declared_too() -> None:
    known = everything()
    taken = handed_on(known, TAKERS)
    waiting = callers(known, waiting_first(known), SAID)
    made = [(kind, name, given) for kind, text in TEMPLATES.items() for name, given in calls(text)]
    assert {kind for kind, name, _ in made if name in waiting} == MAY_WAIT
    assert {kind for kind, name, given in made for i in range(len(given)) if (name, i) in taken} == OPENS_PATH


def test_an_argument_that_the_c_keeps_is_declared() -> None:
    known = everything()
    wrong = [
        name
        for name, overloads in LIBRARIES.natives.items()
        for native in overloads
        if native.c in known and not keeps_as_declared(known[native.c], native)
    ]
    wrong += [f"{key}: {name}" for key, _, name, _ in entry_calls() if name in known and kept_by(known[name])]
    assert wrong == [], "write `Kept(...)` for a counted handle the C keeps, and copy anything else that it keeps"
