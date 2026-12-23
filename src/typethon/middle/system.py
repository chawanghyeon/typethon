import ast
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, NEVER, NONE, STR, ListT, Mode, OptT, TupleT, Type
from typethon.syntax.astutil import string_literal

SYSTEM_MODULES = ("logging", "os", "random", "sys", "time")
OWN_JSON = "typethon writes JSON itself, as `JSONResponse` does"
REJECTED = {
    "threading": "typethon runs one thread, as its borrow checker assumes; "
    "use `asyncio.create_task` for work that overlaps",
    "queue": "typethon runs one thread, so a queue between threads has no use; use `asyncio.Queue` between tasks",
    "pickle": "it writes any object of the program and reads back whatever type the file holds; "
    "write `json` (`import json`) or a model's `model_dump_json`",
    "inspect": "a function's signature is fixed when compiling, and no typed signature describes what it reads",
    "socket": "a socket call blocks the event loop; use `asyncio.open_connection` and `asyncio.start_server`",
    "sse_starlette": "write a route that yields, with `response_class=EventSourceResponse` of `fastapi.sse`",
    "traceback": "typethon keeps no stack frames, so there is no traceback to format or print; "
    'write `f"{type(e).__name__}: {e}"` or read `e.__cause__`',
    "flask": "it answers requests through WSGI, which the web runtime of typethon does not run",
    "a2wsgi": "it runs a WSGI app inside another, and typethon serves one program",
    "strawberry": "it builds a GraphQL schema when the program runs",
    "opentelemetry": "it sends spans and metrics to a collector when the program runs",
    "orjson": OWN_JSON,
    "ujson": OWN_JSON,
}
PYTHON = sys.version_info.major * 100 + sys.version_info.minor
ERA = 0 if sys.version_info < (3, 12) else 1 if sys.version_info < (3, 14) else 2
LOG_FORMAT = "%(levelname)s:%(name)s:%(message)s"
LOG_LEVELS = {"debug": 10, "info": 20, "warning": 30, "error": 40, "critical": 50, "exception": 40}
LOG_CALLS = (*LOG_LEVELS, "log", "setLevel", "isEnabledFor")
LEVEL_NAMES = {
    "NOTSET": 0,
    "DEBUG": 10,
    "INFO": 20,
    "WARNING": 30,
    "WARN": 30,
    "ERROR": 40,
    "CRITICAL": 50,
    "FATAL": 50,
}
CONSTANTS: dict[str, int | str] = {
    "sys.maxsize": sys.maxsize,
    "sys.platform": sys.platform,
    "os.sep": "/",
    "os.name": "posix",
    "os.SEEK_SET": 0,
    "os.SEEK_CUR": 1,
    "os.SEEK_END": 2,
    **{f"logging.{name}": level for name, level in LEVEL_NAMES.items()},
}
LOG_FIELD = re.compile(r"%(?:%|\((?P<name>\w+)\)(?P<flags>-?\d*)(?P<kind>[sd]))")
LOG_FIELDS = {
    "asctime": "s",
    "levelname": "s",
    "levelno": "sd",
    "name": "s",
    "message": "s",
    "process": "sd",
    "processName": "s",
    "threadName": "s",
}
Kind = Type | str


@dataclass(frozen=True)
class Arg:
    name: str
    kinds: tuple[Kind, ...]
    default: str | None = None
    mode: Mode = Mode.READ
    literal: bool = False
    valid: Callable[[str], str | None] | None = None


@dataclass(frozen=True)
class Entry:
    args: tuple[Arg, ...]
    ret: Type | str
    c: str | dict[Type, str]
    unshared: bool = False
    executable: bool = False
    pick: int = 0


def format_error(text: str) -> str | None:
    if "%" in LOG_FIELD.sub("", text):
        return "a log format holds only `%(name)s` fields and `%%`"
    for m in LOG_FIELD.finditer(text):
        if m["name"] and m["kind"] not in LOG_FIELDS.get(m["name"], ""):
            return f"`%({m['name']}){m['kind']}` is not a field of a log record typethon supports"
        if m["name"] and m["flags"].lstrip("-").startswith("0"):
            return "a log format pads with spaces, as `%(name)-8s` or `%(name)8s`"
    return None


