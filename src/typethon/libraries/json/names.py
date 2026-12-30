import zlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.intrinsics import c_string
from typethon.codegen.values import drop
from typethon.libraries.json.crossing import Constraints, Form, LimitedT, Model, ModelField, form_of
from typethon.middle.program import Enumeration
from typethon.middle.types import (
    ClassT,
    DictT,
    EnumT,
    FrozenSetT,
    ListT,
    LitT,
    NamedT,
    OpaqueRules,
    OpaqueT,
    OptT,
    SetT,
    Type,
    UnionT,
    VarTupleT,
    components,
    formats,
    is_copy,
    parted,
    parts_of,
    present,
    refinements,
    show,
)

JSON_TREE = OpaqueT("JsonTree", OpaqueRules())


def suffix(c: Constraints | None) -> str:
    if c is None or c == Constraints():
        return ""
    return f"_c{zlib.crc32(repr(c).encode()):08x}"


def orders(t: Type) -> list[tuple[str, ...]]:
    mixed = [t] if isinstance(t, UnionT) and t.declared() != t.members else []
    found = [tuple(map(show, union.declared())) for union in mixed]
    return [*found, *(order for part in components(t) for order in orders(part))]


def told_by(t: Type) -> list[str]:
    found = [t.told_by] if isinstance(t, UnionT) and t.told_by else []
    return [*found, *(key for part in components(t) for key in told_by(part))]


def refined(t: Type) -> str:
    marked = [*(r for r in refinements(t) if isinstance(r, LitT)), *formats(t), *orders(t), *told_by(t)]
    return f"_l{zlib.crc32(repr(marked).encode()):08x}" if marked else ""


def checked_name(t: Type) -> str:
    return f"{mangle(t)}{refined(t)}"


def model_loader(t: Type) -> str:
    return f"tt_model_loads_{checked_name(t)}"


def reader(t: Type, c: Constraints | None = None) -> str:
    return f"tt_json_read_{checked_name(t)}{suffix(c)}"


def checker(t: Type, c: Constraints) -> str:
    return f"tt_json_check_{checked_name(t)}{suffix(c)}"


def writer(t: Type) -> str:
    return f"tt_json_write_{mangle(t)}"


def text_reader(t: Type) -> str:
    return f"tt_text_read_{checked_name(t)}"


def texts_reader(t: Type) -> str:
    return f"tt_texts_read_{checked_name(t)}"


def define(head: str, body: str) -> str:
    return f"{head} {{ {body} }}"


def read_head(t: Type, c: Constraints | None = None) -> str:
    return f"static bool {reader(t, c)}(tt_json *node, {ctype(t)} *out, tt_errors *e, const tt_loc *loc)"


def write_def(t: Type, body: str) -> str:
    return f"static void {writer(t)}(tt_text *out, {ctype(t)} *v) {{ {body} }}"


def opening(t: Type) -> str:
    if not isinstance(t, EnumT | NamedT | OpaqueT):
        return ""
    return f"node = tt_json_opened(node, {c_string(t.name)[0]}); "


def codec(t: Type, read: str, write: str) -> list[str]:
    return [define(read_head(t), f"{opening(t)}{read}"), write_def(t, write)]


def dropped(t: Type, ptr: str) -> str:
    return "" if is_copy(t) else drop(t, ptr)


def lent_name(name: str) -> str:
    return f"lent {name}"


def released(held: list[tuple[Type, str]]) -> str:
    return " ".join(f"if (got[{i}]) {drop(t, ptr)}" for i, (t, ptr) in enumerate(held) if not is_copy(t))


def put(text: str) -> str:
    literal, n = c_string(text)
    return f"tt_text_put(out, {literal}, {n});"


OPEN, CLOSE, COMMA = put("{"), put("}"), put(",")
BOUND = "tt_v_bound bound = tt_v_bounded(e);"
SIZES: dict[type, tuple[str, str]] = {
    ListT: ("v->len", "List"),
    VarTupleT: ("v->len", "Tuple"),
    SetT: ("v->used", "Set"),
    FrozenSetT: ("v->used", "Frozenset"),
    DictT: ("v->used", "Dictionary"),
}


def fitted(t: Type, c: Constraints, node: str, loc: str, read: str) -> str:
    held = present(t)
    if c.max_length is None or not isinstance(held, ListT | SetT | DictT):
        return read
    if type(held) is ListT:
        return f'tt_v_list_fits({c.max_length}, "{SIZES[ListT][1]}", {node}, e, {loc}) && {read}'
    return f"tt_v_ended(e, (e->most = {c.max_length + 1}, {read}))"


def past_most(t: Type, count: str) -> str:
    wiped = f"tt_drop_{mangle(t)}(&r)"
    return f'if (tt_v_past(&bound, {count}, "{SIZES[type(t)][1]}", node, e, loc)) {{ {wiped}; return false; }}'


