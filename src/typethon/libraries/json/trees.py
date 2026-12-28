from collections.abc import Callable

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.intrinsics import c_string
from typethon.codegen.values import live_entry, members, variants
from typethon.libraries.json.names import define, writer
from typethon.libraries.json.typed_dicts import each_key
from typethon.middle.json_keys import json_key
from typethon.middle.program import Program
from typethon.middle.typed_keys import ORDER
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INT,
    JSONV,
    STR,
    ClassT,
    DictT,
    DynT,
    ListT,
    OptT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
)

TREE = "tt_JsonTree"
ITEM, KEY, VALUE = "[]", "{}", "{}:"
MADE: dict[Type, str] = {
    BOOL: "tt_any_bool(*v)",
    INT: "tt_any_int(*v)",
    FLOAT: "tt_any_float(*v)",
    STR: "tt_any_text_of(v)",
}


def writing(body: str) -> str:
    return f"tt_writing was = tt_writing_begin(); {body} tt_writing_set(&was);"


def text_tree(text: str) -> str:
    return f"tt_any_string(TT_JSON_STR, {', '.join(map(str, c_string(text)))})"


class Trees:
    options = "tt_json_python_floats = tt_json_keep = true;"
    prefix = "tt_tree_from"

    def __init__(self, prog: Program) -> None:
        self.prog = prog
        self.texts: dict[str, None] = {}
        self.written: dict[Type, None] = {}
        self.seen: set[str] = set()

    def name(self, t: Type) -> str:
        return f"{self.prefix}_{mangle(t)}"

    def maker(self, t: Type) -> str:
        name = self.name(t)
        if name not in self.seen:
            self.seen.add(name)
            head = f"static {TREE} {name}({ctype(t)} *v, bool *objects)"
            if isinstance(t, ClassT | DynT):
                self.texts[f"{head};"] = None
            self.texts[define(head, self.body(t))] = None
        return name

    def part(self, t: Type, at: int | str) -> str:
        return self.maker(t)

    def body(self, t: Type) -> str:
        if t == JSONV:
            return "*objects = *objects || v->f_$objects; return tt_copy_JsonTree(&v->f_$tree);"
        if t in MADE:
            return f"(void)objects; return {MADE[t]};"
        held = self.held(t)
        return f"(void)objects; {held} return made;" if held else f"*objects = true; {self.whole(t)} return made;"

    def held(self, t: Type) -> str:
        kinds: list[tuple[type, Callable[..., str]]] = [
            (OptT, self.optional),
            (ListT, self.listed),
            (TupleT, self.tupled),
            (UnionT, self.union),
            (DictT, self.keyed),
            (ClassT, self.typed),
        ]
        make = next((make for kind, make in kinds if isinstance(t, kind)), None)
        return "" if make is None else make(t)

    def whole(self, t: Type) -> str:
        self.written[t] = None
        write = writing(f"{self.options} {writer(t)}(&out, v);")
        return (
            f"tt_text out = {{0}}; {write} tt_str written = tt_jv_made(&out); "
            f"{TREE} made = {{0}}; if (!tt_unwinding) made = tt_tree_of(&written, 0); tt_drop_str(&written);"
        )

    def optional(self, t: OptT) -> str:
        return f"{TREE} made = {{0}}; if (v->has) made = {self.maker(t.inner)}(tt_val_{mangle(t)}(v), objects);"

    def listed(self, t: ListT) -> str:
        each = f"tt_any_push(made.block, {self.part(t.elem, ITEM)}(&v->data[i], objects));"
        loop = f"for (int64_t i = 0; i < v->len && !tt_unwinding; i++) {each}"
        made = f"{TREE} made = tt_any_room(TT_JSON_LIST, v->len); {loop}"
        return f"{made} made = tt_any_tupled(made);" if isinstance(t, VarTupleT) else made

    def tupled(self, t: TupleT) -> str:
        parts = [(self.part(e, i), name) for i, (e, name) in enumerate(members(t, {}))]
        each = " ".join(f"tt_any_push(made.block, {make}(&v->{name}, objects));" for make, name in parts)
        return f"{TREE} made = tt_any_room(TT_JSON_LIST, {len(parts)}); {each} made = tt_any_tupled(made);"

    def union(self, t: UnionT) -> str:
        each = variants(t, lambda e, name: f"made = {self.maker(e)}(&v->{name}, objects);", "v->tag")
        return f"{TREE} made = {{0}}; {each}"

    def keyed(self, t: DictT) -> str:
        return self.entries(t) if json_key(t.key) else ""

    def entries(self, t: DictT) -> str:
        key, value = f"{self.part(t.key, KEY)}(&v->keys.data[i], objects)", self.part(t.value, VALUE)
        entered = f"tt_any_enter(made.block, {key}, {value}(&v->vals.data[i], objects));"
        live = live_entry("&v->gone", "i")
        loop = f"for (int64_t i = 0; i < v->keys.len && !tt_unwinding; i++) if ({live}) {entered}"
        return f"{TREE} made = tt_any_room(TT_JSON_OBJECT, v->used); {loop}"

    def entered(self, name: str, t: Type) -> str:
        return f"tt_any_enter(made.block, {text_tree(name)}, {self.part(t, '.' + name)}(&v->f_{name}, objects));"

    def typed(self, t: ClassT) -> str:
        cls = self.prog.classes[t.name]
        if not cls.typed:
            return ""
        keys = [(name, held) for name, held in cls.fields.items() if name != ORDER]
        walk = each_key([self.entered(name, held) for name, held in keys])
        return f"{TREE} made = tt_any_room(TT_JSON_OBJECT, {len(keys)}); {walk}"
