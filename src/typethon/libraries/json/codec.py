import ast
import json
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace

from typethon.codegen.c_definitions import prototype
from typethon.codegen.c_names import c_function, c_name, ctype, mangle
from typethon.codegen.enums import int_table, value_table
from typethon.codegen.intrinsics import c_string, constant, number_constant
from typethon.codegen.values import held_as, live_entry, variants, zero
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at
from typethon.libraries.json.crossing import (
    ComputedField,
    Constraints,
    Form,
    Model,
    ModelField,
    Serialization,
    flag_of,
    flag_words,
)
from typethon.libraries.json.names import (
    CLOSE,
    COMMA,
    OPEN,
    Labels,
    checker,
    codec,
    define,
    dropped,
    expected,
    lent_name,
    none_fits,
    put,
    read_head,
    reader,
    released,
    text_def,
    text_reader,
    texts_reader,
    write_def,
    writer,
)
from typethon.libraries.json.stages import Stages, staged
from typethon.libraries.json.typed_dicts import typed_codec
from typethon.libraries.re.matcher import UNICODE_TABLES, code_table, unicode_definition
from typethon.libraries.re.regex_compile import compile_regex
from typethon.middle.library import Header, Part
from typethon.middle.program import Enumeration
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    JSONV,
    STR,
    ClassT,
    DictT,
    DynT,
    EnumT,
    FormatT,
    FrozenSetT,
    JsonRules,
    ListT,
    LitT,
    NamedT,
    OpaqueT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    is_copy,
    json_native,
    opaque_number,
    parted,
    parts_of,
    present,
    show,
)
from typethon.syntax.expressions import blank, named

KINDS: dict[type, str] = {
    OptT: "opt",
    ListT: "seq",
    VarTupleT: "seq",
    SetT: "set",
    FrozenSetT: "set",
    DictT: "dict",
    TupleT: "tuple",
    NamedT: "tuple",
    UnionT: "union",
    ClassT: "model",
    DynT: "open",
    EnumT: "enum",
}
BYTES_JSON = "json/bytes_json.h"
PRELUDES: dict[Type, str] = {BYTES: BYTES_JSON}
RAW = JSONV
EXTRAS = DictT(STR, RAW)
EXTRA_FIELD = "model_extra"
SCALAR_TYPES = (INT, FLOAT, BOOL, STR)
NUMERIC = ("gt", "ge", "lt", "le", "multiple_of")
DIGITS = ("max_digits", "decimal_places")
LENGTHS = ("min_length", "max_length")
ALLOWED: dict[Type, tuple[str, ...]] = {
    INT: NUMERIC,
    FLOAT: NUMERIC,
    STR: (*LENGTHS, "pattern"),
}
SIZES: dict[type, tuple[str, str]] = {
    ListT: ("v->len", "List"),
    VarTupleT: ("v->len", "Tuple"),
    SetT: ("v->used", "Set"),
    DictT: ("v->used", "Dictionary"),
}
SCALAR_VALUES: dict[Type, tuple[type, ...]] = {INT: (int,), FLOAT: (int, float), BOOL: (bool,), STR: (str,)}
SET_FIELD = "$model_set"
EMPTY_CALLS = ("list", "dict", "set", "tuple")
MISSING = object()


def json_rules(t: Type) -> JsonRules | None:
    return t.rules.json if isinstance(t, OpaqueT) else None


def prelude_of(t: Type) -> str | None:
    rules = json_rules(t)
    return PRELUDES.get(t) if rules is None else rules.header


def limits(c: Constraints) -> list[tuple[str, int | float | None]]:
    return [("gt", c.gt), ("ge", c.ge), ("lt", c.lt), ("le", c.le), ("multiple", c.multiple_of)]


def holds_bytes(t: Type) -> bool:
    return t == BYTES or (not isinstance(t, ClassT | DynT) and any(holds_bytes(part) for part in components(t)))


def moded(t: Type, var: str, encoding: str, call: str) -> str:
    if not holds_bytes(t):
        return call
    return f"{{ int64_t was = {var}; {var} = {int(encoding == 'base64')}; {call} {var} = was; }}"


COLON, QUOTE, LIST_OPEN, LIST_CLOSE = put(":"), put('"'), put("["), put("]")
FILTERS_HELD = "const tt_dump_node *inc0 = tt_dump_inc, *exc0 = tt_dump_exc;"
FILTERS_BACK = "tt_dump_inc = inc0; tt_dump_exc = exc0;"
EACH_ITEM = '"__all__", 7'


def asked(t: Type, call: str) -> str:
    return (
        f"if (tt_unwinding) return; tt_writing held = tt_writing_begin(); {ctype(t)} got = {call}; "
        "tt_writing_set(&held); if (tt_unwinding) return;"
    )


def read_into(t: Type, c: Constraints | None, given: str) -> str:
    return (
        f"bool ok = {reader(t, c)}({given}); if (ok && tt_unwinding) {{ {dropped(t, '&r')} }} "
        f"if (!ok || tt_unwinding) r = {zero(t)};"
    )


def none_test(t: Type, value: str) -> str | None:
    if t == RAW:
        return f"({value}.f_$tree.kind == TT_JSON_NULL)"
    if not isinstance(t, OptT):
        return None
    inner = none_test(t.inner, f"(*tt_val_{mangle(t)}(&{value}))")
    return f"!{value}.has" if inner is None else f"(!{value}.has || {inner})"


def list_guard(kind: str) -> str:
    return f"if (node->kind != TT_JSON_LIST) return tt_fail(e, loc, node, {kind});"


def literal_value(node: ast.expr) -> object:
    if isinstance(node, ast.Constant):
        return node.value
    negated = isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant)
    if negated and isinstance(node.operand.value, int | float):  # type: ignore[attr-defined]
        return -node.operand.value  # type: ignore[attr-defined]
    return MISSING


def scalar_literal(t: Type, value: object) -> str | None:
    kinds = SCALAR_VALUES.get(t)
    if kinds is None or not isinstance(value, kinds) or (t != BOOL and isinstance(value, bool)):
        return None
    return number_constant(t, value)


def bound(value: float | int | None, real: bool) -> str:
    if value is None:
        return "{0}"
    return (
        f"{{1, {constant(value)}, 0}}" if isinstance(value, int) and not real else f"{{2, 0, {constant(float(value))}}}"
    )


def empty_display(node: ast.expr) -> bool:
    return blank(node) or (isinstance(node, ast.Call) and named(node.func, EMPTY_CALLS) and not node.args)