def text_def(t: Type) -> str:
    return define(
        f"static bool {text_reader(t)}(tt_str *text, {ctype(t)} *out, tt_errors *e, const tt_loc *loc)",
        f"tt_json n = tt_v_text_node(text); return {reader(t)}(&n, out, e, loc);",
    )


def expected_text(values: Iterable[object]) -> str:
    shown = [repr(v) for v in values]
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} or {shown[-1]}"


def expected(kind: str, values: Iterable[object]) -> str:
    return f'return tt_fail_expected(e, "{kind}", loc, node, {c_string(expected_text(values))[0]});'


def none_fits(t: UnionT) -> str:
    literals = [m for m in t.declared() if isinstance(m, LitT)]
    if len(literals) < len(t.declared()):
        return "tt_errors_merge(e, &fail); return false;"
    return f"tt_errors_drop(&fail); {expected('literal_error', [v for m in literals for v in m.values])}"


def enum_label(enum: Enumeration) -> str:
    kind = f"{enum.mixin}-enum" if enum.mixin else "enum"
    return f"{kind}[{enum.name}]"


@dataclass(frozen=True)
class Labels:
    enums: Mapping[str, Enumeration]
    models: Mapping[str, Model]
    forms: Mapping[str, Form]

    def of(self, t: Type) -> str:
        form = form_of(self.forms, t)
        if form is not None and form.label:
            return form.label
        if isinstance(t, VarTupleT):
            return f"tuple[{self.of(t.elem)}, ...]"
        if isinstance(t, ListT | SetT):
            kind = "frozenset" if isinstance(t, FrozenSetT) else "set"
            return f"{'list' if isinstance(t, ListT) else kind}[{self.of(t.elem)}]"
        if isinstance(t, DictT):
            return f"dict[{self.of(t.key)},{self.of(t.value)}]"
        if parted(t) and not isinstance(t, OpaqueT):
            return f"tuple[{', '.join(map(self.of, parts_of(t)))}]"
        return f"nullable[{self.of(t.inner)}]" if isinstance(t, OptT) else self.leaf(t)

    def leaf(self, t: Type) -> str:
        if isinstance(t, LimitedT):
            return f"constrained-{t.name}" if replace(t.limits, allow_inf_nan=None).limited else t.name
        if isinstance(t, UnionT):
            names = [name for m in t.declared() for name in (self.tagged(m, t.told_by) if t.told_by else [self.of(m)])]
            return f"{'tagged-union' if t.told_by else 'union'}[{','.join(names)}]"
        if isinstance(t, ClassT) and t.name in self.models:
            return self.validated(self.models[t.name], show(t))
        if isinstance(t, LitT):
            return f"literal[{','.join(map(repr, t.values))}]"
        if isinstance(t, EnumT):
            return enum_label(self.enums[t.name])
        return t.name.lower() if isinstance(t, OpaqueT) else show(t)

    def validated(self, model: Model, shown: str) -> str:
        for name in model.model_validators:
            own = name.rpartition(".")[2]
            shown = shown if own.startswith("$") else f"function-after[{own}(), {shown}]"
        return shown

    def tagged(self, t: Type, key: str) -> list[str]:
        model = self.models.get(t.name) if isinstance(t, ClassT) else None
        tags = None if model is None else model.tag_values(key)
        return [self.of(t)] * len(tags or [key])


def kept_whole(model: Model, f: ModelField) -> str:
    return f"tt_fail_lost(e, {c_string(f'`{model.name}.{f.name}`')[0]})"


def served(model: Model) -> str:
    changed = next((f for f in model.fields if f.serializer is not None), None)
    if changed is not None:
        return f"if ({kept_whole(model, changed)}) return false; "
    whole = c_string(f"`{model.name}`")[0]
    return "" if model.serializer is None else f"if (tt_fail_lost(e, {whole})) return false; "


def extra_read(count: int, read: str) -> str:
    known = f"tt_v_used(used, {count}, &node->names[j])"
    copied = f"if (!{known}) {{ sub.names[k] = node->names[j]; sub.items[k++] = node->items[j]; }}"
    return (
        "if (!node->attributes) { int64_t n = 0; "
        f"for (int64_t j = 0; j < node->len; j++) if (!{known}) n++; "
        "tt_json sub = *node; sub.len = n; sub.names = NULL; sub.items = NULL; "
        "if (n) { sub.names = tt_alloc((size_t)n * sizeof(tt_json)); "
        "sub.items = tt_alloc((size_t)n * sizeof(tt_json)); } "
        f"int64_t k = 0; for (int64_t j = 0; j < node->len; j++) {copied} {read} "
        "if (n) { tt_free(sub.names); tt_free(sub.items); } set += n; } "
    )
