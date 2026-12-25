import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import Library, Phase, Stage, defined_in
from typethon.syntax.calls import keyword_values
from typethon.syntax.expressions import is_false, string_literal
from typethon.syntax.import_forms import whole_imports

MODULE = "urllib.parse"
MODULES = (MODULE, "urllib.robotparser")
HANDLERS = ("strict", "ignore", "replace")
WITH_BYTES = "work with the bytes of `unquote_to_bytes(text)` to keep the ones that are no text"


def sequences_given(call: ast.Call) -> bool:
    given = [k.value for k in call.keywords if k.arg == "doseq"] + call.args[1:2]
    return not all(map(is_false, given))


def decoding_given(call: ast.Call) -> bool:
    given = keyword_values(call) | dict(zip(("string", "encoding", "errors"), call.args, strict=False))
    handler = given.get("errors")
    named = None if handler is None else string_literal(handler)
    if handler is not None and named is not None and named not in HANDLERS:
        message = f"`errors` of `unquote` is strict, ignore or replace, not '{named}'"
        raise error_at(handler, Code.INVALID_ARGUMENTS, message, help_only(WITH_BYTES))
    return "encoding" in given or handler is not None


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    overloads={
        "urlencode": (("urlencode__doseq", sequences_given),),
        "unquote": (("unquote__decoded", decoding_given),),
        "unquote_plus": (("unquote_plus__decoded", decoding_given),),
    },
    stages=(Stage(Phase.WRITTEN, lambda tree, given: whole_imports(tree, ("urllib",), MODULES)),),
)
