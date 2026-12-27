import sys
from collections.abc import Iterable
from pathlib import Path

from support.c_calls import Function, runtime_functions
from support.declared import entry_calls, entry_tables
from support.native import harness_c, run_c

from typethon.codegen.headers import ASYNC, OWN_LOOP, header
from typethon.codegen.intrinsics import beyond_limit, constant
from typethon.libraries.entries import Arg
from typethon.libraries.registry import LIBRARIES
from typethon.libraries.sqlite3.rows import NATIVE_ERRORS
from typethon.middle.library import Header
from typethon.middle.limits import C_INT, Limit
from typethon.middle.types import INT_MAX, INT_MIN

BAD = '&(tt_str){"a\\0b", 3, 3}'
GIVEN = {"tt_str *": '&(tt_str){".", 1, 1}', "tt_bytes *": '&(tt_str){"", 0, 0}', "tt_sqlite *": "&db"}
HELD = {"tt_socket": "sock", "tt_net": "client"}
MAIN = """
static tt_task *tt_web_inner_new(void *request) { return request; }

static int64_t before;

static void dropped(tt_str text) {
    if (!tt_unwinding) tt_drop_str(&text);
}

static void said(const char *name) {
    bool refused = tt_unwinding && (tt_raised.error == TT_VALUE_ERROR || tt_raised.error == TT_TYPE_ERROR);
    printf("%s %s\\n", name, refused ? "refused" : "taken");
    if (tt_unwinding) tt_drop_raised();
    if (tt_live_blocks != before) printf("%s keeps a block\\n", name);
    before = tt_live_blocks;
}

static void ended(void) {
    printf("%.*s\\n", (int)tt_raised.text.len, tt_raised.text.ptr);
    tt_drop_raised();
}

int main(void) {
    char top;
    tt_runtime_init(&top);
    int64_t sock = tt_socket_open(AF_INET, SOCK_STREAM, 0, 0);
    int64_t client = tt_net_open_client(false, 0, &(tt_str){"", 0, 0}, 0);
    tt_sqlite db = tt_sqlite_open(&(tt_str){":memory:", 8, 8}, 0, &(tt_str){"", 0, 0}, false, false, 0);
    before = tt_live_blocks;
    CALLS
    tt_socket_close(sock, 0);
    tt_net_close_client(client, 0);
    tt_drop_sqlite(&db);
    fflush(stdout);
    tt_check_allocs();
    return 0;
}
"""
FORMATS = {"tt_time_stamp", "tt_time_strftime", "tt_tm_format"} if sys.version_info >= (3, 12) else set[str]()
TAKEN = {"tt_env_lookup", "tt_fs_kind", "tt_os_environ_item", "tt_os_getenv_or", "tt_path_stat", *FORMATS}
CUT = {("tt_tm_format", 1)}


def system_texts() -> set[tuple[str, int]]:
    known = runtime_functions()
    natives = {(native.c, i) for overloads in LIBRARIES.natives.values() for native in overloads for i in native.passed}
    entries = {
        (name, i)
        for _, entry, name, given in entry_calls()
        for i, part in enumerate(given)
        if part[1:-1] in passed_marks(entry.args)
    }
    return {(name, i) for name, i in natives | entries if name in known}


def passed_marks(args: tuple[Arg, ...]) -> set[str]:
    return {str(i) for i, a in enumerate(args) if a.passed}


def broken_call(name: str, f: Function, at: int) -> str:
    given = {**GIVEN, "int64_t": next((held for start, held in HELD.items() if name.startswith(start)), "0")}
    args = [BAD if i == at else given.get(kind, f"({kind}){{0}}") for i, kind in enumerate(f.params)]
    call = f"{name}({', '.join(args)})"
    text = f"static tt_str {name}(" in header(f.file)
    return f'{f"dropped({call})" if text else call}; said("{name} {at + 1}");'


def in_order(files: Iterable[str]) -> list[str]:
    placed: list[str] = []
    for file in files:
        if file not in placed and file in LIBRARIES.headers:
            placed += [f for f in in_order(LIBRARIES.headers[file].needs) if f not in placed]
            placed.append(file)
    return placed


def answers(calls: list[str], work: Path) -> list[str]:
    known = runtime_functions()
    parts = [Header(file) for file in in_order(sorted({known[name].file for name, _ in system_texts()}))]
    text = MAIN.replace("CALLS", "\n    ".join(calls))
    numbers = ", ".join(f"{name} = {n}" for n, name in enumerate(NATIVE_ERRORS, 900))
    errors = f'#define TT_PYDANTIC ""\nenum {{ {numbers} }};'
    return run_c(harness_c([errors, *map(header, (*ASYNC, OWN_LOOP)), *parts, text]), work / "bad").splitlines()


def test_a_nul_in_a_text_for_the_system_is_refused(tmp_path: Path) -> None:
    known, asked = runtime_functions(), sorted(system_texts())
    got = answers([broken_call(name, known[name], at) for name, at in asked], tmp_path)
    assert got == [
        f"{name} {at + 1} {'taken' if name in TAKEN or (name, at) in CUT else 'refused'}" for name, at in asked
    ]


def limits() -> set[Limit]:
    natives = {limit for held in LIBRARIES.natives.values() for native in held for limit in native.limits if limit}
    return natives | {a.limit for _, entry in entry_tables() for a in entry.args if a.limit is not None} | {C_INT}


def tried(limit: Limit) -> dict[int, str | None]:
    low = dict.fromkeys((INT_MIN, limit.low - 1), limit.below)
    high = dict.fromkeys((limit.high + 1, limit.high + 2**32 + 1, INT_MAX), limit.above)
    values = {**low, **high, limit.low: None, limit.high: None}
    return {n: said for n, said in values.items() if INT_MIN <= n <= INT_MAX}


def test_a_number_is_taken_up_to_the_ends_of_its_range_and_no_further(tmp_path: Path) -> None:
    pairs = [(limit, n, said) for limit in sorted(limits(), key=repr) for n, said in tried(limit).items()]
    calls = [f'if ({beyond_limit(constant(n), limit, 0)}) ended(); else puts("taken");' for limit, n, _ in pairs]
    assert answers(calls, tmp_path) == [said or "taken" for _, _, said in pairs]
