import ast

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import drop
from typethon.libraries.http.prelude import CALLS
from typethon.middle.library import CText, Derived, DerivedCall, Site
from typethon.middle.types import INT, NONE, ListT, Mode, Type


def check_given(site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.args(e, [(INT, Mode.READ), (None, Mode.OWN)], "net_login")
    site.derive(e, call_name(e))
    return NONE


def call_name(e: ast.Call) -> str:
    assert isinstance(e.func, ast.Name)
    return e.func.id.partition("native_")[2]


def check_lend(site: Site, e: ast.Call, expected: Type | None) -> Type:
    _, witness = site.args(e, [(INT, Mode.READ), (None, Mode.READ)], "net_login")
    assert isinstance(witness, ListT)
    site.derive(e, call_name(e))
    return witness.elem


def call_of(name: str, call: DerivedCall, *definitions: str) -> CText:
    return CText(f"{name}({', '.join(call.args)}, {call.line})", definitions, (CALLS,))


def given(c: str, call: DerivedCall) -> CText:
    t = call.types[1]
    m, ct = mangle(t), ctype(t)
    dropped = f"static void tt_net_drop_{m}(void *p) {{ {drop(t, f'({ct} *)p')} }}"
    boxed = f"{ct} *held = tt_alloc(sizeof({ct})); *held = v; (void)line; {c}(client, held, tt_net_drop_{m});"
    return call_of(f"{c}_{m}", call, dropped, f"static void {c}_{m}(int64_t client, {ct} v, int line) {{ {boxed} }}")


def keep(call: DerivedCall) -> CText:
    return given("tt_net_login_keep", call)


def back(call: DerivedCall) -> CText:
    return given("tt_net_login_back", call)


def lend(call: DerivedCall) -> CText:
    m, ct = mangle(call.result), ctype(call.result)
    head = f"static {ct} tt_net_login_lend_{m}(int64_t client, const void *witness, int line)"
    taken = f"{ct} *held = tt_net_login_lend(client), v = *held; (void)witness; (void)line; tt_free(held); return v;"
    return call_of(f"tt_net_login_lend_{m}", call, f"{head} {{ {taken} }}")


LOGIN_CALLS = {
    "net_login_keep": Derived(keep, check_given),
    "net_login_back": Derived(back, check_given),
    "net_login_lend": Derived(lend, check_lend),
}
