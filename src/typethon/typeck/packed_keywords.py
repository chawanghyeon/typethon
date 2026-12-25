import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Edit, Fix, error_at, help_only, span_of
from typethon.middle.program import Param
from typethon.middle.types import JSONV, DictT, Type, json_shaped, show
from typethon.syntax.astutil import source_text, tree_text
from typethon.syntax.expressions import named
from typethon.syntax.handed_keywords import Packed, packed_at, packed_edits
from typethon.syntax.names import identifiers
from typethon.typeck.lineage import awaits_type, record_names
from typethon.typeck.state import FnCtxt

WRITTEN = {"str", "int", "float", "bool", "bytes", "list", "dict", "set", "tuple", "None", "Any"}


def packed_found(cx: FnCtxt, arg: ast.arg) -> tuple[str, Packed] | None:
    source, span = cx.errors.text_at(arg), span_of(arg)
    if not source or not cx.module.executable:
        return None
    texts = list(dict.fromkeys([source, *(top.text for top in cx.errors.tops.values())]))
    found = packed_at(texts, source, (span.line, span.col))
    return None if found is None else (source, found)


def packed_fix(source: str, found: Packed, arg: ast.arg, declared: str, message: str) -> Fix | None:
    edits = packed_edits(source, found, declared)
    if edits is None:
        return None
    file = span_of(arg).file
    here = tuple(Edit(replace(e.span, file=file), e.content) for e in edits)
    return Fix(message, Applicability.UNSAFE, here, (("typing", "Any"),) if "Any" in identifiers(declared) else ())


def unfilled(cx: FnCtxt, arg: ast.arg, stars: str) -> Fix | None:
    found = None if cx.passed_types.get(span_of(arg)) else packed_found(cx, arg)
    if found is None or found[1].names:
        return None
    return packed_fix(*found, arg, "", f"take `{stars}{arg.arg}` out: no call fills it")


def declaration(p: Param | None, name: str, always: bool) -> str | None:
    if p is None or not (always or isinstance(p.default, ast.Constant)):
        return None
    text = show(p.type)
    typed = not awaits_type(p.type) and WRITTEN.issuperset(identifiers(text))
    if always or p.default is None:
        return f"{name}: {text}" if typed else name
    return f"{name}: {text} = {tree_text(p.default)}" if typed else f"{name}={tree_text(p.default)}"


def named_keywords(cx: FnCtxt, value: ast.expr, params: list[Param]) -> Fix | None:
    arg = cx.current().node.args.kwarg
    found = packed_found(cx, arg) if arg is not None and named(value, (arg.arg,)) else None
    if found is None or arg is None:
        return None
    names, known, defaults = found[1].names, {p.name: p for p in params}, found[1].written.defaults
    if not names:
        return packed_fix(*found, arg, "", f"take `**{arg.arg}` out: no call passes a keyword to it")
    made = [defaults.get(name) or declaration(known.get(name), name, always) for name, always in names.items()]
    if None in made:
        return None
    declared = filter(None, made)
    shown = ", ".join(f"`{name}`" for name in names)
    return packed_fix(*found, arg, ", ".join(declared), f"name the keywords its calls pass: {shown}")


def unmade(cx: FnCtxt, given: DictT, p: Param) -> bool:
    return given.value == JSONV and not awaits_type(p.type) and not made_from_any(cx, p.type)


def made_from_any(cx: FnCtxt, t: Type) -> bool:
    return json_shaped(t, record_names(cx))


def unmade_keyword(cx: FnCtxt, value: ast.expr, p: Param, params: list[Param], what: str) -> CompileError:
    text = source_text(value)
    message = f"`{text}` holds `Any` values, and `{p.name}` of {what} takes {show(p.type)}, which no `Any` becomes"
    advice = help_only(f"write each keyword that is passed in place of `**{text}`, as `{p.name}={p.name}`")
    return error_at(value, Code.INVALID_ARGUMENT_TYPE, message, named_keywords(cx, value, params) or advice)
