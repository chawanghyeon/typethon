import ast

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import drop
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import InternalError, error_at
from typethon.libraries.asyncio.prelude import SYNC, SYNC_HANDLE
from typethon.middle.library import CText, DerivedCall, Site
from typethon.middle.types import NONE, ListT, Mode, Type, is_copy, show


def held(site: Site, e: ast.Call, name: str, mode: Mode) -> Type:
    handle, item = site.args(e, [(None, Mode.READ), (None, mode)], name)
    if handle != SYNC_HANDLE:
        raise InternalError(f"the compiler wrote a call of `{name}` with {show(handle)} and {show(item)}")
    if item == NONE:
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, "an `asyncio.Queue` holds items of a type other than None")
    site.derive(e, name)
    return item


def check_push(site: Site, e: ast.Call, expected: Type | None) -> Type:
    held(site, e, "sync_push", Mode.OWN)
    return NONE


def check_pop(site: Site, e: ast.Call, expected: Type | None) -> Type:
    witness = held(site, e, "sync_pop", Mode.READ)
    assert isinstance(witness, ListT)
    return witness.elem


def push(call: DerivedCall) -> CText:
    t = call.types[1]
    m, ct = mangle(t), ctype(t)
    dropped = "NULL" if is_copy(t) else f"tt_sync_push_drop_{m}"
    release = () if is_copy(t) else (f"static void {dropped}(void *p) {{ {drop(t, f'({ct} *)p')} }}",)
    slot = f"*({ct} *)tt_sync_slot(h->obj, sizeof({ct}), {dropped}) = v;"
    body = f"static void tt_sync_push_{m}(tt_sync *h, {ct} v, int line) {{ {slot} }}"
    return CText(f"tt_sync_push_{m}({', '.join(call.args)}, {call.line})", (*release, body), (SYNC,))


def pop(call: DerivedCall) -> CText:
    witness = call.types[1]
    assert isinstance(witness, ListT)
    m, ct = mangle(witness.elem), ctype(witness.elem)
    head = f"static {ct} tt_sync_pop_{m}(tt_sync *h, const void *witness, int line)"
    body = f"{head} {{ return *({ct} *)tt_sync_take(h->obj); }}"
    return CText(f"tt_sync_pop_{m}({', '.join(call.args)}, {call.line})", (body,), (SYNC,))