def list_fits(t: Type, c: Constraints, node: str, loc: str) -> str:
    held = present(t)
    if c.max_length is None or not isinstance(held, ListT | VarTupleT):
        return ""
    return f'tt_v_list_fits({c.max_length}, "{SIZES[type(held)][1]}", {node}, e, {loc}) && '


def past_int(t: UnionT) -> str:
    if INT not in t.members or not any(m == FLOAT or opaque_number(m) for m in t.members):
        return ""
    text = any(m == STR and not isinstance(m, LitT) for m in t.members)
    return f"if (tt_v_past_int(node, {str(text).lower()})) return tt_fail(e, loc, node, TT_ET_INT_OVERFLOW); "


@dataclass(frozen=True)
class Options:
    enums: Mapping[str, Enumeration] = field(default_factory=dict)
    literals: Collection[str] = ()
    defaults: Mapping[tuple[str, str], str] = field(default_factory=dict)
    field_hooks: Mapping[tuple[str, str], str] = field(default_factory=dict)
    before_hooks: Mapping[tuple[str, str], str] = field(default_factory=dict)
    computed: Mapping[tuple[str, str], str] = field(default_factory=dict)
    model_hooks: Mapping[str, str] = field(default_factory=dict)
    stages: Mapping[tuple[str, str], Stages] = field(default_factory=dict)
    model_stages: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    constrained: tuple[tuple[Type, Constraints], ...] = ()
    subsets: tuple[tuple[str, ClassT, frozenset[str]], ...] = ()
    drops_defaults: bool = False
    picks: bool = False
    forms: Mapping[str, Form] = field(default_factory=dict)
    lent: Collection[str] = ()
    at: ast.AST | None = None


