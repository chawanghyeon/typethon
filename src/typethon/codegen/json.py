import ast
import json
import sys
import zlib
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field

from typethon.codegen.c_types import c_function, c_name, ctype, drop, live_entry, mangle, prototype, variants
from typethon.codegen.enums import int_table, value_table
from typethon.codegen.headers import BYTES_JSON, DECIMAL_JSON, JSON, REGEX, TEMPORAL_JSON, UUID_JSON, VALIDATE, header
from typethon.codegen.intrinsics import c_string, constant, number_constant
from typethon.codegen.regex import UNICODE_TABLES, code_table, unicode_definition
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at
from typethon.middle.datetimes import JSON_TEMPORALS, WRITTEN
from typethon.middle.decimals import decimal_bound
from typethon.middle.program import Enumeration
from typethon.middle.regex_compile import compile_regex
from typethon.middle.types import (
    BOOL,
    BYTES,
    DECIMAL,
    FLOAT,
    INT,
    JSONV,
    NAME_EMAIL,
    STR,
    TIMEDELTA,
    UUID,
    ClassT,
    DictT,
    DynT,
    EnumT,
    FormatT,
    FrozenSetT,
    ListT,
    LitT,
    NamedT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    formats,
    is_copy,
    present,
    refinements,
    show,
)
from typethon.middle.url_types import is_url, rule_of
from typethon.middle.web_model import ComputedField, Constraints, Model, ModelField, Serialization, pydantic_version
from typethon.syntax.astutil import blank, named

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
EXTERNAL: dict[Type, Callable[[Type], list[str]]] = {}
PRELUDES: dict[Type, str] = {DECIMAL: DECIMAL_JSON, UUID: UUID_JSON, BYTES: BYTES_JSON}
RAW = JSONV
EXTRAS = DictT(STR, RAW)
EXTRA_FIELD = "model_extra"
SECRET = ClassT("SecretStr")
SCALAR_TYPES = (INT, FLOAT, BOOL, STR)
NUMERIC = ("gt", "ge", "lt", "le", "multiple_of")
DIGITS = ("max_digits", "decimal_places")
LENGTHS = ("min_length", "max_length")
ALLOWED: dict[Type, tuple[str, ...]] = {
    INT: NUMERIC,
    FLOAT: NUMERIC,
    DECIMAL: (*NUMERIC, *DIGITS),
    STR: (*LENGTHS, "pattern"),
}
SIZES: dict[type, tuple[str, str]] = {
    ListT: ("v->len", "List"),
    VarTupleT: ("v->len", "Tuple"),
    SetT: ("v->used", "Set"),
    DictT: ("v->used", "Dictionary"),
}
SCALAR_VALUES: dict[Type, tuple[type, ...]] = {INT: (int,), FLOAT: (int, float), BOOL: (bool,), STR: (str,)}
SET_FIELD = "model_set"
EMPTY_CALLS = ("list", "dict", "set", "tuple")
MISSING = object()


def suffix(c: Constraints | None) -> str:
    if c is None or c == Constraints():
        return ""
    return f"_c{zlib.crc32(repr(c).encode()):08x}"


def refined(t: Type) -> str:
    marked = [*(r for r in refinements(t) if isinstance(r, LitT)), *formats(t)]
    return f"_l{zlib.crc32(repr(marked).encode()):08x}" if marked else ""


def reader(t: Type, c: Constraints | None = None) -> str:
    return f"tt_json_read_{mangle(t)}{refined(t)}{suffix(c)}"


def checker(t: Type, c: Constraints) -> str:
    return f"tt_json_check_{mangle(t)}{suffix(c)}"


def writer(t: Type) -> str:
    return f"tt_json_write_{mangle(t)}"


def text_reader(t: Type) -> str:
    return f"tt_text_read_{mangle(t)}{refined(t)}"


def texts_reader(t: Type) -> str:
    return f"tt_texts_read_{mangle(t)}{refined(t)}"


def read_head(t: Type, c: Constraints | None = None) -> str:
    return f"static bool {reader(t, c)}(tt_json *node, {ctype(t)} *out, tt_errors *e, const tt_loc *loc)"


def codec(t: Type, read: str, write: str) -> list[str]:
    return [define(read_head(t), read), write_def(t, write)]