def arg(
    name: str,
    *kinds: Kind,
    default: str | None = None,
    mode: Mode = Mode.READ,
    literal: bool = False,
    valid: Callable[[str], str | None] | None = None,
) -> Arg:
    return Arg(name, kinds, default, mode, literal, valid)


def entry(
    ret: Type | str,
    c: str | dict[Type, str],
    *args: Arg,
    unshared: bool = False,
    executable: bool = False,
    pick: int = 0,
) -> Entry:
    return Entry(args, ret, c, unshared, executable, pick)


NUMBER = (INT, FLOAT)
MU = arg("mu", *NUMBER, default="0.0")
SIGMA = arg("sigma", *NUMBER, default="1.0")
LOW = arg("low", *NUMBER)
HIGH = arg("high", *NUMBER)
MODE = arg("mode", *NUMBER)
KEY = arg("key", STR)
PATH = arg("path", STR)
FILENAME = arg("filename", STR)
SRC = arg("src", STR)
DST = arg("dst", STR)
RENAME = "tt_fs_rename({0}, {1}, {line})"
RANGE = "tt_rng_randrange(tt_rng_global(), {0}, {1}, {2}, {era}, {line})"
EXIT = {INT: "tt_sys_exit_code({0}, {line})", STR: "tt_sys_exit_text({0}, {line})"}
BASIC = {
    INT: "tt_log_basic({0}, {1}, {2})",
    STR: "tt_log_basic_text({0}, {1}, {2}, {line})",
}
LEVEL = {
    INT: "tt_log_set_level({0}, {1})",
    STR: "tt_log_set_level({0}, tt_log_level_text({1}, {line}))",
}
FORMAT = arg("format", STR, default=repr(LOG_FORMAT), literal=True, valid=format_error)
TABLE: dict[str, Entry] = {
    "os.getenv": entry(OptT(STR), "tt_os_getenv({0})", KEY),
    "os.getenv/2": entry(STR, "tt_os_getenv_or({0}, {1})", KEY, arg("default", STR)),
    "os.environ.$get": entry(OptT(STR), "tt_os_getenv({0})", KEY),
    "os.environ.$get/2": entry(STR, "tt_os_getenv_or({0}, {1})", KEY, arg("default", STR)),
    "os.environ.$item": entry(STR, "tt_os_environ_item({0}, {line})", KEY),
    "os.environ.$has": entry(BOOL, "(tt_env_lookup({0}) != NULL)", KEY),
    "os._exit": entry(NEVER, "tt_os_exit({0}, {line})", arg("status", INT)),
    "os.abort": entry(NEVER, "abort()"),
    "os.getpid": entry(INT, "(int64_t)getpid()"),
    "os.kill": entry(NONE, "tt_os_kill({0}, {1}, {line})", arg("pid", INT), arg("signal", INT)),
    "os.killpg": entry(NONE, "tt_os_killpg({0}, {1}, {line})", arg("pgid", INT), arg("signal", INT)),
    "os.getcwd": entry(STR, "tt_os_getcwd({line})"),
    "os.listdir": entry(ListT(STR), "tt_os_listdir({0}, {line})", arg("path", STR, default='"."')),
    "os.makedirs": entry(
        NONE,
        "tt_os_makedirs({0}, {1}, {2}, {line})",
        arg("name", STR),
        arg("mode", INT, default="511"),
        arg("exist_ok", BOOL, default="False"),
    ),
    "os.mkdir": entry(NONE, "tt_fs_mkdir({0}, {1}, {line})", PATH, arg("mode", INT, default="511")),
    "os.rmdir": entry(NONE, "tt_fs_rmdir({0}, {line})", PATH),
    "os.chmod": entry(NONE, "tt_fs_chmod({0}, {1}, {line})", PATH, arg("mode", INT)),
    "os.remove": entry(NONE, "tt_os_remove({0}, {line})", PATH),
    "os.unlink": entry(NONE, "tt_os_remove({0}, {line})", PATH),
    "os.rename": entry(NONE, RENAME, SRC, DST),
    "os.replace": entry(NONE, RENAME, SRC, DST),
    "os.symlink": entry(NONE, "tt_fs_symlink({0}, {1}, {line})", SRC, DST),
    "os.readlink": entry(STR, "tt_fs_readlink({0}, {line})", PATH),
    "os.path.islink": entry(BOOL, "tt_path_stat({0}, S_IFLNK)", PATH),
    "os.path.join/1": entry(STR, "tt_copy_str({0})", arg("a", STR)),
    "os.path.join/2": entry(STR, "tt_path_join({0}, {1})", arg("a", STR), arg("p", STR)),
    "os.path.exists": entry(BOOL, "tt_path_stat({0}, 0)", PATH),
    "os.path.isfile": entry(BOOL, "tt_path_stat({0}, S_IFREG)", PATH),
    "os.path.isdir": entry(BOOL, "tt_path_stat({0}, S_IFDIR)", PATH),
    "os.path.basename": entry(STR, "tt_path_basename({0})", arg("p", STR)),
    "os.path.dirname": entry(STR, "tt_path_dirname({0})", arg("p", STR)),
    "os.path.splitext": entry(TupleT((STR, STR)), "tt_os_splitext({0})", arg("p", STR)),
    "os.path.split": entry(TupleT((STR, STR)), "tt_os_split({0})", arg("p", STR)),
    "os.path.isabs": entry(BOOL, "tt_path_isabs({0})", arg("s", STR)),
    "os.path.lexists": entry(BOOL, "tt_path_stat({0}, TT_ANY_LINK)", PATH),
    "os.path.getsize": entry(INT, "tt_fs_size({0}, {line})", FILENAME),
    "os.path.getatime": entry(FLOAT, "tt_fs_time({0}, 7, {line})", FILENAME),
    "os.path.getmtime": entry(FLOAT, "tt_fs_time({0}, 9, {line})", FILENAME),
    "os.path.getctime": entry(FLOAT, "tt_fs_time({0}, 11, {line})", FILENAME),
    "os.path.samefile": entry(BOOL, "tt_fs_samefile({0}, {1}, {line})", arg("f1", STR), arg("f2", STR)),
    "sys.$argv": entry(ListT(STR), "tt_sys_argv()", executable=True),
    "sys.exit/0": entry(NEVER, "tt_sys_exit_none({line})"),
    "sys.exit/1": entry(NEVER, EXIT, arg("status", INT, STR)),
    "time.time": entry(FLOAT, "tt_time_seconds(CLOCK_REALTIME)"),
    "time.time_ns": entry(INT, "tt_time_nanos(CLOCK_REALTIME)"),
    "time.perf_counter": entry(FLOAT, "tt_time_seconds(CLOCK_MONOTONIC)"),
    "time.perf_counter_ns": entry(INT, "tt_time_nanos(CLOCK_MONOTONIC)"),
    "time.monotonic": entry(FLOAT, "tt_time_seconds(CLOCK_MONOTONIC)"),
    "time.monotonic_ns": entry(INT, "tt_time_nanos(CLOCK_MONOTONIC)"),
    "time.sleep": entry(NONE, "tt_time_sleep({0}, {line})", arg("secs", *NUMBER)),
    "time.strftime": entry(STR, "tt_time_strftime({0}, {line})", arg("format", STR)),
    "random.seed/0": entry(NONE, "tt_rng_reseed(tt_rng_global())"),
    "random.seed/1": entry(NONE, "tt_rng_seed(tt_rng_global(), {0})", arg("a", INT)),
    "random.random": entry(FLOAT, "tt_rng_random(tt_rng_global())"),
    "random.getrandbits": entry(INT, "tt_rng_getrandbits(tt_rng_global(), {0}, {line})", arg("k", INT)),
    "random.randrange/1": entry(INT, "tt_rng_randstop(tt_rng_global(), {0}, {line})", arg("stop", INT)),
    "random.randrange/2": entry(
        INT, "tt_rng_randrange(tt_rng_global(), {0}, {1}, 1, {era}, {line})", arg("start", INT), arg("stop", INT)
    ),
    "random.randrange/3": entry(INT, RANGE, arg("start", INT), arg("stop", INT), arg("step", INT)),
    "random.randint": entry(
        INT, "tt_rng_randint(tt_rng_global(), {0}, {1}, {era}, {line})", arg("a", INT), arg("b", INT)
    ),
    "random.uniform": entry(FLOAT, "tt_rng_uniform(tt_rng_global(), {0}, {1})", arg("a", *NUMBER), arg("b", *NUMBER)),
    "random.gauss": entry(FLOAT, "tt_rng_gauss(tt_rng_global(), {0}, {1})", MU, SIGMA),
    "random.normalvariate": entry(FLOAT, "tt_rng_normalvariate(tt_rng_global(), {0}, {1})", MU, SIGMA),
    "random.expovariate": entry(
        FLOAT, "tt_rng_expovariate(tt_rng_global(), {0}, {era}, {line})", arg("lambd", *NUMBER, default="1.0")
    ),
    "random.gammavariate": entry(
        FLOAT, "tt_rng_gammavariate(tt_rng_global(), {0}, {1}, {line})", arg("alpha", *NUMBER), arg("beta", *NUMBER)
    ),
    "random.betavariate": entry(
        FLOAT, "tt_rng_betavariate(tt_rng_global(), {0}, {1}, {line})", arg("alpha", *NUMBER), arg("beta", *NUMBER)
    ),
    "random.randbytes": entry(BYTES, "tt_rng_randbytes(tt_rng_global(), {0}, {line})", arg("n", INT)),
    "random.triangular/0": entry(FLOAT, "tt_rng_triangular(tt_rng_global(), 0.0, 1.0, NAN)"),
    "random.triangular/1": entry(FLOAT, "tt_rng_triangular(tt_rng_global(), {0}, 1.0, NAN)", LOW),
    "random.triangular/2": entry(FLOAT, "tt_rng_triangular(tt_rng_global(), {0}, {1}, NAN)", LOW, HIGH),
    "random.triangular/3": entry(FLOAT, "tt_rng_triangular(tt_rng_global(), {0}, {1}, {2})", LOW, HIGH, MODE),
    "random.$choose": entry(INT, "tt_rng_choose(tt_rng_global(), {0}, {line})", arg("n", INT)),
    "random.$weighted": entry(
        INT,
        "tt_weighted_{m}(tt_rng_global(), {0}, {1}, {line})",
        arg("weights", ListT(INT), ListT(FLOAT)),
        arg("n", INT),
    ),
    "random.choice": entry("item", "tt_choice_{m}(tt_rng_global(), {0}, {line})", arg("seq", "list"), unshared=True),
    "random.shuffle": entry(NONE, "tt_shuffle_{m}(tt_rng_global(), {0})", arg("x", "list", mode=Mode.INOUT)),
    "random.sample": entry(
        "list",
        "tt_sample_{m}(tt_rng_global(), {0}, {1}, {line})",
        arg("population", "list"),
        arg("k", INT),
        unshared=True,
    ),
    "logging.basicConfig": entry(
        NONE,
        BASIC,
        arg("level", INT, STR, default="-1"),
        FORMAT,
        arg("$stdout", BOOL, default="False", literal=True),
    ),
    "logging.getLogger": entry(NONE, ""),
    "logging.$log": entry(
        NONE,
        "tt_log_emit({0}, {1}, {2}, {3})",
        arg("name", STR, literal=True),
        arg("level", INT),
        arg("msg", STR),
        arg("root", BOOL, literal=True),
    ),
    "logging.$level": entry(NONE, LEVEL, arg("name", STR, literal=True), arg("level", INT, STR), pick=1),
    "logging.$enabled": entry(BOOL, "tt_log_enabled({0}, {1})", arg("name", STR, literal=True), arg("level", INT)),
}


