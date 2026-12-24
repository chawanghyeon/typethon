import sys
from dataclasses import replace

from typethon.libraries.entries import arg, entries, entry
from typethon.libraries.sys.rewrite import lower
from typethon.middle.library import Library, visiting
from typethon.middle.types import INT, NEVER, STR, ListT, Type


def argv() -> str:
    return (
        "static tt_L_str tt_sys_argv(void) {\n"
        "    tt_L_str r = tt_new_L_str(tt_args_count);\n"
        "    for (int i = 0; i < tt_args_count; i++) tt_push_L_str(&r, tt_cstr_str(tt_args_values[i]));\n"
        "    return r;\n}"
    )


ARGV = "sys.$argv"
EXIT: dict[Type, str] = {INT: "tt_sys_exit_code({0}, {line})", STR: "tt_sys_exit_text({0}, {line})"}
TABLE = {
    ARGV: replace(entry(ListT(STR), "tt_sys_argv()", label="`sys.argv`"), executable=True, helper=argv),
    "sys.getrecursionlimit": entry(INT, "INT64_C(1000)"),
    "sys.getdefaultencoding": entry(STR, 'tt_cstr_str("utf-8")'),
    "sys.exit/0": entry(NEVER, "tt_sys_exit_none({line})"),
    "sys.exit/1": entry(NEVER, EXIT, arg("status", INT, STR)),
}
FACTS = {
    "sys.version_info": tuple(sys.version_info),
    "sys.version_info.major": sys.version_info.major,
    "sys.version_info.minor": sys.version_info.minor,
    "sys.implementation.name": sys.implementation.name,
}
LIBRARY = Library(
    name="sys",
    module=True,
    derived=entries(TABLE),
    constants={"sys.byteorder": sys.byteorder, "sys.maxsize": sys.maxsize, "sys.platform": sys.platform},
    facts=FACTS,
    main_calls={ARGV: "tt_args_set(argc, argv);"},
    lower=lambda given: visiting(lower(given)),
    rewritten={"sys": ("argv", "stderr", "stdin", "stdout")},
)
