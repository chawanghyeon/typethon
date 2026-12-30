import ast
from urllib.parse import urljoin, urlunsplit

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import Forms, Library, Phase, Picked, Stage, Variant, defined_in, internal_name
from typethon.middle.types import BYTES
from typethon.syntax.annotation_parts import last_name
from typethon.syntax.calls import keyword_values
from typethon.syntax.expressions import is_false, string_literal
from typethon.syntax.import_forms import whole_imports

MODULE = "urllib.parse"
MODULES = (MODULE, "urllib.robotparser")
HANDLERS = ("strict", "ignore", "replace")
QUOTING = ("quote", "quote_plus")
QUOTED = "write `quote_via=quote`, with `from urllib.parse import quote`"
PAIRS = "give a list with one pair for each value, as `[(k, v) for k, vs in query.items() for v in vs]`"
WITH_BYTES = "work with the bytes of `unquote_to_bytes(text)` to keep the ones that are no text"
VALUE = internal_name(MODULE, "quoted_value")


def sequences_given(call: ast.Call) -> bool:
    given = [k.value for k in call.keywords if k.arg == "doseq"] + call.args[1:2]
    return not all(map(is_false, given))


def quoting_given(call: ast.Call) -> bool:
    via = keyword_values(call).get("quote_via")
    if via is None:
        return False
    if last_name(via) not in QUOTING:
        raise error_at(via, Code.INVALID_ARGUMENTS, "`quote_via` is `quote` or `quote_plus`", help_only(QUOTED))
    if sequences_given(call):
        raise error_at(via, Code.INVALID_ARGUMENTS, "`urlencode` takes `quote_via` without `doseq`", help_only(PAIRS))
    return True


def decoding_given(call: ast.Call) -> bool:
    given = keyword_values(call) | dict(zip(("string", "encoding", "errors"), call.args, strict=False))
    handler = given.get("errors")
    named = None if handler is None else string_literal(handler)
    if handler is not None and named is not None and named not in HANDLERS:
        message = f"`errors` of `unquote` is strict, ignore or replace, not '{named}'"
        raise error_at(handler, Code.INVALID_ARGUMENTS, message, help_only(WITH_BYTES))
    return "encoding" in given or handler is not None


class ParseForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name == "urlencode":
            self.program.definition(node.func, (MODULE, "quoted_value__bytes"))
        return None


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={
        "ALWAYS_SLASHES": int(urlunsplit(("http", "", "a", "", "")) == "http:///a"),
        "KEEPS_EMPTY": int(urljoin("http://a", "http://b#") == "http://b#"),
    },
    overloads={
        "urlencode": (("urlencode__quoted", quoting_given), ("urlencode__doseq", sequences_given)),
        "unquote": (("unquote__decoded", decoding_given),),
        "unquote_plus": (("unquote_plus__decoded", decoding_given),),
    },
    variants={VALUE: (Variant(f"{VALUE}__bytes", 0, "value", Picked.TYPE, (BYTES,)),)},
    forms=ParseForms,
    steady=("username", "password", "hostname", "port"),
    stages=(Stage(Phase.WRITTEN, lambda tree, given: whole_imports(tree, ("urllib",), MODULES)),),
)
