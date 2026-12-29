import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.json_keys import json_key
from typethon.middle.library import Site
from typethon.middle.natives import PREFIX
from typethon.middle.program import FunctionValue
from typethon.middle.types import (
    BYTES,
    INT,
    JSONV,
    STR,
    TO_ANY,
    ClassT,
    DictT,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    components,
    json_native,
    show,
)
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import impure, named
from typethon.syntax.new_nodes import called, is_present

NATIVE_KINDS = "dict, list, tuple, str, int, float, bool and None values"
VALUE, DEFAULT = f"{PREFIX}json_of", f"{PREFIX}json_default"


def writable(site: Site, t: Type, seen: tuple[str, ...] = ()) -> bool:
    if isinstance(t, ClassT) and site.is_typed_dict(t.name):
        held = (site.dataclass_fields(t.name) or {}).values()
        return t.name in seen or all(writable(site, part, (*seen, t.name)) for part in held)
    if isinstance(t, DictT):
        return json_key(t.key) and writable(site, t.value, seen)
    if isinstance(t, ListT | OptT | TupleT | UnionT):
        return all(writable(site, part, seen) for part in components(t))
    return json_native(t)


def value_of(site: Site, e: ast.Call, expected: Type | None) -> Type:
    shape = JSONV if isinstance(e.args[0], ast.Dict | ast.List) else None
    site.arguments[e] = e.args[:1] = [site.held_by_library(e.args[0])]
    [t] = site.args(e, [(shape, Mode.READ)], "json")
    if not writable(site, t):
        message = f"`json.dumps` writes {NATIVE_KINDS}, not {show(t)}"
        if len(e.args) > 1:
            message = f"`json.dumps` writes {NATIVE_KINDS}, and `default` gives {show(t)}"
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, message)
    site.derive(e, TO_ANY)
    return JSONV


def with_default(site: Site, e: ast.Call, expected: Type | None) -> Type:
    value, default = e.args
    again = site.bindings.copied(value)
    t = site.expr(value, None, Mode.READ)
    if writable(site, t):
        site.arguments[e] = [value]
        site.derive(e, TO_ANY)
        return JSONV
    optional = isinstance(t, OptT) and not impure(value)
    if not site.alone(t.inner if optional and isinstance(t, OptT) else t):
        message = f"`default` of `json.dumps` is called for one object, and this is {show(t)}"
        advice = "write its items in the call, as `[x for x in items]`, or an enum member as `member.value`"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message, help_only(advice))
    given = given_by(site, e, default, again, t)
    if optional:
        test = is_present(site.bindings.copied(again), e)
        given = placed(ast.IfExp(test, given, nothing(e)), e)
    return site.rewritten_call(e, called(VALUE, [given, default], e))


def given_by(site: Site, e: ast.Call, default: ast.expr, again: ast.expr, t: Type) -> ast.expr:
    if named(default, ("list",)) and isinstance(t, SetT):
        site.expr(again, None, Mode.READ)
        return site.listed_over(again, t, "list")
    if isinstance(default, FunctionValue):
        return placed(ast.Call(ast.Name(default.func), [*default.captures, again], []), e)
    return placed(ast.Call(default, [again], []), e)


def nothing(at: ast.expr) -> ast.expr:
    return placed(ast.Constant(None), at)


def dumped(site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.args(e, [(None, Mode.READ), (INT, Mode.READ), (INT, Mode.READ)], "`model_dump_json`")
    site.derive(e, "model_dumps")
    return STR


def loaded(site: Site, e: ast.Call, expected: Type | None) -> Type:
    text, target = e.args
    site.arguments[e] = [text]
    [given] = site.args(e, [(None, Mode.READ)], "`model_validate_json`")
    if given not in (STR, BYTES, JSONV):
        raise error_at(
            text, Code.INVALID_ARGUMENT_TYPE, f"a model is read from a `str`, a `bytes` or an `Any`, not {show(given)}"
        )
    site.derive(e, "model_loads")
    return site.annotation(target)
