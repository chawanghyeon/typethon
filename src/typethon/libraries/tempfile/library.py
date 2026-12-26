import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import Library, defined_in, internal_name
from typethon.middle.types import COPY_RAISES, ClassRules
from typethon.syntax.expressions import is_none, string_literal

ORDER = ("mode", "buffering", "encoding", "newline")
UTF8 = ("utf-8", "utf8")
WRITTEN = help_only('write the mode out, as `mode="w+"`')


def given(call: ast.Call) -> dict[str, ast.expr]:
    by_name = {kw.arg: kw.value for kw in call.keywords if kw.arg is not None}
    return {**dict(zip(ORDER, call.args, strict=False)), **by_name}


def check_mode(mode: ast.expr) -> str:
    text = string_literal(mode)
    if text is None:
        why = "the mode of a temporary file is a text written out, so the type of what it reads is known"
        raise error_at(mode, Code.INVALID_ARGUMENTS, why, WRITTEN)
    plain = sorted(text.replace("+", "", 1).replace("b", "", 1).replace("t", "", 1))
    if len(plain) != 1 or plain[0] not in "rwax" or ("b" in text and "t" in text):
        raise error_at(mode, Code.INVALID_ARGUMENTS, f"`{text}` is not a mode of a temporary file", WRITTEN)
    return text


def check_option(name: str, value: ast.expr) -> None:
    text = string_literal(value)
    if name == "encoding" and text is not None and text.lower() in UTF8:
        return
    if name == "newline" and text in ("", "\n"):
        return
    said = {
        "encoding": "a temporary file is read and written as UTF-8",
        "newline": 'a temporary file takes `newline=""` or `newline="\\n"`',
        "errors": "a temporary file takes no `errors`: text that is not UTF-8 raises `UnicodeDecodeError`",
        "buffering": "a temporary file takes no `buffering`: call `f.flush()` where the text must reach the file",
        "delete_on_close": "a temporary file takes no `delete_on_close`",
    }
    raise error_at(value, Code.INVALID_ARGUMENTS, said[name], help_only(f"leave `{name}` out"))


def is_text_mode(call: ast.Call) -> bool:
    options = given(call)
    text = check_mode(options["mode"]) if "mode" in options else "w+b"
    for name in ("buffering", "encoding", "newline", "errors", "delete_on_close"):
        value = options.get(name)
        if value is None or is_none(value):
            continue
        if "b" in text and name in ("encoding", "newline"):
            message = f"a binary file takes no `{name}`"
            raise error_at(value, Code.INVALID_ARGUMENTS, message, help_only('open it as text, as `mode="w+"`'))
        check_option(name, value)
    return "b" not in text


LIBRARY = Library(
    "tempfile",
    sources=defined_in("tempfile"),
    overloads={name: ((f"{name}_text", is_text_mode),) for name in ("NamedTemporaryFile", "TemporaryFile")},
    class_rules={internal_name("tempfile", "TemporaryDirectory"): ClassRules(uncopied=COPY_RAISES)},
)