LABELS = {
    "os.environ.$item": "`os.environ[...]`",
    "os.environ.$get": "`os.environ.get`",
    "os.environ.$get/2": "`os.environ.get`",
    "os.environ.$has": "`in os.environ`",
    "sys.$argv": "`sys.argv`",
    "logging.$log": "a log call",
    "logging.$level": "`setLevel`",
    "logging.$enabled": "`isEnabledFor`",
}


def label(key: str) -> str:
    return LABELS.get(key) or f"`{key.partition('/')[0]}`"


def lookup(path: str, count: int) -> tuple[str, Entry] | None:
    for key in (f"{path}/{count}", path):
        if key in TABLE:
            return key, TABLE[key]
    return None


def logger_name(call: ast.Call, executable: bool) -> str:
    if call.keywords or len(call.args) > 1:
        raise error_at(call, Code.INVALID_ARGUMENTS, "`logging.getLogger` takes a name written out, or `__name__`")
    if not call.args:
        return "root"
    name = call.args[0]
    text = string_literal(name)
    if text is not None:
        return text or "root"
    if isinstance(name, ast.Name) and name.id == "__name__" and executable:
        return "__main__"
    raise error_at(name, Code.INVALID_ARGUMENT_TYPE, "a logger is named by a text written out, or by `__name__`")