class Codec:
    def __init__(self, models: Mapping[str, Model], options: Options) -> None:
        self.models = models
        self.enums = options.enums
        self.literals = options.literals
        self.defaults = options.defaults
        self.field_hooks = options.field_hooks
        self.before_hooks = options.before_hooks
        self.computed = options.computed
        self.model_hooks = options.model_hooks
        self.stages, self.model_stages = options.stages, options.model_stages
        self.drops_defaults = options.drops_defaults
        self.picks, self.forms, self.lent = options.picks, options.forms, options.lent
        self.at: ast.AST = options.at or ast.Pass(lineno=1, col_offset=0, end_lineno=1, end_col_offset=0)
        self.defs: list[str] = []
        self.seen: set[str] = set()
        self.done: set[str] = set()
        self.uses_unicode = False
        self.preludes: dict[str, None] = {}

    def fail(self, message: str) -> CompileError:
        return error_at(self.at, Code.INVALID_TYPE_FORM, message)

    def model(self, t: ClassT) -> Model:
        if t.name not in self.models:
            raise self.fail(
                f"`{t.name}` is not a pydantic model or dataclass, so it cannot be read from or written as JSON"
            )
        return self.models[t.name]

    def parts(self, t: Type) -> list[Type]:
        if t == RAW or self.form_of(t) is not None:
            return []
        if isinstance(t, ClassT):
            model = self.model(t)
            served = [f.serializer.type for f in model.fields if f.serializer is not None]
            served += [model.serializer.type] if model.serializer is not None else []
            kept = [EXTRAS] if model.extra == "allow" else []
            return [*(f.type for f in model.fields), *(c.type for c in model.computed), *served, *kept]
        return [ClassT(t.name)] if isinstance(t, DynT) else components(t)

    def add(self, t: Type) -> None:
        if reader(t) in self.seen or (t in SCALAR_TYPES and not isinstance(t, LitT | FormatT)):
            return
        self.seen.add(reader(t))
        prelude = prelude_of(t)
        if prelude is not None:
            self.preludes[prelude] = None
        for part in self.parts(t):
            self.add(part)
        self.defs += self.functions(t)

    def functions(self, t: Type) -> list[str]:
        if isinstance(t, LitT):
            return self.defs_literal(t)
        named = self.named_functions(t)
        if named is not None:
            return named
        kind = KINDS.get(type(t)) or ("tuple" if parted(t) else None)
        if kind is None:
            raise self.fail(f"{show(t)} cannot be read from or written as JSON")
        make: Callable[[Type], list[str]] = getattr(self, f"defs_{kind}")
        return [*make(t), text_def(t), *self.sequence_texts(t)]

    def named_functions(self, t: Type) -> list[str] | None:
        rules = json_rules(t)
        if rules is not None and rules.read:
            return [*codec(t, rules.read, rules.write), text_def(t)]
        if prelude_of(t) is not None:
            return []
        form = self.form_of(t)
        if form is not None:
            return [self.read(t, form.read), *([write_def(t, form.write)] if form.write else []), text_def(t)]
        return self.defs_raw(t) if t == RAW else None

    def lent_read(self, t: Type) -> str:
        if not isinstance(t, ClassT) or t.name not in self.lent:
            return ""
        return (
            f"tt_json *lent = tt_json_opened(node, {c_string(lent_name(t.name))[0]}); if (lent != node) {{ "
            f"*out = tt_copy_{mangle(t)}(({ctype(t)} *)(intptr_t)lent->i); return true; }} "
        )

    def read(self, t: Type, body: str) -> str:
        return define(read_head(t), self.lent_read(t) + body)

    def form_of(self, t: Type) -> Form | None:
        if isinstance(t, FormatT):
            return self.forms[t.label]
        return self.forms.get(t.name) if isinstance(t, ClassT) else None

    def defs_raw(self, t: Type) -> list[str]:
        read = f"(void)e; (void)loc; *out = ({ctype(t)}){{.f_$tree = tt_json_tree(node)}}; return true;"
        write = "tt_json_put_tree(out, &v->f_$tree, tt_json_python_floats);"
        if self.picks:
            write = f"if (tt_dump_inc || tt_dump_exc) tt_dump_raw(out, &v->f_$tree); else {write}"
        return [*codec(t, read, write), text_def(t)]

    def each_item(self, items: str) -> str:
        if not self.picks:
            return items
        return f"{FILTERS_HELD} if (tt_dump_step({EACH_ITEM})) {{ {items} }} {FILTERS_BACK}"

    def defs_literal(self, t: LitT) -> list[str]:
        fail = expected("literal_error", t.values)
        if t.name == "int":
            tests = " || ".join(f"v == {constant(v)}" for v in t.values)
            found = (
                f"int64_t v = 0; if (tt_v_int_choice(node, false, &v, loc) && ({tests})) "
                "{ *out = v; return tt_v_chosen(node, e); }"
            )
        else:
            tests = " || ".join(
                f"(node->len == {n} && memcmp(node->ptr, {text}, {n}) == 0)"
                for text, n in (c_string(str(v)) for v in t.values)
            )
            found = f"if (node->kind == TT_JSON_STR && ({tests})) return tt_json_read_str(node, out, e, loc);"
        return [define(read_head(t), f"{found} {fail}"), text_def(t)]

    def sequence_texts(self, t: Type) -> list[str]:
        if not isinstance(t, ListT | SetT):
            return []
        params = f"tt_str *items, int64_t count, {ctype(t)} *out, tt_errors *e, const tt_loc *loc"
        head = f"static bool {texts_reader(t)}({params})"
        return [define(head, self.collect(t, "count", "&items[i]", text_reader(t.elem)))]

    def collect(self, t: ListT | SetT, count: str, item: str, read: str) -> str:
        m, ct = mangle(t), ctype(t)
        init, add = (f"tt_new_{m}({count})", "tt_push") if isinstance(t, ListT) else ("{0}", "tt_add")
        return (
            f"{ct} r = {init}; bool ok = true; "
            f"for (int64_t i = 0; i < {count}; i++) {{ tt_loc at = {{loc, NULL, i}}; {ctype(t.elem)} v; "
            f"if ({read}({item}, &v, e, &at)) {add}_{m}(&r, v); else ok = false; }} "
            f"if (!ok) {{ tt_drop_{m}(&r); return false; }} *out = r; return true;"
        )

    def defs_opt(self, t: OptT) -> list[str]:
        return [define(read_head(t), self.opt_body(t, reader(t.inner))), self.opt_write(t)]

    def opt_body(self, t: OptT, inner_reader: str) -> str:
        return (
            f"if (node->kind == TT_JSON_NULL) {{ *out = ({ctype(t)}){{0}}; return true; }} {ctype(t.inner)} v; "
            f"if (!{inner_reader}(node, &v, e, loc)) return false; *out = tt_some_{mangle(t)}(v); return true;"
        )

    def opt_write(self, t: OptT) -> str:
        return write_def(
            t, f'if (!v->has) tt_json_puts(out, "null"); else {writer(t.inner)}(out, tt_val_{mangle(t)}(v));'
        )

    def defs_seq(self, t: ListT) -> list[str]:
        tuple_like = isinstance(t, VarTupleT)
        lax = "tt_v_floor(e, TT_LAX); " if tuple_like else ""
        guard = list_guard("TT_ET_TUPLE" if tuple_like else "TT_ET_LIST")
        read = self.collect(t, "node->len", "&node->items[i]", reader(t.elem))
        loop = f"for (int64_t i = 0; i < v->len; i++) {{ if (i) {COMMA} {writer(t.elem)}(out, &v->data[i]); }}"
        return codec(t, f"{guard} {lax}{read}", f"{LIST_OPEN} {self.each_item(loop)} {LIST_CLOSE}")

    def defs_set(self, t: SetT) -> list[str]:
        read = self.collect(t, "node->len", "&node->items[i]", reader(t.elem))
        each = f"TT_EACH_LIVE(v, j) {{ if (!first) {COMMA} first = false; {writer(t.elem)}(out, &v->keys.data[j]); }}"
        guard = list_guard("TT_ET_FROZEN" if isinstance(t, FrozenSetT) else "TT_ET_SET")
        if self.picks:
            each = f"{FILTERS_HELD} tt_dump_inc = tt_dump_exc = NULL; {each} {FILTERS_BACK}"
        return [
            define(read_head(t), f"{guard} tt_v_floor(e, TT_LAX); {read}"),
            write_def(t, f"{LIST_OPEN} bool first = true; {each} {LIST_CLOSE}"),
        ]

    def key_writer(self, key: Type) -> str:
        item = "&v->keys.data[i]"
        text = key == STR or (isinstance(key, EnumT) and self.enums[key.name].value_type() == STR)
        if text:
            return f"{writer(key)}(out, {item});"
        if key in (INT, BOOL) or isinstance(key, EnumT):
            opened = f"if (tt_dump_flags & TT_DUMP_PYTHON) tt_text_byte(out, '@'); else {QUOTE}"
            closed = f"if (!(tt_dump_flags & TT_DUMP_PYTHON)) {QUOTE}"
            return f"{opened} {writer(key)}(out, {item}); {closed}"
        raise self.fail(f"a dict with {show(key)} keys cannot be written as JSON")

    def each_entry(self, key: Type, entry: str) -> str:
        if not self.picks:
            return entry
        table, picked = "", EACH_ITEM
        if key == STR:
            picked = "v->keys.data[i].ptr, v->keys.data[i].len"
        elif isinstance(key, EnumT) and self.enums[key.name].mixin == "str":
            table, picked = value_table(self.enums[key.name]), "t[v->keys.data[i]], t_n[v->keys.data[i]]"
        return f"{table} {FILTERS_HELD} if (tt_dump_step({picked})) {{ {entry} }} {FILTERS_BACK}"

    def defs_dict(self, t: DictT) -> list[str]:
        m, ct = mangle(t), ctype(t)
        key, value = t.key, t.value
        drops = f"if (kok) {{ {dropped(key, '&k')} }} if (vok) {{ {dropped(value, '&v')} }} ok = false;"
        read = (
            f"if (node->kind != TT_JSON_OBJECT || node->attributes) return tt_fail(e, loc, node, TT_ET_DICT); {ct} r = "
            f"{{0}}; bool ok = true; "
            f"for (int64_t i = 0; i < node->len; i++) {{ tt_loc at = tt_loc_key(loc, &node->names[i]), "
            f'shown = {{&at, "[key]", 0}}; '
            f"{ctype(key)} k; {ctype(value)} v; "
            f"bool kok = {reader(key)}(&node->names[i], &k, e, &shown), vok = "
            f"{reader(value)}(&node->items[i], &v, e, &at); "
            f"if (kok && vok) tt_put_{m}(&r, k, v); else {{ {drops} }} }} "
            f"if (!ok) {{ tt_drop_{m}(&r); return false; }} *out = r; return true;"
        )
        live = live_entry("&v->gone", "i")
        entry = (
            f"if (!first) {COMMA} first = false; {self.key_writer(key)} {COLON} {writer(value)}(out, &v->vals.data[i]);"
        )
        each = f"for (int64_t i = 0; i < v->keys.len; i++) if ({live}) {{ {self.each_entry(key, entry)} }}"
        return codec(t, read, f"{OPEN} bool first = true; {each} {CLOSE}")

    def element_block(self, i: int, element: Type) -> str:
        return (
            f"{{ tt_loc at = {{loc, NULL, {i}}}; if (node->len > {i}) "
            f"got[{i}] = {reader(element)}(&node->items[{i}], &r.f{i}, e, &at); "
            f"else tt_fail(e, &at, node, TT_ET_MISSING); if (!got[{i}]) ok = false; }}"
        )

    def defs_tuple(self, t: Type) -> list[str]:
        parts = parts_of(t)
        n = len(parts)
        blocks = " ".join(self.element_block(i, element) for i, element in enumerate(parts))
        cleanup = released([(element, f"&r.f{i}") for i, element in enumerate(parts)])
        read = (
            f"{list_guard('TT_ET_TUPLE')} "
            f"if (node->len > {n}) return tt_fail_tuple_long(e, loc, node, {n}, node->len); "
            f"tt_v_floor(e, TT_LAX); {ctype(t)} r = {{0}}; bool ok = true, got[{max(n, 1)}] = {{false}}; "
            f"{blocks} if (!ok) {{ {cleanup} return false; }} *out = r; return true;"
        )
        items = f" {COMMA} ".join(f"{writer(element)}(out, &v->f{i});" for i, element in enumerate(parts))
        return codec(t, read, f"{LIST_OPEN} {self.each_item(items)} {LIST_CLOSE}")

    def member_block(self, t: UnionT, i: int, member: Type) -> str:
        release = "" if is_copy(t) else f"if (best >= 0) tt_drop_{mangle(t)}(&result);"
        better = "(fields && t.fields && fields != t.fields ? fields < t.fields : t.degree < rank)"
        choice = held_as(t, member, "v")
        return (
            "{ tt_errors t = {0}; t.json_mode = e->json_mode; t.held = e->held; t.objects = e->objects; "
            f"tt_loc at = {{loc, {c_string(Labels(self.enums, self.models).of(member))[0]}, 0}}; "
            f"{ctype(member)} v; if ({reader(member)}(node, &v, &t, &at)) {{ "
            f"if (t.degree == TT_EXACT && !t.fields) {{ {release} *out = {choice}; "
            f"tt_errors_drop(&t); tt_errors_drop(&fail); return true; }} "
            f"if (best < 0 || {better}) {{ {release} result = {choice}; best = {i}; rank = t.degree; "
            f"fields = t.fields; }} "
            f"else {{ {dropped(member, '&v')} }} }} else if (best < 0) tt_errors_merge(&fail, &t); "
            f"tt_errors_drop(&t); }}"
        )

    def defs_union(self, t: UnionT) -> list[str]:
        chosen = variants(t, lambda member, name: f"{writer(member)}(out, &v->{name});", "v->tag")
        if t.told_by:
            return codec(t, self.tagged_body(t, Constraints().told(t)), chosen)
        blocks = " ".join(self.member_block(t, t.members.index(member), member) for member in t.declared())
        read = (
            f"{past_int(t)}int best = -1, rank = 0; int64_t fields = 0; {ctype(t)} result = {{0}}; "
            f"tt_errors fail = {{0}}; fail.json_mode = e->json_mode; {blocks} "
            "if (best >= 0) { *out = result; tt_v_floor(e, rank); if (fields) e->fields = tt_v_fields(e, fields - 1); "
            f"tt_errors_drop(&fail); return true; }} {none_fits(t)}"
        )
        return codec(t, read, chosen)

    def defs_enum(self, t: EnumT) -> list[str]:
        enum = self.enums[t.name]
        if enum.data:
            raise self.fail(f"`{t.name}` has tuple, float or `__init__` values, which JSON does not read as one number")
        kind = "literal_error" if t.name in self.literals else "enum"
        fail = expected(kind, enum.written_values())
        if isinstance(enum.values[0], int):
            return self.int_enum(t, enum, fail)
        return self.str_enum(t, enum, fail)

    def int_enum(self, t: EnumT, enum: Enumeration, fail: str) -> list[str]:
        table = int_table(enum)
        read = (
            f"{table} int64_t v = 0; bool found = tt_v_int_choice(node, {str(bool(enum.mixin)).lower()}, &v, loc); "
            f"for (int64_t i = 0; found && i < {len(enum.values)}; i++) if (t[i] == v) "
            f"{{ *out = i; return tt_v_chosen(node, e); }} {fail}"
        )
        return codec(t, read, f"{table} tt_json_put_int(out, t[*v]);")

    def str_enum(self, t: EnumT, enum: Enumeration, fail: str) -> list[str]:
        tables = value_table(enum)
        read = (
            f"{tables} if (node->kind == TT_JSON_STR) for (int64_t i = 0; i < {len(enum.values)}; i++) "
            "if (node->len == t_n[i] && memcmp(node->ptr, t[i], (size_t)t_n[i]) == 0) { *out = i; return true; } "
            f"{fail}"
        )
        return codec(t, read, f"{tables} tt_json_put_str(out, t[*v], t_n[*v]);")

    def check_model(self, model: Model) -> None:
        hooked = {*self.field_hooks, *self.stages}
        unhooked = [n for n, v in model.field_validators.items() if v and (model.name, n) not in hooked]
        if unhooked or (model.model_validators and model.name not in self.model_hooks):
            raise self.fail(f"`{model.name}` has validators that no function was given for")

    def constant(self, t: Type, node: ast.expr) -> str:
        if isinstance(t, OptT):
            if isinstance(node, ast.Constant) and node.value is None:
                return f"({ctype(t)}){{0}}"
            return f"tt_some_{mangle(t)}({self.constant(t.inner, node)})"
        scalar = scalar_literal(t, literal_value(node))
        if scalar is not None:
            return scalar
        if isinstance(t, EnumT) and isinstance(node, ast.Attribute) and node.attr in self.enums[t.name].members:
            return f"INT64_C({self.enums[t.name].members.index(node.attr)})"
        if isinstance(t, ListT | SetT | DictT) and empty_display(node):
            return f"({ctype(t)}){{0}}"
        raise self.fail("a default value of this kind needs the function that computes it, given as `defaults`")

    def default_value(self, model: Model, f: ModelField) -> str | None:
        named = self.defaults.get((model.name, f.name))
        if named is not None:
            return f"{named}()"
        built = f.default if f.default is not None else f.default_factory
        return None if built is None else self.constant(f.type, built)

    def default_step(self, model: Model, f: ModelField) -> str | None:
        value = self.default_value(model, f)
        if value is None or (model.name, f.name) not in self.defaults:
            return None if value is None else f"r.f_{f.name} = {value};"
        return f"if (!tt_unwinding) r.f_{f.name} = {value};"

    def stages_of(self, model: Model, f: ModelField) -> Stages | None:
        return self.stages.get((model.name, f.name))

    def field_steps(self, model: Model, f: ModelField, target: str, at: str = "&at") -> list[str]:
        def hooked(hooks: Mapping[tuple[str, str], str]) -> list[str]:
            hook = hooks.get((model.name, f.name))
            return [f"{hook}(&{target}, e, {at}, v, &r, got)"] if hook else []

        steps = hooked(self.before_hooks)
        if (model.str_strip_whitespace or f.strip) and STR in (f.type, present(f.type)):
            held = f"&{target}" if f.type == STR else f"tt_val_{mangle(f.type)}(&{target})"
            steps.append(f"tt_v_strip({held})" if f.type == STR else f"(!{target}.has || tt_v_strip({held}))")
        if f.checks.limited:
            steps.append(f"{checker(f.type, f.checks)}(&{target}, v, e, {at})")
        return [*steps, *self.after_steps(model, f, target, at), *hooked(self.field_hooks)]

    def after_steps(self, model: Model, f: ModelField, target: str, at: str) -> list[str]:
        stages = self.stages_of(model, f) or Stages()
        steps: list[str] = []
        for step, stage in stages.after:
            given = f"in[{stage}]" if stages.before else "v"
            if isinstance(step, str):
                steps.append(f"{step}(&{target}, e, {at}, {given}, &r, got)")
            else:
                self.require(f.type, step)
                steps.append(f"{checker(f.type, step)}(&{target}, {given}, e, {at})")
        return steps

    def checks(self, model: Model, f: ModelField, target: str, ok: str, at: str = "&at") -> str:
        steps = self.field_steps(model, f, target, at)
        wiped = f"memset(&{target}, 0, sizeof {target});"
        return " ".join(
            f"if ({ok} && !{step}) {{ {dropped(f.type, f'&{target}')} {wiped} {ok} = false; }}" for step in steps
        )

    def prepared(self, f: ModelField) -> str:
        self.at = f.node
        self.require(f.type, f.checks)
        return f"r.f_{f.name}"

    def field_block(self, model: Model, f: ModelField, i: int) -> str:
        key, n = c_string(f.key)
        later = "".join(
            f"if (!v && (v = tt_json_get(node, {lit}, {m}))) at.name = {lit}; "
            for lit, m in map(c_string, model.accepted_keys(f)[1:])
        )
        target = self.prepared(f)
        read_with = reader(f.type, f.constraints if f.constraints.discriminator else None)
        steps = self.checks(model, f, target, f"got[{i}]")
        fits = "" if (model.name, f.name) in self.before_hooks else list_fits(f.type, f.checks, "v", "&at")
        read = f"got[{i}] = {fits}{read_with}(v, &{target}, e, &at);"
        call = moded(f.type, "tt_bytes_val", model.val_json_bytes, read)
        default = self.default_step(model, f)
        word, bit = flag_of(SET_FIELD, i)
        seen = f"r.f_{word} |= INT64_C({bit}); " if model.tracked else ""
        seen += f"used[{i}] = at.name; " if model.extra != "ignore" else ""
        absent = f"{default} got[{i}] = true;" if default else "tt_fail(e, &at, node, TT_ET_MISSING);"
        taken, stages = f"{call} {steps}", self.stages_of(model, f)
        if stages is not None and stages.before:
            objects = str(not json_native(f.type)).lower()
            wiped = f"{dropped(f.type, f'&{target}')} memset(&{target}, 0, sizeof {target}); got[{i}] = false;"
            steps = f"{wiped} {staged(stages.before, taken, '&at', objects)}"
            taken = staged(stages.before, taken, "&at", "e->objects")
        if default and steps and f.validate_default:
            absent += " " + self.checked_default(f, target, steps)
        return (
            f"{{ tt_json *v = tt_json_get(node, {key}, {n}); tt_loc at = {{loc, {key}, 0}}; {later}"
            f"if (v) {{ {taken} set++; {seen}"
            f"}} else {{ {absent} }} "
            f"if (!got[{i}]) ok = false; }}"
        )

    def checked_default(self, f: ModelField, target: str, steps: str) -> str:
        shown = (
            "tt_text dt = {0}; tt_writing was = tt_writing_begin(); tt_json_keep = true; "
            f"if (!tt_unwinding) {writer(f.type)}(&dt, &{target}); tt_writing_set(&was); tt_str ds = tt_jv_made(&dt);"
        )
        parsed = "tt_json_doc dd = {0}; tt_json *v = tt_jv(&ds, &dd, 0);"
        return f"{{ {shown} {parsed} {steps} tt_json_free(&dd); tt_drop_str(&ds); }}"

    def extra_read(self, count: int) -> str:
        known = f"tt_v_used(used, {count}, &node->names[j])"
        copied = f"if (!{known}) {{ sub.names[k] = node->names[j]; sub.items[k++] = node->items[j]; }}"
        return (
            "if (!node->attributes) { int64_t n = 0; "
            f"for (int64_t j = 0; j < node->len; j++) if (!{known}) n++; "
            "tt_json sub = *node; sub.len = n; sub.names = NULL; sub.items = NULL; "
            "if (n) { sub.names = tt_alloc((size_t)n * sizeof(tt_json)); "
            "sub.items = tt_alloc((size_t)n * sizeof(tt_json)); } "
            f"int64_t k = 0; for (int64_t j = 0; j < node->len; j++) {copied} "
            f"{reader(EXTRAS)}(&sub, &r.f_{EXTRA_FIELD}, e, loc); "
            "if (n) { tt_free(sub.names); tt_free(sub.items); } set += n; } "
        )

    def after_hook(self, model: Model, cleanup: str) -> str:
        hook, node = self.model_hooks.get(model.name), "given" if model.name in self.model_stages else "node"
        return f"if (!{hook}(&r, e, loc, {node})) {{ {cleanup} return false; }} " if hook else ""

    def entered(self, t: ClassT, model: Model, read: str) -> list[str]:
        hooks = self.model_stages.get(model.name)
        if hooks is None:
            return [self.read(t, read)]
        inner = f"{reader(t)}_checked"
        params = f"tt_json *node, {ctype(t)} *out, tt_errors *e, const tt_loc *loc, tt_json *given"
        body = f"e->objects = objects; ok = {inner}(v, out, e, loc, node); e->objects = was;"
        run = staged(hooks, body, "loc", "e->objects", "")
        outer = f"tt_json *v = node; bool ok = false, was = e->objects; {run} return ok;"
        return [define(f"static bool {inner}({params})", f"(void)given; {read}"), self.read(t, outer)]

    def defs_root(self, t: ClassT, model: Model) -> list[str]:
        f = model.fields[0]
        held = self.prepared(f)
        cleanup = " ".join(dropped(x.type, f"&r.f_{x.name}") for x in [f, *model.privates])
        steps = self.checks(model, f, held, "ok", "loc")
        taken = moded(f.type, "tt_bytes_val", model.val_json_bytes, f"ok = {reader(f.type)}(v, &{held}, e, loc);")
        checked, stages = f"{taken} {steps}", self.stages_of(model, f)
        if stages is not None and stages.before:
            checked = staged(stages.before, checked, "loc", "e->objects")
        read = (
            f"{ctype(t)} r = {{0}}; tt_json *v = node; const bool got[1] = {{false}}; (void)got; bool ok = false; "
            f"{checked} if (!ok) return false; {self.private_steps(model)}{self.after_hook(model, cleanup)}"
            "e->fields = tt_v_fields(e, 1); *out = r; return true;"
        )
        written = moded(f.type, "tt_bytes_ser", model.ser_json_bytes, f"{writer(f.type)}(out, &v->f_{f.name});")
        return [*self.entered(t, model, read), write_def(t, written)]

    def private_steps(self, model: Model) -> str:
        steps: list[str] = []
        for p in model.privates:
            self.at = p.node
            steps.append(f"{self.default_step(model, p)} ")
        return "".join(steps)

    def defs_model(self, t: ClassT) -> list[str]:
        model = self.model(t)
        self.at = model.node
        if model.typed:
            return typed_codec(t, model)
        self.check_model(model)
        if model.root:
            return self.defs_root(t, model)
        fields = model.fields
        blocks = " ".join(self.field_block(model, f, i) for i, f in enumerate(fields))
        cleanup = " ".join(dropped(f.type, f"&r.f_{f.name}") for f in [*fields, *model.privates])
        allowed = model.extra == "allow"
        cleanup += f" {dropped(EXTRAS, f'&r.f_{EXTRA_FIELD}')}" if allowed else ""
        guarded = released([(f.type, f"&r.f_{f.name}") for f in fields])
        extra = (
            "for (int64_t j = 0; j < node->len && !node->attributes; j++) "
            f"if (!tt_v_used(used, {len(fields)}, &node->names[j])) "
            "{ tt_loc at = tt_loc_key(loc, &node->names[j]); "
            "tt_fail(e, &at, &node->items[j], TT_ET_EXTRA); ok = false; } "
            if model.extra == "forbid"
            else ""
        )
        after = self.after_hook(model, cleanup)
        unread = " || node->attributes" if model.dataclass else ""
        used = "" if model.extra == "ignore" else f"const char *used[{max(len(fields), 1)}] = {{NULL}}; "
        read = (
            f'if (node->kind != TT_JSON_OBJECT{unread}) return tt_fail_model(e, loc, node, "{model.name}", '
            f"{str(model.dataclass).lower()}); "
            f"{ctype(t)} r = {{0}}; bool ok = true, got[{max(len(fields), 1)}] = {{false}}; int64_t set "
            f"= 0; {used}{blocks} {extra}if (!ok) {{ {guarded} return false; }} "
            f"{self.extra_read(len(fields)) if allowed else ''}{self.private_steps(model)}"
            f"{after}e->fields = tt_v_fields(e, set); *out = r; return true;"
        )
        return [*self.entered(t, model, read), self.model_write(t, model)]

    def defs_open(self, t: DynT) -> list[str]:
        base = ClassT(t.name)
        model, m, ct = self.model(base), c_name(t.name), ctype(base)
        names = [(f.name, ctype(f.type)) for f in [*model.fields, *model.privates]]
        names += [(word, "int64_t") for word in flag_words(SET_FIELD, len(model.fields)) if model.tracked]
        names += [(EXTRA_FIELD, ctype(EXTRAS))] * (model.extra == "allow")
        held = ", ".join(f".f_{name} = *({of} *)((char *)v->data + v->vt->o_{name})" for name, of in names)
        read = f"{ct} r; if (!{reader(base)}(node, &r, e, loc)) return false; *out = tt_box_{m}_as_{m}(r); return true;"
        shown = f"{ct} held = {{{held}}};"
        if not model.computed or model.serializer is not None:
            return codec(t, read, f"{shown} {writer(base)}(out, &held);")
        own = [(c, f"o->vt->m_{c.name}", self.computed[model.name, c.name]) for c in model.computed]
        computed = [replace(c, call=f"({slot} ? {slot}(o->data) : {of_base}(v))") for c, slot, of_base in own]
        name, text = f"tt_json_open_{mangle(base)}", self.model_text(replace(model, computed=computed), None)
        whole = f"static void {name}(tt_text *out, {ct} *v, {ctype(t)} *o) {{ {text} }}"
        return [whole, *codec(t, read, f"{shown} {name}(out, &held, v);")]

    def field_write(self, model: Model, f: ModelField | ComputedField, comma: str) -> str:
        alias, name = (put(f"{json.dumps(k, ensure_ascii=False)}:") for k in (f.shown_key, f.name))
        key = name if alias == name else f"if (tt_dump_flags & TT_DUMP_NAMES) {{ {name} }} else {{ {alias} }}"
        if isinstance(f, ComputedField):
            text, none = f"{comma} {key} {writer(f.type)}(out, &got);", none_test(f.type, "got")
            text = text if none is None else f"if (!((tt_dump_flags & TT_DUMP_PRESENT) && {none})) {{ {text} }}"
            value = asked(f.type, f.call or f"{self.computed[model.name, f.name]}(v)")
            text = f"{{ {value} {text} {dropped(f.type, '&got')} }}"
        else:
            text = f"{comma} {key} {self.field_value(model, f)}"
        tests = self.left_out(model, f)
        return f"if (!({' || '.join(tests)})) {{ {text} }}" if tests else text

    def serialized(self, s: Serialization) -> str:
        call = asked(s.type, f"{c_function(s.func)}(v)")
        return f"{{ {call} {writer(s.type)}(out, &got); {dropped(s.type, '&got')} }}"

    def written(self, s: Serialization | None, plain: str) -> str:
        if s is None:
            return plain
        made = self.serialized(s)
        return f"if (tt_dump_flags & TT_DUMP_PYTHON) {{ {plain} }} else {made}" if s.json_only else made

    def field_value(self, model: Model, f: ModelField) -> str:
        plain = f"{writer(f.type)}(out, &v->f_{f.name});"
        return self.written(f.serializer, moded(f.type, "tt_bytes_ser", model.ser_json_bytes, plain))

    def left_out(self, model: Model, f: ModelField | ComputedField) -> list[str]:
        if isinstance(f, ComputedField):
            return ["(tt_dump_flags & TT_DUMP_NO_COMPUTED)"]
        none, tests = none_test(f.type, f"v->f_{f.name}"), []
        if none is not None:
            tests.append(f"((tt_dump_flags & TT_DUMP_PRESENT) && {none})")
        if model.tracked:
            word, bit = flag_of(SET_FIELD, model.fields.index(f))
            tests.append(f"((tt_dump_flags & TT_DUMP_GIVEN) && !(v->f_{word} & INT64_C({bit})))")
        if self.drops_defaults and not f.required and (f.serializer is None or f.serializer.inner):
            tests.append(f"((tt_dump_flags & TT_DUMP_CHANGED) && {self.same_as_default(model, f)}(v))")
        return tests

    def holds_any(self, t: Type) -> bool:
        work, seen = [t], {t}
        while work:
            parts = [part for part in self.parts(work.pop()) if part not in seen]
            seen.update(parts)
            work += parts
        return RAW in seen

    def same_text(self, f: ModelField) -> str:
        write = f"{writer(f.type)}(&a, &v->f_{f.name}); {writer(f.type)}(&b, &d);"
        compare = "same = tt_unwinding || (a.len == b.len && memcmp(a.ptr, b.ptr, a.len) == 0);"
        return f"tt_text a = {{0}}, b = {{0}}; {write} {compare} tt_free(a.ptr); tt_free(b.ptr);"

    def same_as_default(self, model: Model, f: ModelField) -> str:
        t = ClassT(model.name)
        name, held = f"tt_json_default_{mangle(t)}_{f.name}", f"&v->f_{f.name}"
        compare = f"same = tt_eq_{mangle(f.type)}({held}, &d);"
        if f.type == RAW:
            compare = f"same = tt_tree_alike({held}.f_$tree, &d.f_$tree, 0);"
        elif self.holds_any(f.type):
            compare = self.same_text(f)
        self.defs.append(
            f"static bool {name}({ctype(t)} *v) {{ if (tt_unwinding) return true; bool same = true; "
            f"tt_writing was = tt_writing_begin(); {ctype(f.type)} d = {self.default_value(model, f)}; "
            f"if (!tt_unwinding) {{ {compare} }} tt_writing_set(&was); "
            f"{dropped(f.type, '&d')} return same || tt_unwinding; }}"
        )
        return name

    def model_write(self, t: ClassT, model: Model) -> str:
        plain = self.model_text(model, None)
        return write_def(t, self.written(model.serializer, plain))

    def model_text(self, model: Model, names: Collection[str] | None) -> str:
        fields = [f for f in model.fields if not f.exclude]
        kept = model.extra == "allow" and names is None
        items: list[ModelField | ComputedField | None] = [*fields, *([None] if kept else []), *model.computed]
        shown = [f for f in items if f is None or names is None or f.name in names]
        if not self.picks and not kept and not any(self.may_skip(model, f) for f in shown if f is not None):
            parts = [self.field_write(model, f, COMMA if i else "") for i, f in enumerate(f for f in shown if f)]
            return f"tt_json_in_model++; {OPEN} {' '.join(parts)} {CLOSE} tt_json_in_model--;"
        comma = f"if (!first) {COMMA} first = false;"
        parts = [
            self.extra_write(comma) if f is None else self.picked(self.field_write(model, f, comma), f) for f in shown
        ]
        body = f"{FILTERS_HELD if self.picks else ''} {' '.join(parts)}"
        return f"tt_json_in_model++; {OPEN} bool first = true; {body} {CLOSE} tt_json_in_model--;"

    def may_skip(self, model: Model, f: ModelField | ComputedField) -> bool:
        return none_test(f.type, "") is not None if isinstance(f, ComputedField) else bool(self.left_out(model, f))

    def picked(self, part: str, f: ModelField | ComputedField) -> str:
        if not self.picks:
            return part
        name, n = c_string(f.name)
        return f"if (tt_dump_step({name}, {n})) {{ {part} }} {FILTERS_BACK}"

    def extra_write(self, comma: str) -> str:
        held = f"v->f_{EXTRA_FIELD}"
        none = none_test(RAW, f"{held}.vals.data[i]")
        key = f"{held}.keys.data[i]"
        entry = f"{comma} {writer(STR)}(out, &{key}); {COLON} {writer(RAW)}(out, &{held}.vals.data[i]);"
        if self.picks:
            entry = f"if (tt_dump_step({key}.ptr, {key}.len)) {{ {entry} }} {FILTERS_BACK}"
        return (
            f"for (int64_t i = 0; i < {held}.keys.len; i++) if ({live_entry(f'&{held}.gone', 'i')} && "
            f"!((tt_dump_flags & TT_DUMP_PRESENT) && {none})) {{ {entry} }}"
        )

    def subset(self, name: str, t: ClassT, names: Collection[str]) -> str:
        if self.model(t).serializer is not None:
            message = f"`{t.name}` has a `model_serializer`, which writes the whole model, so no fields can be picked"
            raise self.fail(message)
        return f"static void {name}(tt_text *out, {ctype(t)} *v) {{ {self.model_text(self.model(t), names)} }}"

    def require(self, t: Type, c: Constraints) -> None:
        if c == Constraints():
            return
        name = checker(t, c)
        if name in self.done:
            return
        self.done.add(name)
        self.add(t)
        if c.discriminator is not None and not c.limited:
            self.defs.append(self.tagged_reader(t, c))
            return
        head = f"static bool {name}({ctype(t)} *v, tt_json *node, tt_errors *e, const tt_loc *loc)"
        if isinstance(t, OptT):
            self.require(t.inner, c)
            self.defs.append(
                define(head, f"return !v->has || {checker(t.inner, c)}(tt_val_{mangle(t)}(v), node, e, loc);")
            )
        else:
            self.defs.append(define(head, self.check_code(t, c)))
        taken = f"if (!({list_fits(t, c, 'node', 'loc')}{reader(t)}(node, out, e, loc))) return false;"
        read = f"{taken} if ({name}(out, node, e, loc)) return true;"
        self.defs.append(define(read_head(t, c), f"{read} {dropped(t, 'out')} return false;"))

    def tag_names(self, t: UnionT, key: str) -> list[list[str]]:
        found: list[list[str]] = []
        for member in t.members:
            names = self.model(member).tag_values(key) if isinstance(member, ClassT) else None
            if names is None:
                message = f"each member of the union tells itself apart by a `Literal` of text in `{key}`"
                raise self.fail(f"{message}; {show(member)} does not")
            found.append(names)
        flat = [name for names in found for name in names]
        if len(set(flat)) != len(flat):
            raise self.fail(f"two members of the union have the same `{key}` value")
        return found

    def fronted(self, member: Type) -> str:
        keys = [c_string(f.key)[0] for f in self.model(member).fields] if isinstance(member, ClassT) else []
        listed = ", ".join(keys)
        front = f"static const char *const keys[] = {{{listed}}}; tt_json_front(node, keys, {len(keys)});"
        return f"if (e->fronted) {{ {front} }} " if keys else ""

    def tagged_branch(self, t: UnionT, i: int, name: str) -> str:
        lit, n = c_string(name)
        return (
            f"if (tag->len == {n} && memcmp(tag->ptr, {lit}, {n}) == 0) {{ tt_loc at = {{loc, {lit}, 0}}; "
            f"{self.fronted(t.members[i])}"
            f"{ctype(t.members[i])} v; if (!{reader(t.members[i])}(node, &v, e, &at)) return false; "
            f"*out = {held_as(t, t.members[i], 'v')}; return true; }}"
        )

    def tag_keys(self, t: UnionT, name: str) -> list[str]:
        tags = [self.model(member).tag(name) for member in t.members if isinstance(member, ClassT)]
        keys = {key for tag in tags if tag is not None for key in tag.choices or (tag.key,)}
        if len(keys) > 1:
            raise self.fail(f"each member of the union reads `{name}` under the same single alias, as pydantic asks")
        return list(dict.fromkeys((name, *keys)))

    def tagged_body(self, t: UnionT, c: Constraints) -> str:
        key = c.discriminator or ""
        lent = any(isinstance(member, ClassT) and member.name in self.lent for member in t.members)
        whole = f"if (node->kind == TT_JSON_KEPT) return {reader(t)}(node, out, e, loc); " if lent else ""
        tags = sorted(enumerate(self.tag_names(t, key)), key=lambda pair: c.rank(t.members[pair[0]]))
        keys = self.tag_keys(t, key)
        gets = [f"tag = tt_json_get(node, {', '.join(map(str, c_string(k)))});" for k in keys]
        quoted = c_string(" | ".join(f"'{k}'" for k in keys))[0]
        expected = c_string(", ".join(repr(name) for _, names in tags for name in names))[0]
        branches = " ".join(self.tagged_branch(t, i, name) for i, names in tags for name in names)
        return (
            f"{whole}if (node->kind != TT_JSON_OBJECT) "
            "return tt_fail(e, loc, node, tt_v_from_text(e) ? TT_ET_DICT : TT_ET_MODEL_ATTRIBUTES); "
            f"tt_json *tag; {' if (!tag) '.join(gets)} "
            f"if (!tag) return tt_fail_tag(e, loc, node, {quoted}, NULL, {expected}); "
            f"if (tag->kind == TT_JSON_STR) {{ {branches} }} "
            f"return tt_fail_tag(e, loc, node, {quoted}, tag, {expected});"
        )

    def tagged_reader(self, t: Type, c: Constraints) -> str:
        if isinstance(t, OptT):
            self.require(t.inner, c)
            return define(read_head(t, c), self.opt_body(t, reader(t.inner, c)))
        if not isinstance(t, UnionT):
            raise self.fail(f"`discriminator` tells the members of a union apart, and {show(t)} is not a union")
        return define(read_head(t, c), self.tagged_body(t, c))

    def cons_literal(self, c: Constraints, real: bool) -> str:
        parts = [f".{k} = {bound(v, real)}" for k, v in limits(c)]
        parts += [f".{k} = {-1 if v is None else v}" for k, v in (("min_len", c.min_length), ("max_len", c.max_length))]
        table = ""
        if c.pattern is not None:
            regex = compile_regex(c.pattern, self.at)
            self.uses_unicode = self.uses_unicode or regex.unicode
            table = code_table(regex)
            parts += [
                f".pattern = {c_string(c.pattern)[0]}",
                ".code = code",
                f".category = {UNICODE_TABLES if regex.unicode else 'NULL'}",
            ]
        return f"{table} static const tt_cons c = {{{', '.join(parts)}}};"

    def check_code(self, t: Type, c: Constraints) -> str:
        used = {n for n in (*NUMERIC, *DIGITS, *LENGTHS, "pattern", "zoned") if getattr(c, n) is not None}
        rules = json_rules(t)
        form = self.form_of(t)
        held = form.length if form is not None else ""
        sized = held or type(t) in SIZES
        allowed = rules.limits if rules is not None else ALLOWED.get(t) or (LENGTHS if sized else ())
        stray = used - set(allowed)
        if stray:
            raise self.fail(f"`{min(stray)}` does not apply to {show(t)}")
        if rules is not None and rules.check is not None:
            return rules.check({name: getattr(c, name) for name in rules.limits})
        decl = self.cons_literal(c, t == FLOAT)
        if t in (INT, FLOAT):
            numbers = ("true", "*v", "0") if t == INT else ("false", "0", "*v")
            return f"{decl} return tt_v_check_number(&c, {', '.join(numbers)}, node, e, loc);"
        if t == STR and c.later and c.pattern is not None:
            return f"{decl} tt_json held = tt_v_text_node(v); return tt_v_check_pattern(&c, v, &held, e, loc);"
        if t == STR and not c.later:
            return f"{decl} return tt_v_check_str(&c, v, node, e, loc);"
        count, what = SIZES.get(type(t), (held or "v->chars", "Value"))
        return f'{decl} return tt_v_check_items(&c, {count}, "{"Value" if c.later else what}", node, e, loc);'


def json_functions(types: Iterable[Type], models: Mapping[str, Model], options: Options | None = None) -> list[Part]:
    codec = Codec(models, options := options or Options())
    for t in types:
        codec.add(t)
    for t, c in options.constrained:
        codec.require(t, c)
    codec.defs += [codec.subset(name, t, names) for name, t, names in options.subsets]
    defs = list(dict.fromkeys(codec.defs))
    categories = [unicode_definition()] if codec.uses_unicode else []
    return [*categories, *map(Header, codec.preludes), *map(prototype, defs), *defs]
