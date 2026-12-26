import re
from collections.abc import Iterator
from pathlib import Path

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
