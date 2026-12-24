import sys
from dataclasses import replace

from typethon.libraries.entries import arg, entries, entry
from typethon.libraries.sys.rewrite import lower
from typethon.middle.library import Library, Refusal, visiting
from typethon.middle.types import BOOL, INT, NEVER, STR, ListT, OptT, Type


def argv() -> str:
    return (
        "static tt_L_str tt_sys_argv(void) {\n"
        "    tt_L_str r = tt_new_L_str(tt_args_count);\n"
        "    for (int i = 0; i < tt_args_count; i++) tt_push_L_str(&r, tt_cstr_str(tt_args_values[i]));\n"
        "    return r;\n}"
    )


ARGV = "sys.$argv"
EXIT_CODE = "tt_sys_exit_code({0}, {line})"
EXIT: dict[Type, str] = {
    INT: EXIT_CODE,
    BOOL: EXIT_CODE,
    STR: "tt_sys_exit_text({0}, {line})",
    OptT(INT): "{0}.has ? tt_sys_exit_code({0}.val, {line}) : tt_sys_exit_none({line})",
}
TABLE = {
    ARGV: replace(entry(ListT(STR), "tt_sys_argv()", label="`sys.argv`"), executable=True, helper=argv),
    "sys.getrecursionlimit": entry(INT, "INT64_C(1000)"),
    "sys.getdefaultencoding": entry(STR, 'tt_cstr_str("utf-8")'),
    "sys.exit/0": entry(NEVER, "tt_sys_exit_none({line})"),
    "sys.exit/1": entry(NEVER, EXIT, arg("status", INT, STR, BOOL, OptT(INT))),
}
FACTS = {
    "sys.version_info": tuple(sys.version_info),
    "sys.version_info.major": sys.version_info.major,
    "sys.version_info.minor": sys.version_info.minor,
    "sys.implementation.name": sys.implementation.name,
}
EXECUTABLE = "it is the Python that runs the program, and a typethon program runs without one"
EXECUTABLE_ADVICE = 'to start a Python program, name the Python it needs, as `subprocess.run(["python3", "tool.py"])`'
LIBRARY = Library(
    name="sys",
    module=True,
    derived=entries(TABLE),
    constants={"sys.byteorder": sys.byteorder, "sys.maxsize": sys.maxsize, "sys.platform": sys.platform},
    facts=FACTS,
    refused={"sys.executable": Refusal(EXECUTABLE, EXECUTABLE_ADVICE)},
    main_calls={ARGV: "tt_args_set(argc, argv);"},
    lower=lambda given: visiting(lower(given)),
    rewritten={"sys": ("argv", "stderr", "stdin", "stdout")},
)