def default_of(a: Arg) -> ast.expr | None:
    return None if a.default is None else ast.parse(a.default, mode="eval").body


def dotted(e: ast.expr) -> str | None:
    if isinstance(e, ast.Name):
        return e.id
    if isinstance(e, ast.Attribute) and (head := dotted(e.value)) is not None:
        return f"{head}.{e.attr}"
    return None


def result(e: Entry, types: list[Type]) -> Type:
    if isinstance(e.ret, str):
        listed = next(t for t in types if isinstance(t, ListT))
        return listed.elem if e.ret == "item" else listed
    return e.ret


def render(key: str, types: list[Type], args: list[str], m: str, line: int) -> str:
    e = TABLE[key]
    c = e.c if isinstance(e.c, str) else e.c[types[e.pick]]
    return c.format(*args, m=m, line=line, era=ERA)


def calls_c(key: str, prefix: str) -> bool:
    return str(TABLE[key].c).startswith(prefix)


def needed(keys: set[str]) -> list[str]:
    return ["system/system.h", *(["system/random.h"] if any(key.startswith("random.") for key in keys) else [])]


def definitions(ctype: Callable[[Type], str], mangle: Callable[[Type], str]) -> list[str]:
    pair, optional = ctype(TupleT((STR, STR))), ctype(OptT(STR))
    return [
        "static tt_L_str tt_sys_argv(void) {\n"
        "    tt_L_str r = tt_new_L_str(tt_args_count);\n"
        "    for (int i = 0; i < tt_args_count; i++) tt_push_L_str(&r, tt_cstr_str(tt_args_values[i]));\n"
        "    return r;\n}",
        f"static {optional} tt_os_getenv(tt_str *k) {{\n"
        "    const char *v = tt_env_lookup(k);\n"
        f"    return v ? tt_some_{mangle(OptT(STR))}(tt_cstr_str(v)) : ({optional}){{0}};\n}}",
        "static tt_L_str tt_os_listdir(tt_str *path, int line) {\n"
        "    tt_L_str r = tt_new_L_str(0);\n"
        "    char *c = tt_path_cstr(path, line);\n"
        "    if (!c) return r;\n"
        "    DIR *d = opendir(c);\n"
        "    int err = errno;\n"
        "    tt_free(c);\n"
        "    if (!d) {\n"
        "        tt_raise_os(err, path, line);\n"
        "        return r;\n"
        "    }\n"
        "    struct dirent *e;\n"
        "    while ((e = readdir(d)))\n"
        '        if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) tt_push_L_str(&r, tt_cstr_str(e->d_name));\n'
        "    closedir(d);\n"
        "    return r;\n}",
        f"static {pair} tt_os_splitext(tt_str *p) {{\n"
        "    int64_t k = tt_path_ext_at(p);\n"
        f"    return ({pair}){{tt_str_new(p->ptr, k), tt_str_new(p->ptr + k, p->len - k)}};\n}}",
        f"static {pair} tt_os_split(tt_str *p) {{\n    return ({pair}){{tt_path_dirname(p), tt_path_basename(p)}};\n}}",
    ]
