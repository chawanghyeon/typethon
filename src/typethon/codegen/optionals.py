from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.folds import fold_steps
from typethon.codegen.keys import key_functions
from typethon.codegen.shown import repr_item, str_item
from typethon.codegen.values import drop
from typethon.middle.types import FLOAT, INT, STR, OptT, hashable, is_copy, library_number, printable


def opt_functions(t: OptT, boxed: bool) -> list[str]:
    m, ct, inner = mangle(t), ctype(t), ctype(t.inner)
    arg, val = f"{ct} *o", f"tt_val_{m}(o)"
    held = f"{inner} *p = tt_alloc(sizeof({inner})); *p = v; " if boxed else ""
    defs = [
        f"static {ct} tt_some_{m}({inner} v) {{ {held}return ({ct}){{true, {'p' if boxed else 'v'}}}; }}",
        f"static {inner} *tt_val_{m}({arg}) {{ return {'o->val' if boxed else '&o->val'}; }}",
        f"static {ct} *tt_lent_{m}({inner} *p, {arg}) {{ if (p) *o = ({ct}){{true, {'p' if boxed else '*p'}}}; "
        "return o; }",
        f"static {inner} tt_take_{m}({arg}) {{ {inner} v = *{val}; {'tt_free(o->val); ' if boxed else ''}return v; }}",
    ]
    if not is_copy(t):
        defs += [
            f"static void tt_drop_{m}({arg}) {{ if (o->has) {{ {drop(t.inner, val)}"
            f"{' tt_free(o->val);' if boxed else ''} }} }}",
            f"static {ct} tt_copy_{m}({arg}) {{ return o->has ? tt_some_{m}(tt_copy_{mangle(t.inner)}({val})) "
            f": ({ct}){{0}}; }}",
        ]
    if t.inner in (INT, FLOAT, STR) or library_number(t.inner):
        defs += fold_steps(t)
    if printable(t):
        none = 'if (!o->has) tt_out_text("None"); else'
        defs += [
            f"static void tt_{name}_{m}({arg}) {{ {none} {{ {item(t.inner, val)} }} }}"
            for name, item in (("print", str_item), ("repr", repr_item))
        ]
    return defs + (key_functions(t) if hashable(t) else [])