def write_def(t: Type, body: str) -> str:
    return f"static void {writer(t)}(tt_text *out, {ctype(t)} *v) {{ {body} }}"


def limits(c: Constraints) -> list[tuple[str, int | float | None]]:
    return [("gt", c.gt), ("ge", c.ge), ("lt", c.lt), ("le", c.le), ("multiple", c.multiple_of)]


def holds_bytes(t: Type) -> bool:
    return t == BYTES or (not isinstance(t, ClassT | DynT) and any(holds_bytes(part) for part in components(t)))


def moded(t: Type, var: str, encoding: str, call: str) -> str:
    if not holds_bytes(t):
        return call
    return f"{{ int64_t was = {var}; {var} = {int(encoding == 'base64')}; {call} {var} = was; }}"


def define(head: str, body: str) -> str:
    return f"{head} {{ {body} }}"


def text_def(t: Type) -> str:
    return define(
        f"static bool {text_reader(t)}(tt_str *text, {ctype(t)} *out, tt_errors *e, const tt_loc *loc)",
        f"tt_json n = tt_v_text_node(text); return {reader(t)}(&n, out, e, loc);",
    )


def temporal_functions(t: Type) -> list[str]:
    assert isinstance(t, NamedT)
    write = f"char b[96]; int k = {WRITTEN[t.name]}; tt_dt_put_json(out, b, k);"
    if t == TIMEDELTA:
        write = f"if (tt_json_jsonable()) tt_dt_put_seconds(out, *v); else {{ {write} }}"
    return [
        define(read_head(t), f"return tt_dt_read_{t.name}(node, out, e, loc);"),
        write_def(t, write),
        text_def(t),
    ]


EXTERNAL.update(dict.fromkeys(JSON_TEMPORALS, temporal_functions))
PRELUDES.update(dict.fromkeys(JSON_TEMPORALS, TEMPORAL_JSON))


def dropped(t: Type, ptr: str) -> str:
    return "" if is_copy(t) else drop(t, ptr)


def released(held: list[tuple[Type, str]]) -> str:
    return " ".join(f"if (got[{i}]) {drop(t, ptr)}" for i, (t, ptr) in enumerate(held) if not is_copy(t))


def put(text: str) -> str:
    literal, n = c_string(text)
    return f"tt_text_put(out, {literal}, {n});"


OPEN, CLOSE, COMMA, COLON, QUOTE = put("{"), put("}"), put(","), put(":"), put('"')
LIST_OPEN, LIST_CLOSE = put("["), put("]")


def raw_functions(t: Type) -> list[str]:
    text = "tt_text s = {0}; tt_json_put_node(&s, node, true); out->f_text = tt_text_str(&s);"
    text += " out->f_objects = false; out->f_shared = false; out->f_tuples = 0; return true;"
    write = "tt_json_objects = tt_json_objects || v->f_objects; tt_text_put(out, v->f_text.ptr, (size_t)v->f_text.len);"
    return [*codec(t, f"(void)e; (void)loc; {text}", write), text_def(t)]


def list_guard(kind: str) -> str:
    return f"if (node->kind != TT_JSON_LIST) return tt_fail(e, loc, node, {kind});"


def expected_text(values: Iterable[object]) -> str:
    shown = [repr(v) for v in values]
    return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} or {shown[-1]}"


def label(t: Type) -> str:
    if isinstance(t, VarTupleT):
        return f"tuple[{label(t.elem)},...]"
    if isinstance(t, ListT | SetT):
        return f"{'list' if isinstance(t, ListT) else 'set'}[{label(t.elem)}]"
    if isinstance(t, DictT):
        return f"dict[{label(t.key)},{label(t.value)}]"
    if isinstance(t, TupleT):
        return f"tuple[{','.join(map(label, t.elems))}]"
    if isinstance(t, OptT):
        return f"nullable[{label(t.inner)}]"
    return f"enum[{t.name}]" if isinstance(t, EnumT) else show(t)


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


def member_choice(i: int, ct: str) -> str:
    return f"({ct}){{{i}, .m{i} = v}}"


