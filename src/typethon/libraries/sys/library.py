import sys
from dataclasses import replace

from typethon.libraries.entries import arg, entries, entry
from typethon.libraries.sys.rewrite import lower
from typethon.middle.library import Library, Refusal, visiting
from typethon.middle.types import BOOL, EXIT_CODE, INT, NEVER, STR, ListT, OptT, Type, UnionT


def argv() -> str:
    return (
        "static tt_L_str tt_sys_argv(void) {\n"
        "    tt_L_str r = tt_new_L_str(tt_args_count);\n"
        "    for (int i = 0; i < tt_args_count; i++) tt_push_L_str(&r, tt_cstr_str(tt_args_values[i]));\n"
        "    return r;\n}"
    )


ARGV = "sys.$argv"
EXIT_NUMBER = "tt_sys_exit_code({0}, {line})"
EXIT_NONE = "tt_sys_exit_none({line})"


def exit_either(held: str) -> str:
    assert isinstance(EXIT_CODE.inner, UnionT)
    at = EXIT_CODE.inner.members.index
    code = f"tt_sys_exit_code({held}.m{at(INT)}, {{line}})"
    return f"{held}.tag == {at(INT)} ? {code} : tt_sys_exit_text(&{held}.m{at(STR)}, {{line}})"


EXIT: dict[Type, str] = {
    INT: EXIT_NUMBER,
    BOOL: EXIT_NUMBER,
    STR: "tt_sys_exit_text({0}, {line})",
    OptT(INT): f"{{0}}.has ? tt_sys_exit_code({{0}}.val, {{line}}) : {EXIT_NONE}",
    OptT(STR): f"{{0}}->has ? tt_sys_exit_text(&{{0}}->val, {{line}}) : {EXIT_NONE}",
    EXIT_CODE.inner: exit_either("{0}[0]"),
    EXIT_CODE: f"{{0}}->has ? ({exit_either('{0}->val')}) : {EXIT_NONE}",
}
TABLE = {
    ARGV: replace(entry(ListT(STR), "tt_sys_argv()", label="`sys.argv`"), executable=True, helper=argv),
    "sys.getrecursionlimit": entry(INT, "INT64_C(1000)"),
    "sys.getdefaultencoding": entry(STR, 'tt_cstr_str("utf-8")'),
    "sys.exit/0": entry(NEVER, EXIT_NONE),
    "sys.exit/1": entry(NEVER, EXIT, arg("status", *EXIT)),
}
VERSION = {f"sys.version_info.{part}": getattr(sys.version_info, part) for part in ("major", "minor", "micro")}
FACTS = {
    "sys.version_info": tuple(sys.version_info),
    "sys.implementation.name": sys.implementation.name,
}
EXECUTABLE = "it is the Python that runs the program, and a typethon program runs without one"
EXECUTABLE_ADVICE = 'to start a Python program, name the Python it needs, as `subprocess.run(["python3", "tool.py"])`'
LIBRARY = Library(
    name="sys",
    module=True,
    derived=entries(TABLE),
    constants={"sys.byteorder": sys.byteorder, "sys.maxsize": sys.maxsize, "sys.platform": sys.platform, **VERSION},
    facts=FACTS,
    refused={"sys.executable": Refusal(EXECUTABLE, EXECUTABLE_ADVICE)},
    main_calls={ARGV: "tt_args_set(argc, argv);"},
    lower=lambda given: visiting(lower(given)),
    rewritten={"sys": ("argv", "stderr", "stdin", "stdout")},
)
