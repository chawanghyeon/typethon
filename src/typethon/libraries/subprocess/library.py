import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.library import Library, defined_in
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import bool_literal, string_literal


def is_text_mode(call: ast.Call) -> bool:
    for kw in call.keywords:
        if kw.arg == "encoding" and (string_literal(kw.value) or "").lower() in ("utf-8", "utf8"):
            kw.arg, kw.value = "text", placed(ast.Constant(True), kw.value)
        if kw.arg in ("encoding", "errors"):
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, "typethon reads text as UTF-8; write `text=True`")
        if kw.arg in ("text", "universal_newlines"):
            given = bool_literal(kw.value)
            if given is not None:
                return given
            message = f"`{kw.arg}` is `True` or `False` written out, so the type of the output is known"
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, message)
    return False


LIBRARY = Library(
    "subprocess",
    sources=defined_in("subprocess"),
    overloads={"run": (("run_text", is_text_mode),), "check_output": (("check_output_text", is_text_mode),)},
)