@dataclass(frozen=True)
class Options:
    enums: Mapping[str, Enumeration] = field(default_factory=dict)
    literals: Collection[str] = ()
    defaults: Mapping[tuple[str, str], str] = field(default_factory=dict)
    field_hooks: Mapping[tuple[str, str], str] = field(default_factory=dict)
    before_hooks: Mapping[tuple[str, str], str] = field(default_factory=dict)
    computed: Mapping[tuple[str, str], str] = field(default_factory=dict)
    model_hooks: Mapping[str, str] = field(default_factory=dict)
    constrained: tuple[tuple[Type, Constraints], ...] = ()
    subsets: tuple[tuple[str, ClassT, frozenset[str]], ...] = ()
    drops_defaults: bool = False
    specs: bool = False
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
        self.drops_defaults = options.drops_defaults
        self.specs = options.specs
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
        if t in (RAW, SECRET, NAME_EMAIL) or is_url(t):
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
        if t in PRELUDES:
            self.preludes[PRELUDES[t]] = None
        for part in self.parts(t):
            self.add(part)
        self.defs += self.functions(t)

    def functions(self, t: Type) -> list[str]:
        if isinstance(t, LitT):
            return self.defs_literal(t)
        if isinstance(t, FormatT):
            return [define(read_head(t), "return tt_email_read(node, out, e, loc);"), text_def(t)]
        named = self.named_functions(t)
        if named is not None:
            return named
        kind = KINDS.get(type(t))
        if kind is None:
            raise self.fail(f"{show(t)} cannot be read from or written as JSON")
        make: Callable[[Type], list[str]] = getattr(self, f"defs_{kind}")
        return [*make(t), text_def(t), *self.sequence_texts(t)]

    def named_functions(self, t: Type) -> list[str] | None:
        if t in PRELUDES or t in EXTERNAL:
            return EXTERNAL[t](t) if t in EXTERNAL else []
        if isinstance(t, ClassT) and is_url(t):
            return self.defs_url(t)
        found = {RAW: raw_functions, SECRET: self.defs_secret, NAME_EMAIL: self.defs_name_email}.get(t)
        return None if found is None else found(t)

    def defs_secret(self, t: Type) -> list[str]:
        read = (
            f"tt_str s; if (!tt_json_read_str(node, &s, e, loc)) return false; {ctype(t)} r = {{0}}; "
            "r.f_secret_value = s; *out = r; return true;"
        )
        write = 'tt_json_put_str(out, "**********", v->f_secret_value.len > 0 ? 10 : 0);'
        return [*codec(t, read, write), text_def(t)]

    def defs_name_email(self, t: Type) -> list[str]:
        read = (
            f"tt_str n, m; if (!tt_email_read_pair(node, &n, &m, e, loc)) return false; {ctype(t)} r = {{0}}; "
            "r.f_name = n; r.f_email = m; *out = r; return true;"
        )
        return [*codec(t, read, "tt_email_write_pair(out, &v->f_name, &v->f_email);"), text_def(t)]

    def defs_url(self, t: ClassT) -> list[str]:
        spec, n = c_string(rule_of(t.name).spec())
        read = f"tt_str spec = tt_ascii_view({spec}, {n}); return tt_url_read(node, &spec, &out->f_href, e, loc);"
        write = "tt_json_put_str(out, v->f_href.ptr, v->f_href.len);"
        return [*codec(t, read, write), text_def(t)]

    def defs_literal(self, t: LitT) -> list[str]:
        fail = f'return tt_fail_expected(e, "literal_error", loc, node, {c_string(expected_text(t.values))[0]});'
        if t.name == "int":
            tests = " || ".join(f"node->i == {constant(v)}" for v in t.values)
            found = f"if (node->kind == TT_JSON_INT && !node->big && ({tests})) {{ *out = node->i; return true; }}"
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
        return codec(t, f"{guard} {lax}{read}", f"{LIST_OPEN} {loop} {LIST_CLOSE}")

    def defs_set(self, t: SetT) -> list[str]:
        read = self.collect(t, "node->len", "&node->items[i]", reader(t.elem))
        each = f"TT_EACH_LIVE(v, j) {{ if (!first) {COMMA} first = false; {writer(t.elem)}(out, &v->keys.data[j]); }}"
        guard = list_guard("TT_ET_FROZEN" if isinstance(t, FrozenSetT) else "TT_ET_SET")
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
            return f"{QUOTE} {writer(key)}(out, {item}); {QUOTE}"
        raise self.fail(f"a dict with {show(key)} keys cannot be written as JSON")

    def defs_dict(self, t: DictT) -> list[str]:
        m, ct = mangle(t), ctype(t)
        key, value = t.key, t.value
        drops = f"if (kok) {{ {dropped(key, '&k')} }} if (vok) {{ {dropped(value, '&v')} }} ok = false;"
        read = (
            f"if (node->kind != TT_JSON_OBJECT) return tt_fail(e, loc, node, TT_ET_DICT); {ct} r = "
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
        each = (
            f"for (int64_t i = 0; i < v->keys.len; i++) if ({live}) {{ if (!first) {COMMA} first = false; "
            f"{self.key_writer(key)} {COLON} {writer(value)}(out, &v->vals.data[i]); }}"
        )
        return codec(t, read, f"{OPEN} bool first = true; {each} {CLOSE}")

    def element_block(self, i: int, element: Type) -> str:
        return (
            f"{{ tt_loc at = {{loc, NULL, {i}}}; if (node->len > {i}) "
            f"got[{i}] = {reader(element)}(&node->items[{i}], &r.f{i}, e, &at); "
            f"else tt_fail(e, &at, node, TT_ET_MISSING); if (!got[{i}]) ok = false; }}"
        )

    def defs_tuple(self, t: TupleT) -> list[str]:
        n = len(t.elems)
        blocks = " ".join(self.element_block(i, element) for i, element in enumerate(t.elems))
        cleanup = released([(element, f"&r.f{i}") for i, element in enumerate(t.elems)])
        read = (
            f"{list_guard('TT_ET_TUPLE')} tt_v_floor(e, TT_LAX); {ctype(t)} r = {{0}}; bool ok = true, "
            f"got[{max(n, 1)}] = {{false}}; "
            f"{blocks} if (node->len > {n}) {{ tt_fail_tuple_long(e, loc, node, {n}, node->len); ok = false; }} "
            f"if (!ok) {{ {cleanup} return false; }} *out = r; return true;"
        )
        items = f" {COMMA} ".join(f"{writer(element)}(out, &v->f{i});" for i, element in enumerate(t.elems))
        return codec(t, read, f"{LIST_OPEN} {items} {LIST_CLOSE}")

    def member_block(self, t: UnionT, i: int, member: Type) -> str:
        ct = ctype(t)
        release = "" if is_copy(t) else f"if (best >= 0) tt_drop_{mangle(t)}(&result);"
        better = "(fields && t.fields && fields != t.fields ? fields < t.fields : t.degree < rank)"
        choice = member_choice(i, ct)
        return (
            f"{{ tt_errors t = {{0}}; t.json_mode = e->json_mode; tt_loc at = {{loc, "
            f"{c_string(label(member))[0]}, 0}}; "
            f"{ctype(member)} v; if ({reader(member)}(node, &v, &t, &at)) {{ "
            f"if (t.degree == TT_EXACT && !t.fields) {{ {release} *out = {choice}; "
            f"tt_errors_drop(&t); tt_errors_drop(&fail); return true; }} "
            f"if (best < 0 || {better}) {{ {release} result = {choice}; best = {i}; rank = t.degree; "
            f"fields = t.fields; }} "
            f"else {{ {dropped(member, '&v')} }} }} else if (best < 0) tt_errors_merge(&fail, &t); "
            f"tt_errors_drop(&t); }}"
        )

    def defs_union(self, t: UnionT) -> list[str]:
        blocks = " ".join(self.member_block(t, i, member) for i, member in enumerate(t.members))
        read = (
            f"int best = -1, rank = 0; int64_t fields = 0; {ctype(t)} result = {{0}}; tt_errors fail = {{0}}; "
            f"fail.json_mode = e->json_mode; {blocks} "
            "if (best >= 0) { *out = result; tt_v_floor(e, rank); if (fields) e->fields = tt_v_fields(e, fields - 1); "
            "tt_errors_drop(&fail); return true; } tt_errors_merge(e, &fail); return false;"
        )
        chosen = variants(t, lambda member, name: f"{writer(member)}(out, &v->{name});", "v->tag")
        return codec(t, read, chosen)

    def defs_enum(self, t: EnumT) -> list[str]:
        enum = self.enums[t.name]
        if enum.data:
            raise self.fail(f"`{t.name}` has tuple, float or `__init__` values, which JSON does not read as one number")
        kind = "literal_error" if t.name in self.literals else "enum"
        fail = f'return tt_fail_expected(e, "{kind}", loc, node, {c_string(expected_text(enum.values))[0]});'
        if isinstance(enum.values[0], int):
            return self.int_enum(t, enum, fail)
        return self.str_enum(t, enum, fail)

    def int_enum(self, t: EnumT, enum: Enumeration, fail: str) -> list[str]:
        table = int_table(enum)
        read = (
            f"{table} int64_t v = 0; tt_errors lax = {{0}}; bool found = tt_json_read_int(node, &v, &lax, loc); "
            f"tt_errors_drop(&lax); for (int64_t i = 0; found && i < {len(enum.values)}; i++) if (t[i] == v) "
            f"{{ if (node->kind != TT_JSON_INT) tt_v_floor(e, TT_LAX); *out = i; return true; }} {fail}"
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
        unhooked = [n for n, v in model.field_validators.items() if v and (model.name, n) not in self.field_hooks]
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
        return steps + hooked(self.field_hooks)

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

    def lookup_keys(self, model: Model, f: ModelField) -> list[str]:
        keys = list(f.choices) or [f.key]
        return [*keys, f.name] if model.populate_by_name and f.name not in keys else keys

    def field_block(self, model: Model, f: ModelField, i: int) -> str:
        key, n = c_string(f.key)
        later = "".join(
            f"if (!v && (v = tt_json_get(node, {lit}, {m}))) at.name = {lit}; "
            for lit, m in map(c_string, self.lookup_keys(model, f)[1:])
        )
        target = self.prepared(f)
        read_with = reader(f.type, f.constraints if f.constraints.discriminator else None)
        steps = self.checks(model, f, target, f"got[{i}]")
        call = moded(f.type, "tt_bytes_val", model.val_json_bytes, f"got[{i}] = {read_with}(v, &{target}, e, &at);")
        default = self.default_value(model, f)
        seen = f"r.f_{SET_FIELD} |= INT64_C(1) << {i}; " if model.tracked else ""
        absent = f"{target} = {default}; got[{i}] = true;" if default else "tt_fail(e, &at, node, TT_ET_MISSING);"
        if default and steps and model.validate_default:
            absent += " " + self.checked_default(f, target, steps)
        return (
            f"{{ tt_json *v = tt_json_get(node, {key}, {n}); tt_loc at = {{loc, {key}, 0}}; {later}"
            f"if (v) {{ {call} {steps} set++; {seen}"
            f"}} else {{ {absent} }} "
            f"if (!got[{i}]) ok = false; }}"
        )

    def checked_default(self, f: ModelField, target: str, steps: str) -> str:
        shown = f"tt_text dt = {{0}}; {writer(f.type)}(&dt, &{target}); tt_str ds = tt_text_str(&dt);"
        parsed = "tt_json_doc dd = {0}; tt_json_parse(&ds, &dd); tt_json *v = dd.root;"
        return f"{{ {shown} {parsed} {steps} tt_json_free(&dd); tt_drop_str(&ds); }}"

    def extra_read(self, t: ClassT) -> str:
        known = f"tt_json_known_{mangle(t)}(node->names[j].ptr, node->names[j].len)"
        copied = f"if (!{known}) {{ sub.names[k] = node->names[j]; sub.items[k++] = node->items[j]; }}"
        return (
            "{ int64_t n = 0; "
            f"for (int64_t j = 0; j < node->len; j++) if (!{known}) n++; "
            "tt_json sub = *node; sub.len = n; sub.names = NULL; sub.items = NULL; "
            "if (n) { sub.names = tt_alloc((size_t)n * sizeof(tt_json)); "
            "sub.items = tt_alloc((size_t)n * sizeof(tt_json)); } "
            f"int64_t k = 0; for (int64_t j = 0; j < node->len; j++) {copied} "
            f"{reader(EXTRAS)}(&sub, &r.f_{EXTRA_FIELD}, e, loc); "
            "if (n) { tt_free(sub.names); tt_free(sub.items); } set += n; } "
        )

    def after_hook(self, model: Model, cleanup: str) -> str:
        hook = self.model_hooks.get(model.name)
        return f"if (!{hook}(&r, e, loc, node)) {{ {cleanup} return false; }} " if hook else ""

    def defs_root(self, t: ClassT, model: Model) -> list[str]:
        f = model.fields[0]
        held = self.prepared(f)
        cleanup = " ".join(dropped(x.type, f"&r.f_{x.name}") for x in [f, *model.privates])
        steps = self.checks(model, f, held, "ok", "loc")
        taken = moded(f.type, "tt_bytes_val", model.val_json_bytes, f"ok = {reader(f.type)}(node, &{held}, e, loc);")
        read = (
            f"{ctype(t)} r = {{0}}; tt_json *v = node; bool ok = false; "
            f"{taken} "
            f"{steps} if (!ok) return false; {self.private_steps(model)}{self.after_hook(model, cleanup)}"
            "e->fields = tt_v_fields(e, 1); *out = r; return true;"
        )
        written = moded(f.type, "tt_bytes_ser", model.ser_json_bytes, f"{writer(f.type)}(out, &v->f_{f.name});")
        return codec(t, read, written)

    def private_steps(self, model: Model) -> str:
        steps: list[str] = []
        for p in model.privates:
            self.at = p.node
            steps.append(f"r.f_{p.name} = {self.default_value(model, p)}; ")
        return "".join(steps)

    def known_def(self, t: ClassT, model: Model) -> str:
        keys = (key for f in model.fields for key in self.lookup_keys(model, f))
        tests = [f"(n == {n} && memcmp(p, {lit}, {n}) == 0)" for lit, n in map(c_string, keys)]
        head = f"static bool tt_json_known_{mangle(t)}(const char *p, int64_t n)"
        return f"{head} {{ return {' || '.join(tests) or 'false'}; }}"

    def defs_model(self, t: ClassT) -> list[str]:
        model = self.model(t)
        self.at = model.node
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
            f"for (int64_t j = 0; j < node->len; j++) if (!tt_json_known_{mangle(t)}(node->names[j].ptr, "
            f"node->names[j].len)) "
            "{ tt_loc at = tt_loc_key(loc, &node->names[j]); "
            "tt_fail(e, &at, &node->items[j], TT_ET_EXTRA); ok = false; } "
            if model.extra == "forbid"
            else ""
        )
        after = self.after_hook(model, cleanup)
        read = (
            f'if (node->kind != TT_JSON_OBJECT) return tt_fail_model(e, loc, node, "{model.name}", '
            f"{str(model.dataclass).lower()}); "
            f"{ctype(t)} r = {{0}}; bool ok = true, got[{max(len(fields), 1)}] = {{false}}; int64_t set "
            f"= 0; {blocks} {extra}"
            f"if (!ok) {{ {guarded} return false; }} {self.extra_read(t) if allowed else ''}{self.private_steps(model)}"
            f"{after}e->fields = tt_v_fields(e, set); *out = r; return true;"
        )
        return [define(read_head(t), read), self.model_write(t, model), self.known_def(t, model)]

    def defs_open(self, t: DynT) -> list[str]:
        base = ClassT(t.name)
        model, m, ct = self.model(base), c_name(t.name), ctype(base)
        names = [(f.name, ctype(f.type)) for f in model.fields] + [(SET_FIELD, "int64_t")] * model.tracked
        names += [(EXTRA_FIELD, ctype(EXTRAS))] * (model.extra == "allow")
        held = ", ".join(f".f_{name} = *({of} *)((char *)v->data + v->vt->o_{name})" for name, of in names)
        read = f"{ct} r; if (!{reader(base)}(node, &r, e, loc)) return false; *out = tt_box_{m}_as_{m}(r); return true;"
        shown = f"{ct} held = {{{held}}}; {writer(base)}(out, &held);"
        return codec(t, read, shown)

    def field_write(self, model: Model, f: ModelField | ComputedField, comma: str) -> str:
        alias, name = (put(f"{json.dumps(k, ensure_ascii=False)}:") for k in (f.shown_key, f.name))
        key = name if alias == name else f"if (tt_dump_flags & TT_DUMP_NAMES) {{ {name} }} else {{ {alias} }}"
        if isinstance(f, ComputedField):
            value = f"{ctype(f.type)} got = {self.computed[model.name, f.name]}(v); if (tt_unwinding) return;"
            text = f"{{ {comma} {key} {value} {writer(f.type)}(out, &got); {dropped(f.type, '&got')} }}"
        else:
            text = f"{comma} {key} {self.field_value(model, f)}"
        tests = self.left_out(model, f)
        return f"if (!({' || '.join(tests)})) {{ {text} }}" if tests else text

    def serialized(self, s: Serialization) -> str:
        call = f"{ctype(s.type)} got = {c_function(s.func)}(v); if (tt_unwinding) return; {writer(s.type)}(out, &got);"
        return f"{{ {call} {dropped(s.type, '&got')} }}"

    def written(self, s: Serialization | None, plain: str) -> str:
        if s is None:
            return plain
        return (
            f"if (tt_dump_flags & TT_DUMP_PYTHON) {{ {plain} }} else {self.serialized(s)}"
            if s.json_only
            else self.serialized(s)
        )

    def field_value(self, model: Model, f: ModelField) -> str:
        plain = f"{writer(f.type)}(out, &v->f_{f.name});"
        return self.written(f.serializer, moded(f.type, "tt_bytes_ser", model.ser_json_bytes, plain))

    def left_out(self, model: Model, f: ModelField | ComputedField) -> list[str]:
        if isinstance(f, ComputedField):
            return ["(tt_dump_flags & TT_DUMP_NO_COMPUTED)"]
        value, tests = f"v->f_{f.name}", []
        if isinstance(f.type, OptT):
            tests.append(f"((tt_dump_flags & TT_DUMP_PRESENT) && !{value}.has)")
        if model.tracked:
            index = model.fields.index(f)
            tests.append(f"((tt_dump_flags & TT_DUMP_GIVEN) && !(v->f_{SET_FIELD} >> {index} & 1))")
        if self.drops_defaults and not f.required and f.serializer is None:
            tests.append(f"((tt_dump_flags & TT_DUMP_CHANGED) && {self.same_as_default(model, f)}(v))")
        return tests

    def same_as_default(self, model: Model, f: ModelField) -> str:
        t = ClassT(model.name)
        name, ct = f"tt_json_default_{mangle(t)}_{f.name}", ctype(f.type)
        write = f"{writer(f.type)}(&a, &v->f_{f.name}); {writer(f.type)}(&b, &d);"
        compare = "bool same = a.len == b.len && memcmp(a.ptr, b.ptr, a.len) == 0;"
        self.defs.append(
            f"static bool {name}({ctype(t)} *v) {{ tt_text a = {{0}}, b = {{0}}; "
            f"{ct} d = {self.default_value(model, f)}; {write} {compare} "
            f"tt_free(a.ptr); tt_free(b.ptr); {dropped(f.type, '&d')} return same; }}"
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
        if (
            not self.specs
            and not kept
            and not any(isinstance(f, ModelField) and self.left_out(model, f) for f in shown)
        ):
            parts = [self.field_write(model, f, COMMA if i else "") for i, f in enumerate(f for f in shown if f)]
            return f"tt_json_in_model++; {OPEN} {' '.join(parts)} {CLOSE} tt_json_in_model--;"
        comma = f"if (!first) {COMMA} first = false;"
        if kept and self.specs:
            raise self.fail("`include` and `exclude` cannot pick among the extra keys that a model allows")
        parts = [
            self.extra_write(comma) if f is None else self.picked(self.field_write(model, f, comma), f) for f in shown
        ]
        body = self.entered(" ".join(parts))
        return f"tt_json_in_model++; {OPEN} bool first = true; {body} {CLOSE} tt_json_in_model--;"

    def picked(self, part: str, f: ModelField | ComputedField) -> str:
        if not self.specs:
            return part
        name, n = c_string(f.name)
        return f"if (tt_dump_step({name}, {n})) {{ {part} }} tt_dump_inc = inc1; tt_dump_exc = exc1;"

    def entered(self, parts: str) -> str:
        if not self.specs:
            return parts
        enter = "const tt_dump_node *inc0 = tt_dump_inc, *exc0 = tt_dump_exc; tt_dump_enter();"
        keep = "const tt_dump_node *inc1 = tt_dump_inc, *exc1 = tt_dump_exc; (void)inc1; (void)exc1;"
        return f"{enter} {keep} {parts} tt_dump_inc = inc0; tt_dump_exc = exc0;"

    def extra_write(self, comma: str) -> str:
        return (
            f"{{ tt_text xt = {{0}}; {writer(EXTRAS)}(&xt, &v->f_{EXTRA_FIELD}); "
            f"if (xt.len > 2) {{ {comma} tt_text_put(out, xt.ptr + 1, xt.len - 2); }} tt_free(xt.ptr); }}"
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
        read = f"if (!{reader(t)}(node, out, e, loc)) return false; if ({name}(out, node, e, loc)) return true;"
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
            f"*out = {member_choice(i, ctype(t))}; return true; }}"
        )

    def tagged_body(self, t: UnionT, c: Constraints) -> str:
        key = c.discriminator or ""
        tags = sorted(enumerate(self.tag_names(t, key)), key=lambda pair: c.rank(t.members[pair[0]]))
        quoted, n = c_string(key)
        expected = c_string(", ".join(f"'{name}'" for _, names in tags for name in names))[0]
        branches = " ".join(self.tagged_branch(t, i, name) for i, names in tags for name in names)
        return (
            "if (node->kind != TT_JSON_OBJECT) "
            "return tt_fail(e, loc, node, e->json_mode ? TT_ET_DICT : TT_ET_MODEL_ATTRIBUTES); "
            f"tt_json *tag = tt_json_get(node, {quoted}, {n}); "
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

    def decimal_code(self, c: Constraints) -> str:
        parts = [f".{k} = {decimal_bound(v)}" for k, v in limits(c)]
        parts += [
            f".{k} = {-1 if v is None else v}" for k, v in (("digits", c.max_digits), ("places", c.decimal_places))
        ]
        return f"static const tt_dec_cons k = {{{', '.join(parts)}}}; return tt_dec_check(&k, v, node, e, loc);"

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
        used = {n for n in (*NUMERIC, *DIGITS, *LENGTHS, "pattern") if getattr(c, n) is not None}
        allowed = ALLOWED.get(t) or (LENGTHS if type(t) in SIZES else ())
        stray = used - set(allowed)
        if stray:
            raise self.fail(f"`{min(stray)}` does not apply to {show(t)}")
        if t == DECIMAL:
            return self.decimal_code(c)
        decl = self.cons_literal(c, t == FLOAT)
        if t in (INT, FLOAT):
            numbers = ("true", "*v", "0") if t == INT else ("false", "0", "*v")
            return f"{decl} return tt_v_check_number(&c, {', '.join(numbers)}, node, e, loc);"
        if t == STR:
            return f"{decl} return tt_v_check_str(&c, v, node, e, loc);"
        count, what = SIZES[type(t)]
        return f'{decl} return tt_v_check_items(&c, {count}, "{what}", node, e, loc);'


def loads(t: Type, title: str) -> str:
    m, ct, shown = mangle(t), ctype(t), c_string(title)[0]
    return (
        f"static {ct} tt_model_loads_{m}(tt_str *text, int line) {{ {ct} r = {{0}}; tt_json_doc doc = {{0}}; "
        "tt_errors e = {0}; e.json_mode = true; "
        "if (!tt_json_parse(text, &doc)) tt_errors_json_invalid(&e, &doc, NULL); "
        f"else {reader(t)}(doc.root, &r, &e, NULL); if (!tt_unwinding && e.count) tt_model_fail(&e, {shown}, line); "
        "tt_errors_drop(&e); tt_json_free(&doc); return r; }"
    )


def json_prelude() -> list[str]:
    defines = [
        f"#define TT_JSON_PY313 {int(sys.version_info >= (3, 13))}",
        f'#define TT_PYDANTIC "{pydantic_version()}"',
    ]
    return ["\n".join(defines), header(JSON), header(REGEX), header(VALIDATE)]


def json_functions(types: Iterable[Type], models: Mapping[str, Model], options: Options | None = None) -> list[str]:
    options = options or Options()
    codec = Codec(models, options)
    for t in types:
        codec.add(t)
    for t, c in options.constrained:
        codec.require(t, c)
    codec.defs += [codec.subset(name, t, names) for name, t, names in options.subsets]
    defs = list(dict.fromkeys(codec.defs))
    preludes = [header(name) for name in codec.preludes]
    return [*([unicode_definition()] if codec.uses_unicode else []), *preludes, *map(prototype, defs), *defs]
