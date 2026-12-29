from collections.abc import Callable
from dataclasses import replace
from functools import partial

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import passed, zero
from typethon.libraries.json.crossing import JsonUse
from typethon.libraries.json.names import checked_name, model_loader, refined
from typethon.libraries.json.trees import TREE, Trees
from typethon.middle.library import CText, DerivedCall
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    FROM_ANY,
    INT,
    JSONV,
    KEEP_ANY,
    LOOSEN_ANY,
    NONE,
    OPEN_ANY,
    STR,
    TO_ANY,
    DictT,
    ListT,
    OptT,
    Type,
)

READ: dict[Type, tuple[str, str]] = {
    BOOL: ("v->kind == TT_JSON_BOOL", "v->b"),
    INT: ("v->kind == TT_JSON_INT && v->size != TT_ANY_FAR", "v->i"),
    FLOAT: ("v->kind == TT_JSON_FLOAT", "v->f"),
    STR: ("v->kind == TT_JSON_STR", "tt_any_str(v)"),
}


def taker(t: Type) -> str:
    return f"tt_tree_into_{mangle(t)}"


def to_any(call: DerivedCall) -> CText:
    return value_tree(call, Trees(call.prog), "tt_any_of")


def value_tree(call: DerivedCall, trees: Trees, prefix: str) -> CText:
    t, target = call.types[0] if call.types else NONE, call.result
    name = f"{prefix}_{mangle(t)}{'' if target == JSONV else '_opt'}"
    kept = "r" if target == JSONV else f"tt_some_{mangle(target)}(r)"
    param, value = ("", "") if t == NONE else passed(t, "v")
    made = (
        f"{TREE} made = {{0}};"
        if t == NONE
        else f"{TREE} made = {trees.maker(t)}({value}, &objects); tt_tree_deep(&made, line);"
    )
    failed = f"if (tt_unwinding) {{ tt_drop_JsonTree(&made); return {zero(target)}; }}"
    result = f"{ctype(JSONV)} r = {{.f_$tree = made, .f_$objects = objects}}; return {kept};"
    head = f"static {ctype(target)} {name}({param + ', ' if param else ''}int line)"
    text = f"{head} {{ (void)line; bool objects = false; {made} {failed} {result} }}"
    call_text = f"{name}({', '.join([*call.args, str(call.line)])})"
    return CText(call_text, (*trees.texts, text), asks=(JsonUse(written=tuple(trees.written)),))


def plain(t: Type) -> bool:
    if refined(t):
        return False
    if isinstance(t, OptT):
        return plain(t.inner)
    if isinstance(t, ListT):
        return plain(t.elem)
    if isinstance(t, DictT):
        return t.key == STR and plain(t.value)
    return t == JSONV or t in READ


def take_def(t: Type, body: str) -> str:
    return f"static bool {taker(t)}(const {TREE} *v, {ctype(t)} *out) {{ {body} }}"


def filled(t: Type, elem: Type, kind: str, each: str) -> str:
    start = f"{ctype(t)} r = {zero(t)}; tt_any_block *b = v->block; {ctype(elem)} x = {zero(elem)};"
    done = f"if (!ok) {{ tt_drop_{mangle(t)}(&r); return false; }} *out = r; return true;"
    loop = f"bool ok = true; for (int64_t i = 0; ok && i < b->len; i++) {{ {each} }}"
    return f"if (v->kind != {kind}) return false; {start} {loop} {done}"


def takers(t: Type) -> list[str]:
    if t == JSONV:
        return [take_def(t, f"*out = ({ctype(t)}){{.f_$tree = tt_copy_JsonTree(v)}}; return true;")]
    if t in READ:
        test, value = READ[t]
        return [take_def(t, f"if (!({test})) return false; *out = {value}; return true;")]
    if isinstance(t, OptT):
        some = f"{ctype(t.inner)} x; if (!{taker(t.inner)}(v, &x)) return false; *out = tt_some_{mangle(t)}(x);"
        return [
            *takers(t.inner),
            take_def(t, f"*out = {zero(t)}; if (v->kind == TT_JSON_NULL) return true; {some} return true;"),
        ]
    if isinstance(t, ListT):
        each = f"ok = {taker(t.elem)}(&b->items[i], &x); if (ok) tt_push_{mangle(t)}(&r, x);"
        return [*takers(t.elem), take_def(t, filled(t, t.elem, "TT_JSON_LIST", each))]
    assert isinstance(t, DictT)
    each = (
        "if (b->items[2 * i].kind == TT_ANY_GONE) continue; "
        f"ok = b->items[2 * i].kind == TT_JSON_STR && {taker(t.value)}(&b->items[2 * i + 1], &x); "
        f"if (ok) tt_put_{mangle(t)}(&r, tt_any_str(&b->items[2 * i]), x);"
    )
    return [*takers(t.value), take_def(t, filled(t, t.value, "TT_JSON_OBJECT", each))]


