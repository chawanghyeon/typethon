import ast
import sys
from dataclasses import replace

from typethon.libraries.entries import Entry, arg, entries, entry, typed
from typethon.libraries.sys.rewrite import HIDDEN, answer_streams, lower
from typethon.middle.library import CallCheck, Library, Phase, Refusal, Site, Stage, visiting
from typethon.middle.types import BOOL, EXIT_CODE, INT, NEVER, NONE, STR, ListT, OptT, Type, UnionT
from typethon.syntax.calls import call_args, sole_argument
from typethon.syntax.expressions import is_none


def argv() -> str:
    return (
        "static tt_L_str tt_sys_argv(int line) {\n"
        "    tt_L_str r = tt_new_L_str(tt_args_count);\n"
        "    for (int i = 0; i < tt_args_count; i++) tt_push_L_str(&r, tt_outside_cstr(tt_args_values[i], line));\n"
        "    return r;\n}"
    )


ARGV = "sys.$argv"
RECONFIGURED = f"sys.{HIDDEN}"
STREAM_LABEL = "`sys.stdout.reconfigure`"
EXIT_NUMBER = "tt_sys_exit_code({0}, {line})"
EXIT_NONE = "tt_sys_exit_none({line})"


def exit_either(held: str) -> str:
    assert isinstance(EXIT_CODE.inner, UnionT)
    at = EXIT_CODE.inner.members.index
    code = f"tt_sys_exit_code({held}.m{at(INT)}[0], {{line}})"
    return f"{held}.tag == {at(INT)} ? {code} : tt_sys_exit_text(&{held}.m{at(STR)}[0], {{line}})"


EXIT: dict[Type, str] = {
    INT: EXIT_NUMBER,
    BOOL: EXIT_NUMBER,
    STR: "tt_sys_exit_text({0}, {line})",
    OptT(INT): f"{{0}}.has ? tt_sys_exit_code({{0}}.val, {{line}}) : {EXIT_NONE}",
    OptT(STR): f"{{0}}->has ? tt_sys_exit_text(&{{0}}->val, {{line}}) : {EXIT_NONE}",
    EXIT_CODE.inner: exit_either("{0}[0]"),
    EXIT_CODE: f"{{0}}->has ? ({exit_either('{0}->val')}) : {EXIT_NONE}",
}


def leaving(name: str) -> dict[str, Entry]:
    label = f"`{name}`"
    return {
        f"sys.${name}/0": entry(NEVER, EXIT_NONE, label=label),
        f"sys.${name}/1": entry(NEVER, EXIT, arg("code", *EXIT), label=label),
    }


LEAVING = {name: leaving(name) for name in ("exit", "quit")}
TABLE = {
    ARGV: replace(entry(ListT(STR), "tt_sys_argv({line})", label="`sys.argv`"), executable=True, helper=argv),
    "sys.getrecursionlimit": entry(INT, "INT64_C(1000)"),
    "sys.getdefaultencoding": entry(STR, 'tt_fixed_str("utf-8")'),
    f"{RECONFIGURED}/0": entry(NONE, "tt_out_drain()", label=STREAM_LABEL),
    f"{RECONFIGURED}/1": entry(NONE, "tt_sys_by_line({0})", arg("line_buffering", BOOL), label=STREAM_LABEL),
    "sys.exit/0": entry(NEVER, EXIT_NONE),
    "sys.exit/1": entry(NEVER, EXIT, arg("status", *EXIT)),
    **LEAVING["exit"],
    **LEAVING["quit"],
}
VERSION = {f"sys.version_info.{part}": getattr(sys.version_info, part) for part in ("major", "minor", "micro")}


def left_by(name: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        given = sole_argument(e)
        if given is not None and is_none(given):
            e.args, e.keywords = [], []
        key = f"sys.${name}/{min(len(call_args(e)), 1)}"
        return typed(key, TABLE[key], site, e, expected)

    return check


FACTS = {
    "sys.version_info": tuple(sys.version_info),
    "sys.implementation.name": sys.implementation.name,
}
EXECUTABLE = "it is the Python that runs the program, and a typethon program runs without one"
EXECUTABLE_ADVICE = 'to start a Python program, name the Python it needs, as `subprocess.run(["python3", "tool.py"])`'
SEARCHED = "every module of a typethon program is found when it is compiled, so no list of folders is searched later"
SEARCHED_ADVICE = (
    "leave the line out: a file beside this one is imported by its name; "
    "for the folder of this file, write `Path(__file__).parent`"
)
LIBRARY = Library(
    name="sys",
    module=True,
    derived=entries(TABLE),
    functions={name: left_by(name) for name in LEAVING},
    constants={"sys.byteorder": sys.byteorder, "sys.maxsize": sys.maxsize, "sys.platform": sys.platform, **VERSION},
    facts=FACTS,
    refused={
        "sys.executable": Refusal(EXECUTABLE, EXECUTABLE_ADVICE),
        "sys.path": Refusal(SEARCHED, SEARCHED_ADVICE),
    },
    main_calls={ARGV: "tt_args_set(argc, argv);"},
    stages=(Stage(Phase.NAMED, answer_streams),),
    lower=lambda given: visiting(lower(given)),
    rewritten={"sys": ("argv", "stderr", "stdin", "stdout")},
    outside=("sys.argv", "sys.stdin"),
)
