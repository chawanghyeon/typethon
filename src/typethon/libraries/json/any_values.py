from collections.abc import Callable
from dataclasses import replace
from functools import partial

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import live_entry, members, passed, variants, zero
from typethon.libraries.json.crossing import JsonUse
from typethon.libraries.json.names import checked_name, model_loader, refined, writer
from typethon.middle.library import CText, DerivedCall
from typethon.middle.types import (
    BOOL,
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
    TO_ANY_OBJECTS,
    DictT,
    ListT,
    OptT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
)

TREE = "tt_JsonTree"
MADE: dict[Type, str] = {
    BOOL: "tt_any_bool(*v)",
    INT: "tt_any_int(*v)",
    FLOAT: "tt_any_float(*v)",
    STR: "tt_any_text_of(v)",
}
READ: dict[Type, tuple[str, str]] = {
    BOOL: ("v->kind == TT_JSON_BOOL", "v->b"),
    INT: ("v->kind == TT_JSON_INT && v->size != TT_ANY_FAR", "v->i"),
    FLOAT: ("v->kind == TT_JSON_FLOAT", "v->f"),
    STR: ("v->kind == TT_JSON_STR", "tt_any_str(v)"),
}


def writing(body: str) -> str:
    return f"tt_writing was = tt_writing_begin(); {body} tt_writing_set(&was);"


def maker(t: Type) -> str:
    return f"tt_tree_from_{mangle(t)}"


def taker(t: Type) -> str:
    return f"tt_tree_into_{mangle(t)}"


def make_def(t: Type, body: str) -> str:
    return f"static {TREE} {maker(t)}({ctype(t)} *v, bool *objects) {{ {body} }}"


def written_whole(t: Type) -> str:
    options = "tt_json_python_floats = tt_json_keep = true; tt_json_objects = false;"
    noted = "*objects = *objects || tt_json_objects;"
    return (
        f"tt_text out = {{0}}; {writing(f'{options} {writer(t)}(&out, v); {noted}')} "
        f"tt_str text = tt_jv_made(&out); {TREE} made = {{0}}; if (!tt_unwinding) made = tt_tree_of(&text, 0); "
        "tt_drop_str(&text); return made;"
    )


def made_each(parts: tuple[Type, ...]) -> list[str]:
    return [text for part in parts for text in makers(part)]


def list_maker(t: ListT) -> list[str]:
    each = f"tt_any_push(made.block, {maker(t.elem)}(&v->data[i], objects));"
    loop = f"for (int64_t i = 0; i < v->len && !tt_unwinding; i++) {each}"
    made = "tt_any_tupled(made)" if isinstance(t, VarTupleT) else "made"
    return [*makers(t.elem), make_def(t, f"{TREE} made = tt_any_room(TT_JSON_LIST, v->len); {loop} return {made};")]


def dict_maker(t: DictT) -> list[str]:
    key, value = "tt_any_text_of(&v->keys.data[i])", f"{maker(t.value)}(&v->vals.data[i], objects)"
    each = f"if ({live_entry('&v->gone', 'i')}) tt_any_enter(made.block, {key}, {value});"
    loop = f"for (int64_t i = 0; i < v->keys.len && !tt_unwinding; i++) {each}"
    room = f"{TREE} made = tt_any_room(TT_JSON_OBJECT, v->used);"
    return [*makers(t.value), make_def(t, f"{room} {loop} return made;")]


def tuple_maker(t: TupleT) -> list[str]:
    each = " ".join(f"tt_any_push(made.block, {maker(e)}(&v->{name}, objects));" for e, name in members(t, {}))
    room = f"{TREE} made = tt_any_room(TT_JSON_LIST, {len(t.elems)});"
    return [*made_each(t.elems), make_def(t, f"{room} {each} return tt_any_tupled(made);")]


def union_maker(t: UnionT) -> list[str]:
    each = variants(t, lambda e, name: f"made = {maker(e)}(&v->{name}, objects);", "v->tag")
    return [*made_each(t.members), make_def(t, f"{TREE} made = {{0}}; {each} return made;")]


def held_maker(t: Type) -> list[str] | None:
    if isinstance(t, OptT):
        held = f"{maker(t.inner)}(tt_val_{mangle(t)}(v), objects)"
        return [*makers(t.inner), make_def(t, f"return v->has ? {held} : ({TREE}){{0}};")]
    if isinstance(t, ListT):
        return list_maker(t)
    if isinstance(t, TupleT):
        return tuple_maker(t)
    if isinstance(t, UnionT):
        return union_maker(t)
    return dict_maker(t) if isinstance(t, DictT) and t.key == STR else None


def makers(t: Type) -> list[str]:
    if t == JSONV:
        return [make_def(t, "*objects = *objects || v->f_objects; return tt_copy_JsonTree(&v->f_tree);")]
    if t in MADE:
        return [make_def(t, f"(void)objects; return {MADE[t]};")]
    return held_maker(t) or [make_def(t, written_whole(t))]


