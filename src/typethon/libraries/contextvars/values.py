import ast

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import drop, duplicate
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import CText, DerivedCall, Site
from typethon.middle.types import INT, ListT, Mode, Prim, Type, is_copy, shares, show

HEADER = "core/context.h"
STATE, CHANGE = Prim("context"), Prim("contexttoken")
SET, VALUE = "context_set", "context_value"


def check_set(site: Site, e: ast.Call, expected: Type | None) -> Type:
    _, t = site.args(e, [(INT, Mode.READ), (None, Mode.OWN)], SET)
    if shares(t):
        raise error_at(
            e,
            Code.INVALID_ARGUMENT_TYPE,
            f"a `ContextVar` holds a value that never changes, as every task that starts later reads it too, got "
            f"{show(t)}",
            help_only("keep a number, a text or a tuple of them, and set a new one where the value changes"),
        )
    site.derive(e, SET)
    return CHANGE


def check_value(site: Site, e: ast.Call, expected: Type | None) -> Type:
    _, others = site.args(e, [(INT, Mode.READ), (None, Mode.READ)], VALUE)
    assert isinstance(others, ListT)
    site.derive(e, VALUE)
    return others.elem


def call_of(name: str, call: DerivedCall, *definitions: str) -> CText:
    return CText(f"{name}({', '.join(call.args)}, {call.line})", definitions, (HEADER,))


def set_value(call: DerivedCall) -> CText:
    t = call.types[1]
    name, ct = f"tt_context_set_{mangle(t)}", ctype(t)
    dropped = "NULL" if is_copy(t) else f"tt_context_drop_{mangle(t)}"
    release = [] if is_copy(t) else [f"static void {dropped}(void *p) {{ {drop(t, f'({ct} *)p')} }}"]
    boxed = f"tt_ctx_value *made = tt_ctx_box(sizeof({ct}), {dropped}); *({ct} *)made->held = v;"
    head = f"static tt_contexttoken {name}(int64_t number, {ct} v, int line)"
    return call_of(name, call, *release, f"{head} {{ {boxed} return tt_ctx_set(number, made); }}")


def read_value(call: DerivedCall) -> CText:
    others = call.types[1]
    assert isinstance(others, ListT)
    name, ct = f"tt_context_value_{mangle(others.elem)}", ctype(others.elem)
    found = f"tt_ctx_value *v = tt_ctx_find(number); {ct} *held = v ? ({ct} *)v->held : others->data;"
    head = f"static {ct} {name}(int64_t number, const {ctype(others)} *others, int line)"
    return call_of(name, call, f"{head} {{ {found} return {duplicate(others.elem, '(*held)')}; }}")