def loaded(t: Type) -> str:
    return f"{model_loader(t)}(NULL, &v->f_$tree, v->f_$objects, false, line)"


def taken(t: Type) -> str:
    if not plain(t):
        return f"{ctype(t)} r = {loaded(t)};"
    return f"{ctype(t)} r; if (v->f_$objects || !{taker(t)}(&v->f_$tree, &r)) r = {loaded(t)};"


def from_any(name: str, t: Type) -> str:
    return f"static {ctype(t)} {name}({ctype(JSONV)} *v, int line) {{ {taken(t)} return r; }}"


def opened(name: str, t: Type) -> str:
    items = "r.vals" if isinstance(t, DictT) else "r"
    marked = (
        f"for (int64_t i = 0; i < {items}.len; i++) {{ {ctype(JSONV)} *item = &{items}.data[i]; "
        "item->f_$shared = tt_any_nested(&item->f_$tree); }"
    )
    head = f"static {ctype(t)} {name}({ctype(JSONV)} *v, int line)"
    return f"{head} {{ {taken(t)} {marked} return r; }}"


def read(kind: str, write: Callable[[str, Type], str], call: DerivedCall) -> CText:
    t = call.result
    name = f"tt_any_{kind}_{checked_name(t)}"
    helpers = tuple(dict.fromkeys(takers(t))) if plain(t) else ()
    return CText(
        f"{name}({call.args[0]}, {call.line})", (*helpers, write(name, t)), asks=(JsonUse(read=(t,), loaded=(t,)),)
    )


def kept(call: DerivedCall) -> CText:
    copied = f"{ctype(JSONV)} r = tt_copy_{mangle(JSONV)}(v); r.f_$shared = tt_any_nested(&r.f_$tree); return r;"
    return CText(
        f"tt_any_kept({call.args[0]})", (f"static {ctype(JSONV)} tt_any_kept({ctype(JSONV)} *v) {{ {copied} }}",)
    )


def with_any_items(call: DerivedCall) -> CText:
    given, target = call.types[0], call.result
    into = to_any(replace(call, args=["v"], result=JSONV, line="line"))
    back = read("to", from_any, replace(call, types=[JSONV], args=["&any"], line="line"))
    param = passed(given, "v")[0]
    name = f"tt_any_items_{mangle(given)}_{checked_name(target)}"
    body = (
        f"{ctype(JSONV)} any = {into.call}; if (tt_unwinding) return {zero(target)}; "
        f"{ctype(target)} r = {back.call}; tt_drop_{mangle(JSONV)}(&any); return r;"
    )
    text = f"static {ctype(target)} {name}({param}, int line) {{ {body} }}"
    asks = (*into.asks, *back.asks)
    return CText(f"{name}({call.args[0]}, {call.line})", (*into.definitions, *back.definitions, text), asks=asks)


def dumps(call: DerivedCall) -> CText:
    t = call.types[0]
    asks = (JsonUse(written=(t,), dumped=(t,)),)
    return CText(f"tt_model_dumps_{mangle(t)}({', '.join(call.args)})", asks=asks)


def loads(call: DerivedCall) -> CText:
    t = call.result
    [text] = call.args
    written = f"{text}, NULL, false, {'true' if call.types[0] == BYTES else 'false'}"
    given = f"NULL, &({text})->f_$tree, ({text})->f_$objects, false" if call.types[0] == JSONV else written
    return CText(f"{model_loader(t)}({given}, {call.line})", asks=(JsonUse(read=(t,), loaded=(t,)),))


CONVERSIONS = {
    TO_ANY: to_any,
    FROM_ANY: partial(read, "to", from_any),
    OPEN_ANY: partial(read, "open", opened),
    KEEP_ANY: kept,
    LOOSEN_ANY: with_any_items,
}