def to_any(objects: bool, call: DerivedCall) -> CText:
    t, target = call.types[0] if call.types else NONE, call.result
    name = f"tt_any_of_{mangle(t)}{'_objects' if objects else ''}{'' if target == JSONV else '_opt'}"
    kept = "r" if target == JSONV else f"tt_some_{mangle(target)}(r)"
    param, value = ("", "") if t == NONE else passed(t, "v")
    made = (
        f"{TREE} made = {{0}};"
        if t == NONE
        else f"{TREE} made = {maker(t)}({value}, &objects); tt_tree_deep(&made, line);"
    )
    failed = f"if (tt_unwinding) {{ tt_drop_JsonTree(&made); return {zero(target)}; }}"
    result = f"{ctype(JSONV)} r = {{.f_tree = made, .f_objects = objects}}; return {kept};"
    head = f"static {ctype(target)} {name}({param + ', ' if param else ''}int line)"
    text = f"{head} {{ (void)line; bool objects = {str(objects).lower()}; {made} {failed} {result} }}"
    written = tuple(whole(t)) if t != NONE else ()
    helpers = () if t == NONE else tuple(dict.fromkeys(makers(t)))
    call_text = f"{name}({', '.join([*call.args, str(call.line)])})"
    return CText(call_text, (*helpers, text), asks=(JsonUse(written=written),))


def whole(t: Type) -> list[Type]:
    if t == JSONV or t in MADE:
        return []
    if isinstance(t, OptT):
        return whole(t.inner)
    if isinstance(t, ListT):
        return whole(t.elem)
    if isinstance(t, TupleT | UnionT):
        return [kept for part in (t.elems if isinstance(t, TupleT) else t.members) for kept in whole(part)]
    return whole(t.value) if isinstance(t, DictT) and t.key == STR else [t]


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
    start = f"{ctype(t)} r = {zero(t)}; tt_any_block *b = v->block; {ctype(elem)} x;"
    done = f"if (!ok) {{ tt_drop_{mangle(t)}(&r); return false; }} *out = r; return true;"
    loop = f"bool ok = true; for (int64_t i = 0; ok && i < b->len; i++) {{ {each} }}"
    return f"if (v->kind != {kind}) return false; {start} {loop} {done}"


def takers(t: Type) -> list[str]:
    if t == JSONV:
        return [take_def(t, f"*out = ({ctype(t)}){{.f_tree = tt_copy_JsonTree(v)}}; return true;")]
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
        f"ok = {taker(t.value)}(&b->items[2 * i + 1], &x); "
        f"if (ok) tt_put_{mangle(t)}(&r, tt_any_str(&b->items[2 * i]), x);"
    )
    return [*takers(t.value), take_def(t, filled(t, t.value, "TT_JSON_OBJECT", each))]


def loaded(t: Type) -> str:
    return f"{model_loader(t)}(NULL, &v->f_tree, v->f_objects, line)"


def taken(t: Type) -> str:
    if not plain(t):
        return f"{ctype(t)} r = {loaded(t)};"
    return f"{ctype(t)} r; if (v->f_objects || !{taker(t)}(&v->f_tree, &r)) r = {loaded(t)};"


def from_any(name: str, t: Type) -> str:
    return f"static {ctype(t)} {name}({ctype(JSONV)} *v, int line) {{ {taken(t)} return r; }}"


def opened(name: str, t: Type) -> str:
    items = "r.vals" if isinstance(t, DictT) else "r"
    marked = (
        f"for (int64_t i = 0; i < {items}.len; i++) {{ {ctype(JSONV)} *item = &{items}.data[i]; "
        "item->f_shared = tt_any_nested(&item->f_tree); }"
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
    copied = f"{ctype(JSONV)} r = tt_copy_{mangle(JSONV)}(v); r.f_shared = tt_any_nested(&r.f_tree); return r;"
    return CText(
        f"tt_any_kept({call.args[0]})", (f"static {ctype(JSONV)} tt_any_kept({ctype(JSONV)} *v) {{ {copied} }}",)
    )


def with_any_items(call: DerivedCall) -> CText:
    given, target = call.types[0], call.result
    into = to_any(False, replace(call, args=["v"], result=JSONV))
    back = read("to", from_any, replace(call, types=[JSONV], args=["&any"]))
    param = passed(given, "v")[0]
    name = f"tt_any_items_{mangle(given)}_{mangle(target)}"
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
    given = f"NULL, &({text})->f_tree, ({text})->f_objects" if call.types[0] == JSONV else f"{text}, NULL, false"
    return CText(f"{model_loader(t)}({given}, {call.line})", asks=(JsonUse(read=(t,), loaded=(t,)),))


CONVERSIONS = {
    TO_ANY: partial(to_any, False),
    TO_ANY_OBJECTS: partial(to_any, True),
    FROM_ANY: partial(read, "to", from_any),
    OPEN_ANY: partial(read, "open", opened),
    KEEP_ANY: kept,
    LOOSEN_ANY: with_any_items,
}
