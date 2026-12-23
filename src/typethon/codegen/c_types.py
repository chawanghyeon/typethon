import re
import sys
from collections.abc import Callable
from dataclasses import dataclass

from typethon.codegen.headers import instantiate
from typethon.middle.program import LAMBDA, LOCALS, SUPER, Func, Program
from typethon.middle.special import method_of, reaches_itself, runs_user_code
from typethon.middle.types import (
    BOOL,
    BYTES,
    COMPOUND,
    DECIMAL,
    EXCEPTION,
    EXCEPTIONS,
    FLOAT,
    FUTURES,
    INT,
    STR,
    TEXTS,
    UUID,
    AsyncIterT,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DictT,
    DynT,
    EnumT,
    Fields,
    FnT,
    FrozenSetT,
    IterT,
    ListT,
    NamedT,
    OptT,
    Prim,
    SetT,
    TaskT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    ancestors,
    components,
    dict_fields,
    embedded,
    hashable,
    holds_views,
    is_copy,
    number_pairs,
    ordered,
    plain,
    printable,
    searchable,
    temporal,
    variant_fields,
    without_none,
)
from typethon.mir.body import (
    Body,
    LocalDecl,
)

C_PRIMS = {INT: "int64_t", FLOAT: "double", BOOL: "bool"}
IDENTIFIER = re.compile(r"\b[A-Za-z_]\w*")


EMPTY_SEPARATOR = 'if (sep && sep->len == 0) { tt_raise(TT_VALUE_ERROR, "empty separator", line); return r; } '
STR_LIST_DEFS = [
    "static tt_L_str tt_str_split(tt_str *s, tt_str *sep, int64_t limit, int line) { tt_L_str r = {0}; "
    f"{EMPTY_SEPARATOR}r = tt_new_L_str(0); int64_t i = 0; if (limit < 0) limit = INT64_MAX; "
    "if (!sep) { tt_str w; while (limit-- != 0 && tt_str_split_next(s, &i, &w)) tt_push_L_str(&r, w); "
    "i = tt_skip(s, i, true); if (i < s->len) tt_push_L_str(&r, tt_str_new(s->ptr + i, s->len - i)); return r; } "
    "tt_needle nd = tt_needle_of(sep); "
    "for (int64_t k; limit-- != 0 && (k = tt_needle_find(&nd, s, i)) >= 0; i = k + sep->len) "
    "tt_push_L_str(&r, tt_str_new(s->ptr + i, k - i)); "
    "tt_push_L_str(&r, tt_str_new(s->ptr + i, s->len - i)); return r; }",
    "static tt_L_str tt_str_rsplit(tt_str *s, tt_str *sep, int64_t limit, int line) { tt_L_str r = {0}; "
    f"{EMPTY_SEPARATOR}r = tt_new_L_str(0); int64_t n = s->len, e = n; if (limit < 0) limit = INT64_MAX; "
    "if (!sep) { while (limit-- != 0 && (e = tt_skip_back(s, e, true)) > 0) { int64_t b = tt_skip_back(s, e, false); "
    "tt_push_L_str(&r, tt_str_new(s->ptr + b, e - b)); e = b; } e = tt_skip_back(s, e, true); "
    "if (e > 0) tt_push_L_str(&r, tt_str_new(s->ptr, e)); } else { "
    "tt_str rs = tt_reversed_bytes(s), rp = tt_reversed_bytes(sep); tt_needle nd = tt_needle_of(&rp); int64_t i = 0; "
    "for (int64_t k; limit-- != 0 && (k = tt_needle_find(&nd, &rs, i)) >= 0; i = k + sep->len) "
    "tt_push_L_str(&r, tt_str_new(s->ptr + n - k, k - i)); "
    "tt_push_L_str(&r, tt_str_new(s->ptr, n - i)); tt_free(rs.ptr); tt_free(rp.ptr); } "
    "tt_reverse_L_str(&r); return r; }",
    "static tt_L_str tt_str_splitlines(tt_str *s, bool keep) { "
    "tt_L_str r = tt_new_L_str(0); int64_t start = 0, b = 0, w; "
    "while (b < s->len) { uint32_t c = tt_char_at(s, b, &w); b += w; if (!tt_line_break(c)) continue; "
    "int64_t end = b - w; if (c == '\\r' && b < s->len && s->ptr[b] == '\\n') b++; "
    "tt_push_L_str(&r, tt_str_new(s->ptr + start, (keep ? b : end) - start)); start = b; } "
    "if (start < s->len) tt_push_L_str(&r, tt_str_new(s->ptr + start, s->len - start)); return r; }",
]
BYTES_LIST_DEFS = [
    f"static tt_L_bytes tt_bytes_{name}(tt_bytes *s, tt_bytes *sep, int64_t limit, int line) {{ "
    f"tt_bytes_parts p = tt_bytes_{name}_parts(s, sep, limit, line); return (tt_L_bytes){{p.data, p.len, p.cap}}; }}"
    for name in ("split", "rsplit")
] + [
    "static tt_L_bytes tt_bytes_splitlines(tt_bytes *s, bool keep) { "
    "tt_bytes_parts p = tt_bytes_lines_parts(s, keep); return (tt_L_bytes){p.data, p.len, p.cap}; }",
    "static tt_L_bytes tt_file_readlines_bytes(tt_file *f, int line) { tt_L_bytes r = tt_new_L_bytes(0); "
    "for (;;) { tt_bytes b = tt_file_readline(f, line); "
    "if (tt_unwinding) { tt_drop_L_bytes(&r); return (tt_L_bytes){0}; } "
    "if (b.len == 0) { tt_drop_bytes(&b); return r; } tt_push_L_bytes(&r, b); } }",
]
FILE_LIST_DEFS = [
    "static tt_L_str tt_file_readlines(tt_file *f, int line) { tt_L_str r = tt_new_L_str(0); "
    "for (;;) { tt_str s = tt_file_readline(f, line); "
    "if (tt_unwinding) { tt_drop_L_str(&r); return (tt_L_str){0}; } "
    "if (s.len == 0) { tt_drop_str(&s); return r; } tt_push_L_str(&r, s); } }",
]
PARTED = {TupleT((t, t, t)): t for t in (STR, BYTES)}


def partition_functions(ct: str, text: str) -> list[str]:
    new = f"{text}_new"
    empty, whole = f'{new}("", 0)', f"{new}(s->ptr, s->len)"
    return [
        f"static {ct} {text}_{name}({text} *s, {text} *sep, int line) {{ {ct} r = {{0}}; {EMPTY_SEPARATOR}"
        f"int64_t k = {find}; if (k < 0) return ({ct}){{{missing}}}; "
        f"return ({ct}){{{new}(s->ptr, k), {new}(sep->ptr, sep->len), "
        f"{new}(s->ptr + k + sep->len, s->len - k - sep->len)}}; }}"
        for name, find, missing in (
            ("partition", "tt_str_find_from(s, sep, 0)", f"{whole}, {empty}, {empty}"),
            ("rpartition", "tt_str_rfind(s, sep)", f"{empty}, {empty}, {whole}"),
        )
    ]


PREFIXES: dict[type, str] = {ListT: "L_", VarTupleT: "Q_", SetT: "S_", FrozenSetT: "Z_", OptT: "O_"}
NAMED: dict[type, str] = {ClassT: "C_", DynT: "V_", EnumT: "E_", NamedT: "N_"}


COMPOSED: dict[type, str] = {TupleT: "T", UnionT: "U", FnT: "F", BoxFnT: "H"}


def mangle(t: Type) -> str:
    if isinstance(t, ListT | SetT | OptT):
        inner = components(t)[0]
        return PREFIXES[type(t)] + (f"Task_{mangle(inner.result)}" if isinstance(inner, TaskT) else mangle(inner))
    if isinstance(t, DictT):
        return f"D_{mangle(t.key)}_{mangle(t.value)}"
    if isinstance(t, ClassT | DynT | EnumT | NamedT):
        return NAMED[type(t)] + c_name(t.name)
    if isinstance(t, TupleT | UnionT | FnT | BoxFnT):
        parts = [*t.params, t.ret] if isinstance(t, FnT) else components(t) if isinstance(t, BoxFnT) else embedded(t)
        return COMPOSED[type(t)] + "".join(f"{len(m)}{m}" for m in map(mangle, parts))
    if isinstance(t, IterT | ClosureT):
        prefix = "Y" if isinstance(t, AsyncIterT) else "G" if isinstance(t, IterT) else "C"
        return prefix + c_function(t.func)[2:]
    return future_name(t) if isinstance(t, CoroT | TaskT) else t.name


def future_name(t: CoroT | TaskT) -> str:
    if isinstance(t, TaskT):
        return "Task"
    return FUTURES[t.func] if t.builtin else ("B" if t.boxed else "A") + c_function(t.func)[2:]


def spelled(text: str) -> str:
    return "".join(c if c.isalnum() else f"_{ord(c):x}" for c in text)


def c_name(name: str) -> str:
    head, _, args = name.partition("[")
    return f"{len(head)}{head}_{spelled(args)}" if args else name


def c_function(name: str) -> str:
    if "(" in name and LOCALS not in name:
        head, _, args = name.partition("(")
        owner, _, method = head.rpartition(".")
        head = f"{len(c_name(owner))}{c_name(owner)}_{method}" if owner else head
        return f"tt_g{len(head)}_{head}_{spelled(args)}"
    if LOCALS in name:
        head, *inner = name.split(LOCALS)
        parts = [f"_0{p.removeprefix(LAMBDA)[1:]}" if p.startswith(LAMBDA) else f"_{len(p)}{p}" for p in inner]
        return "tt_l" + c_function(head)[2:] + "".join(parts)
    owner, _, method = name.rpartition(".")
    owner = c_name(owner)
    method, _, base = method.partition(SUPER)
    if base:
        return f"tt_s{len(owner)}_{owner}{len(base)}_{base}_{method}"
    return f"tt_m{len(owner)}_{owner}_{method}" if owner else f"tt_fn_{name}"


def zero(t: Type) -> str:
    return "tt_no_str()" if t in TEXTS else f"({ctype(t)}){{0}}"


def ctype(t: Type) -> str:
    if isinstance(t, EnumT):
        return "int64_t"
    if isinstance(t, VarTupleT):
        return ctype(ListT(t.elem))
    if isinstance(t, FrozenSetT):
        return ctype(SetT(t.elem))
    return C_PRIMS.get(t) or "tt_" + mangle(t)


def drop(t: Type, ptr: str) -> str:
    return f"tt_drop_{mangle(t)}({ptr});"


def shallow_drop(t: Type, ptr: str) -> str:
    if isinstance(t, DictT) and holds_views(t):
        return f"tt_drop_lent_{mangle(t)}({ptr});"
    if type(t) is ListT and holds_views(t):
        return f"tt_free(({ptr})->data);"
    if type(t) is TupleT and holds_views(t):
        return " ".join(shallow_drop(e, f"&({ptr})->f{i}") for i, e in enumerate(t.elems) if not is_copy(e))
    return drop(t, ptr)


def str_item(t: Type, ptr: str) -> str:
    if t == STR:
        return f"tt_print_str({ptr});"
    if temporal(t):
        return f"tt_print_{mangle(t)}({ptr});"
    if isinstance(t, OptT | UnionT | ClassT | DynT):
        return f"tt_print_{mangle(t)}({ptr});"
    if isinstance(t, EnumT):
        return f"tt_print_{mangle(t)}(*{ptr});"
    if t in (DECIMAL, UUID):
        return f"tt_print_{mangle(t)}({'*' if t == UUID else ''}{ptr});"
    return f"tt_print_exception({ptr});" if t == EXCEPTION else repr_item(t, ptr)


def repr_item(t: Type, ptr: str) -> str:
    if isinstance(t, COMPOUND):
        return f"tt_repr_{mangle(t)}({ptr});"
    if t in (STR, BYTES):
        return f"tt_repr_{'str' if t == STR else 'bytes'}({ptr});"
    if isinstance(t, BoxFnT):
        return 'tt_out_text("<function>");'
    if isinstance(t, EnumT):
        return f"tt_repr_{mangle(t)}(*{ptr});"
    if t in (DECIMAL, UUID, EXCEPTION):
        return f"tt_repr_{mangle(t)}({ptr});"
    assert isinstance(t, Prim)
    return f"tt_print_{t.name}(*{ptr});"


def captured(shown: str) -> str:
    return f"tt_text text = {{0}}; tt_text *was = tt_capture(&text); {shown} tt_capture(was);"


def raise_shown(error: str, shown: str, after: str) -> str:
    return f"{captured(shown)} tt_raise_text({error}, &text, text.len, line); {after}"


def shown_functions(t: Type) -> list[str]:
    arg, ptr = passed(t, "p")
    return [
        f"static tt_str tt_{name}_of_{mangle(t)}({arg}) {{ {captured(item(t, ptr))} return tt_text_str(&text); }}"
        for name, item in (("str", str_item), ("repr", repr_item))
    ]


def not_in_list(t: Type, ptr: str) -> str:
    if sys.version_info >= (3, 14):
        return 'tt_raise(TT_VALUE_ERROR, "list.index(x): x not in list", line);'
    return raise_shown("TT_VALUE_ERROR", f'{repr_item(t, ptr)} tt_out_text(" is not in list");', "")


EMPTY = "arg is an empty sequence" if sys.version_info < (3, 12) else "iterable argument is empty"


COMPENSATE = (
    "double t = s + x; if (fabs(s) >= fabs(x)) c += (s - t) + x; else c += (x - t) + s; s = t;"
    if sys.version_info >= (3, 12)
    else "s += x;"
)
FOLD_DEFS = [
    "static void tt_isum_add(int64_t *s, int64_t x, int line) { "
    "if (__builtin_add_overflow(*s, x, s)) tt_too_big(line); }",
    f"static void tt_fsum_add(double *ps, double *pc, double x) {{ double s = *ps, c = *pc; {COMPENSATE} "
    "*ps = s; *pc = c; }",
    "static double tt_fsum_end(double s, double c) { return c != 0.0 && isfinite(c) ? s + c : s; }",
]


LIST_ENDS = {"open": "tt_out_char('[');", "close": "tt_out_char(']');"}
TUPLE_ENDS = {"open": "tt_out_char('(');", "close": 'tt_out_text(l->len == 1 ? ",)" : ")");'}


def list_names(t: ListT) -> tuple[str, str, str]:
    return mangle(t), ctype(t), ctype(t.elem)


def list_values(t: ListT) -> dict[str, str]:
    m, ct, e = list_names(t)
    em, copied = mangle(t.elem), is_copy(t.elem)
    key, item = passed(t.elem, "v")
    if copied:
        copy_items = f"if (l->len) memcpy(r.data, l->data, sizeof({e}) * (size_t)l->len);"
    else:
        copy_items = f"for (int64_t i = 0; i < l->len; i++) r.data[i] = tt_copy_{em}(&l->data[i]);"
    return {
        "m": m,
        "ct": ct,
        "e": e,
        "em": em,
        "key": key,
        "item": item,
        "copy_items": copy_items,
        "drop_items": "" if copied else f"for (int64_t i = l->len; i-- > 0;) {drop(t.elem, '&l->data[i]')}",
        "drop_at": "" if copied else drop(t.elem, "&l->data[p]"),
        "item_copy": duplicate(t.elem, "l->data[i]"),
        "copy_from": duplicate(t.elem, "r->data[i]"),
        "drop_v": "" if copied else drop(t.elem, "&v"),
        "drop_x": "(void)x;" if copied else drop(t.elem, "&x"),
        "drop_default": "" if copied else drop(t.elem, "&dflt"),
        "best": "l->data[best]" if copied else f"tt_copy_{em}(&l->data[best])",
        "zero": zero(t.elem),
        "empty": EMPTY,
    }


def reduce_sections(t: ListT) -> list[str]:
    sections = {
        INT: ["sum int", "weights"],
        FLOAT: ["sum float", "weights"],
        BOOL: ["any all"],
        DECIMAL: ["sum dec"],
    }.get(t.elem, [])
    return sections + (["extremes"] if t.elem in (INT, FLOAT, STR, DECIMAL) else [])


def list_functions(t: ListT, equal: frozenset[str] = frozenset(), lesser: frozenset[str] = frozenset()) -> list[str]:
    values = list_values(t)
    found = searchable(t.elem) or (isinstance(t.elem, ClassT | DynT) and t.elem.name in equal)
    sections = ["list", "random"] + (["search"] if found else []) + reduce_sections(t)
    if t.elem in (INT, FLOAT):
        sections.append("mixed")
        values |= {"other": "double", "cmp": "tt_cmp_if"} if t.elem == INT else {"other": "int64_t", "cmp": "tt_cmp_fi"}
    if found:
        values["not_in_list"] = not_in_list(t.elem, values["item"])
    if printable(t):
        sections.append("repr")
        values["repr_item"] = repr_item(t.elem, "&l->data[i]")
        values |= TUPLE_ENDS if isinstance(t, VarTupleT) else LIST_ENDS
    defs = [d for section in sections for d in instantiate("objects/list.h", section, values)]
    keys = key_functions(t) if isinstance(t, VarTupleT) and hashable(t) else []
    texts = {ListT(STR): [*STR_LIST_DEFS, *FILE_LIST_DEFS], ListT(BYTES): BYTES_LIST_DEFS}
    return defs + keys + order_by_functions(t, lesser) + texts.get(t, [])


def prototype(definition: str) -> str:
    return definition[: definition.index(") {") + 1] + ";"


def defined_name(definition: str) -> str:
    return definition[: definition.index("(")].split()[-1].lstrip("*")


def used_definitions(definitions: list[str], roots: list[str]) -> list[str]:
    named = {defined_name(d): d for d in definitions}
    kept: set[str] = set()
    pending = list(roots)
    while pending:
        for name in IDENTIFIER.findall(pending.pop()):
            if name in named and name not in kept:
                kept.add(name)
                pending.append(named[name])
    return [d for d in definitions if defined_name(d) in kept]


def members(t: Type, fields: Fields) -> list[tuple[Type, str]]:
    if isinstance(t, TupleT):
        return [(e, f"f{i}") for i, e in enumerate(t.elems)]
    assert isinstance(t, ClassT)
    return [(ft, f"f_{fn}") for fn, ft in fields[t.name].items()]


def unequal(t: Type, a: str, b: str) -> str:
    return f"if (!tt_eq_{mangle(t)}(&{a}, &{b})) return false;"


def numbers_equal(a: Type, b: Type, x: str, y: str) -> str:
    if a == DECIMAL:
        return f"tt_dec_eq_{'float' if b == FLOAT else 'int'}(&{x}, {y})"
    if a == FLOAT and b != DECIMAL:
        return f"tt_cmp_if({y}, {x}) == 0"
    if b in (DECIMAL, FLOAT):
        return numbers_equal(b, a, y, x)
    return f"{x} == {y}"


def crossed_numbers(t: UnionT, i: int, j: int) -> str:
    equal = numbers_equal(plain(t.members[i]), plain(t.members[j]), f"a->m{i}", f"b->m{j}")
    return f"if (a->tag == {i} && b->tag == {j}) return {equal};"


def equality_body(t: Type, fields: Fields) -> str:
    if isinstance(t, ListT):
        each = unequal(t.elem, "a->data[i]", "b->data[i]")
        return f"if (a->len != b->len) return false; for (int64_t i = 0; i < a->len; i++) {each}"
    if isinstance(t, OptT):
        m = mangle(t)
        each = unequal(t.inner, f"(*tt_val_{m}(a))", f"(*tt_val_{m}(b))")
        return f"if (a->has != b->has) return false; if (!a->has) return true; {each}"
    if isinstance(t, UnionT):
        each = variants(t, lambda e, name: unequal(e, f"a->{name}", f"b->{name}"), "a->tag")
        crossed = " ".join(crossed_numbers(t, i, j) for i, j in number_pairs(t))
        return f"if (a->tag != b->tag) {{ {crossed} return false; }} {each}"
    if isinstance(t, DictT):
        return (
            "if (a->used != b->used) return false; for (int64_t i = 0; i < a->keys.len; i++) "
            f"if ({live_entry('&a->gone', 'i')}) "
            f"{{ int64_t e = tt_find_{mangle(t)}(b, &a->keys.data[i]); if (e < 0) return false; "
            f"{unequal(t.value, 'a->vals.data[i]', 'b->vals.data[e]')} }}"
        )
    if isinstance(t, SetT):
        key = "a->keys.data[i]" if is_copy(t.elem) else "&a->keys.data[i]"
        return (
            "if (a->used != b->used) return false; for (int64_t i = 0; i < a->keys.len; i++) "
            f"if (a->live[i] == 1 && !tt_has_{mangle(t)}(b, {key})) return false;"
        )
    return " ".join(unequal(e, f"a->{name}", f"b->{name}") for e, name in members(t, fields))


def user_compare(prog: Program, name: str, method: str) -> str | None:
    f = method_of(prog.funcs, name, method)
    if f is None:
        return None
    other = f.params[1].type
    if not isinstance(other, DynT):
        return f"if (tt_unwinding) return false; return {c_function(f.name)}(a, b);"
    v = c_name(other.name)
    view = f"tt_V_{v} w = {{(const tt_vt_{v} *)&tt_vi_{c_name(name)}, b}};"
    return f"if (tt_unwinding) return false; {view} return {c_function(f.name)}(a, &w);"


def user_equality(prog: Program) -> dict[str, str]:
    return without_none({name: user_compare(prog, name, "__eq__") for name in prog.classes})


def class_equality(prog: Program) -> dict[str, str]:
    deep = [name for name in prog.classes if reaches_itself(prog.classes, name)]
    bodies = {name: equality_body(ClassT(name), prog.compared()) for name in deep}
    guarded = {name: f"if (tt_too_deep()) return false; {body} return true;" for name, body in bodies.items()}
    return guarded | user_equality(prog)


def equality_functions(t: Type, fields: Fields, given: dict[str, str]) -> list[str]:
    if temporal(t):
        return []
    m, ct = mangle(t), ctype(t)
    head = f"static bool tt_eq_{m}({ct} *a, {ct} *b)"
    if isinstance(t, ClassT) and t.name in given:
        return [f"{head} {{ {given[t.name]} }}"]
    return [f"{head} {{ (void)a; (void)b; {equality_body(t, fields)} return true; }}"]


def nan_test(t: Type, ptr: str) -> str | None:
    if t == FLOAT:
        return f"isnan(*{ptr})"
    if isinstance(t, TupleT):
        tests = [nan_test(e, f"&({ptr})->{name}") for e, name in members(t, {})]
        found = [x for x in tests if x is not None]
        return " || ".join(found) if found else None
    if isinstance(t, ListT) and nan_test(t.elem, "x") is not None:
        return f"tt_nan_{mangle(t)}({ptr})"
    return None


def sort_body(t: ListT, check: str) -> str:
    m, ct, _ = list_names(t)
    return f"static void tt_sort_{m}({ct} *l, bool desc, int line) {{ {check}tt_order_{m}(l, NULL, desc, line); }}"


def less_than(t: Type, a: str, b: str) -> str:
    if t in (INT, FLOAT, BOOL):
        return f"{a} < {b}"
    if t in TEXTS:
        return f"tt_str_cmp(&{a}, &{b}) < 0"
    if isinstance(t, ClassT):
        return f"tt_lt_{mangle(t)}(&{a}, &{b})"
    return f"tt_cmp_{mangle(t)}(&{a}, &{b}, TT_LT)"


def order_by_functions(t: ListT, lesser: frozenset[str]) -> list[str]:
    if not (ordered(t.elem) or (isinstance(t.elem, ClassT) and t.elem.name in lesser)):
        return []
    m, ct, e = list_names(t)
    nan = nan_test(t.elem, "&k->data[i]")
    found = (
        []
        if nan is None
        else [
            f"static bool tt_nan_{m}({ct} *k) {{ for (int64_t i = 0; i < k->len; i++) if ({nan}) return true; "
            "return false; }"
        ]
    )

    def check(items: str, failed: str) -> str:
        if nan is None:
            return ""
        return (
            f'if (tt_nan_{m}({items})) {{ tt_raise(TT_VALUE_ERROR, "a sort key is nan, which has no order", line); '
            f"return{failed}; }} "
        )

    def best(name: str, better: str) -> str:
        return (
            f"static int64_t tt_{name}_at_{m}({ct} *k, int line) {{ if (k->len == 0) {{ "
            f'tt_raise(TT_VALUE_ERROR, "{name}() {EMPTY}", line); return -1; }} '
            f"int64_t b = 0; for (int64_t i = 1; i < k->len; i++) if ({better}) b = i; return b; }}"
        )

    def before(a: str, b: str) -> str:
        return f"(desc ? {less_than(t.elem, b, a)} : {less_than(t.elem, a, b)})"

    move = "if (p) {0}; "
    return [
        *found,
        f"static void tt_order_{m}({ct} *k, int64_t *p, bool desc, int line) {{ int64_t n = k->len; "
        "for (int64_t lo = 0; lo < n; lo += 24) { int64_t hi = lo + 24 < n ? lo + 24 : n; "
        f"for (int64_t i = lo + 1; i < hi; i++) {{ {e} x = k->data[i]; int64_t xi = p ? p[i] : 0, j = i; "
        f"while (j > lo && {before('x', 'k->data[j - 1]')}) {{ k->data[j] = k->data[j - 1]; "
        + move.format("p[j] = p[j - 1]")
        + "j--; } k->data[j] = x; "
        + move.format("p[j] = xi")
        + "} } "
        f"{e} *te = tt_alloc((size_t)tt_size(0, n + 1, sizeof({e}))); "
        "int64_t *tp = p ? tt_alloc((size_t)tt_size(0, n + 1, sizeof(int64_t))) : NULL; "
        "for (int64_t w = 24; w < n; w *= 2) for (int64_t lo = 0; lo + w < n; lo += 2 * w) { "
        "int64_t mid = lo + w, hi = lo + 2 * w < n ? lo + 2 * w : n, i = lo, j = mid, o = lo; "
        f"while (i < mid && j < hi) {{ int64_t s = {before('k->data[j]', 'k->data[i]')} ? j++ : i++; "
        "te[o] = k->data[s]; " + move.format("tp[o] = p[s]") + "o++; } "
        "while (i < mid) { te[o] = k->data[i]; " + move.format("tp[o] = p[i]") + "o++; i++; } "
        "while (j < hi) { te[o] = k->data[j]; " + move.format("tp[o] = p[j]") + "o++; j++; } "
        f"memcpy(&k->data[lo], &te[lo], sizeof({e}) * (size_t)(hi - lo)); "
        + move.format("memcpy(&p[lo], &tp[lo], sizeof(int64_t) * (size_t)(hi - lo))")
        + "} tt_free(te); tt_free(tp); }",
        sort_body(t, check("l", "")),
        f"static int64_t *tt_rank_{m}({ct} *k, bool desc, int line) {{ {check('k', ' NULL')}"
        "int64_t *p = tt_alloc((size_t)tt_size(0, k->len + 1, sizeof(int64_t))); "
        f"for (int64_t i = 0; i < k->len; i++) p[i] = i; tt_order_{m}(k, p, desc, line); return p; }}",
        best("max", less_than(t.elem, "k->data[b]", "k->data[i]")),
        best("min", less_than(t.elem, "k->data[i]", "k->data[b]")),
        f"static {ct} tt_sorted_{m}({ct} *c, bool desc, int line) {{ {ct} l = tt_copy_{m}(c); "
        f"tt_sort_{m}(&l, desc, line); return l; }}",
    ]


def order_functions(t: ListT | TupleT) -> list[str]:
    if not ordered(t) or temporal(t):
        return []
    if isinstance(t, ListT):
        pairs = [(t.elem, "a->data[i]", "b->data[i]")]
        head = "for (int64_t i = 0; i < a->len && i < b->len; i++) "
        tail = "tt_order(tt_sign(a->len, b->len), op)"
    else:
        pairs = [(e, f"a->{name}", f"b->{name}") for e, name in members(t, {})]
        head = ""
        tail = "tt_order(0, op)"
    cmp = head + " ".join(
        f"if (!tt_eq_{mangle(e)}(&{x}, &{y})) return tt_cmp_{mangle(e)}(&{x}, &{y}, op);" for e, x, y in pairs
    )
    return [f"{compare_head(t)} {{ {cmp} return {tail}; }}"]


def compare_head(t: Type) -> str:
    return f"static bool tt_cmp_{mangle(t)}({ctype(t)} *a, {ctype(t)} *b, tt_op op)"


def contained(t: Type) -> list[Type]:
    if isinstance(t, DictT):
        return list(dict_fields(t).values())
    return [ListT(t.elem)] if isinstance(t, SetT | VarTupleT) else components(t)


@dataclass
class Containers:
    lists: list[ListT]
    dicts: list[DictT]
    sets: list[SetT]
    opts: list[OptT]
    tuples: list[TupleT]
    unions: list[UnionT]
    fns: list[BoxFnT]


def collect_containers(prog: Program, bodies: list[Body]) -> Containers:
    seen: dict[Type, None] = {}

    def add(t: Type) -> None:
        if t in seen:
            return
        if isinstance(t, FrozenSetT):
            add(SetT(t.elem))
        for inner in contained(t):
            add(inner)
        seen[t] = None

    fields = [t for c in prog.classes.values() for t in c.fields.values()]
    crossing = [t for site in prog.web_sites for t in (site.type, site.model) if t is not None]
    for t in [*fields, *(decl.ty for body in bodies for decl in body.locals), *crossing]:
        add(t)
    return Containers(
        [t for t in seen if isinstance(t, ListT)],
        [t for t in seen if isinstance(t, DictT)],
        [t for t in seen if isinstance(t, SetT)],
        [t for t in seen if isinstance(t, OptT)],
        [t for t in seen if isinstance(t, TupleT)],
        [t for t in seen if isinstance(t, UnionT)],
        [t for t in seen if isinstance(t, BoxFnT)],
    )


def duplicate(t: Type, item: str) -> str:
    return item if is_copy(t) else f"tt_copy_{mangle(t)}(&{item})"


def live_entry(gone: str, i: str) -> str:
    return f"(!({gone})->len || !({gone})->data[{i}])"


def passed(t: Type, name: str) -> tuple[str, str]:
    return (f"{ctype(t)} {name}", f"&{name}") if is_copy(t) else (f"{ctype(t)} *{name}", name)


def hashed_apart(t: Type) -> bool:
    return isinstance(t, EnumT) or temporal(t) or t in (DECIMAL, UUID)


def scalar_hash(t: Type, value: str, out: str) -> str | None:
    if t == INT:
        return f"{out} = tt_pyhash_int({value});"
    if t == BOOL:
        return f"{out} = {value};"
    return f"{out} = tt_pyhash_{mangle(t)}(&{value});" if hashed_apart(t) else None


def python_hash(t: Type, value: str, out: str, depth: int = 0) -> str:
    plain = scalar_hash(t, value, out)
    if plain is not None:
        return plain
    if t in TEXTS:
        return f"{out} = (int64_t)tt_hash_{mangle(t)}(&{value});"
    if isinstance(t, UnionT):
        return variants(t, lambda e, name: python_hash(e, f"{value}.{name}", out, depth + 1), f"{value}.tag")
    acc, lane = f"acc{depth}", f"lane{depth}"

    def mixed(e: Type, item: str) -> str:
        return (
            f"{{ int64_t {lane}; {python_hash(e, item, lane, depth + 1)} "
            f"{acc} += (uint64_t){lane} * 14029467366897019727ULL; {acc} = ({acc} << 31) | ({acc} >> 33); "
            f"{acc} *= 11400714785074694791ULL; }}"
        )

    if isinstance(t, FrozenSetT):
        return frozenset_hash(value, out, depth)
    if isinstance(t, VarTupleT):
        i = f"i{depth}"
        lanes = f"for (int64_t {i} = 0; {i} < {value}.len; {i}++) {mixed(t.elem, f'{value}.data[{i}]')}"
        count = f"(uint64_t){value}.len"
    else:
        assert isinstance(t, TupleT)
        lanes = " ".join(mixed(e, f"{value}.f{i}") for i, e in enumerate(t.elems))
        count = f"{len(t.elems)}ULL"
    return (
        f"{{ uint64_t {acc} = 2870177450012600261ULL; {lanes} "
        f"{acc} += {count} ^ (2870177450012600261ULL ^ 3527539ULL); "
        f"{out} = {acc} == UINT64_MAX ? 1546275796 : (int64_t){acc}; }}"
    )


def frozenset_hash(value: str, out: str, depth: int) -> str:
    acc, j, x = f"acc{depth}", f"j{depth}", f"x{depth}"
    return (
        f"{{ uint64_t {acc} = 0; for (int64_t {j} = 0; {j} < {value}.keys.len; {j}++) if ({value}.live[{j}] == 1) "
        f"{{ uint64_t {x} = (uint64_t){value}.hashes[{j}]; "
        f"{acc} ^= (({x} ^ 89869747ULL) ^ ({x} << 16)) * 3644798167ULL; }} "
        f"{acc} ^= ((uint64_t){value}.used + 1) * 1927868237ULL; {acc} ^= ({acc} >> 11) ^ ({acc} >> 25); "
        f"{acc} = {acc} * 69069ULL + 907133923ULL; {out} = {acc} == UINT64_MAX ? 590923713 : (int64_t){acc}; }}"
    )


def key_error(t: TupleT | VarTupleT | FrozenSetT | UnionT, kptr: str) -> str:
    if isinstance(t, TupleT | VarTupleT | FrozenSetT):
        return raise_shown("TT_KEY_ERROR", repr_item(t, kptr), "tt_raised.key = TT_TUPLE_KEY;")
    k = f"(*{kptr})"

    def raised(e: Type, name: str) -> str:
        return f"tt_key_error_{mangle(e)}({'' if is_copy(e) else '&'}{k}.{name}, line);"

    return variants(t, raised, f"{k}.tag")


def key_functions(t: TupleT | VarTupleT | FrozenSetT | UnionT) -> list[str]:
    m, ct = mangle(t), ctype(t)
    karg, kptr = passed(t, "k")
    return [
        f"static uint64_t tt_hash_{m}({ct} *k) {{ int64_t h; {python_hash(t, '(*k)', 'h')} "
        "return tt_mix((uint64_t)h); }",
        f"static void tt_key_error_{m}({karg}, int line) {{ if (tt_unwinding) return; {key_error(t, kptr)} }}",
    ]


def owner_functions(t: Type, drops: str, copies: str) -> list[str]:
    m, ct = mangle(t), ctype(t)
    return [
        f"static void tt_drop_{m}({ct} *p) {{ {drops} }}",
        f"static {ct} tt_copy_{m}({ct} *p) {{ {ct} r = *p; {copies} return r; }}",
    ]


def shown_fields(name: str | None, fields: list[tuple[str, Type, str]], tail: str = "tt_out_char(')');") -> str:
    items = ' tt_out_text(", "); '.join(
        (f'tt_out_text("{label}="); ' if label else "") + repr_item(t, ptr) for label, t, ptr in fields
    )
    head = "tt_out_char('(');" if name is None else f'tt_out_text("{name}(");'
    return f"{head} {items} {tail}"


def tuple_repr(t: TupleT) -> str:
    if isinstance(t, NamedT):
        return shown_fields(
            t.name, [(n, e, f"&p->f{i}") for i, (n, e) in enumerate(zip(t.names, t.elems, strict=True))]
        )
    fields = [("", e, f"&p->f{i}") for i, e in enumerate(t.elems)]
    return shown_fields(None, fields, 'tt_out_text(",)");' if len(t.elems) == 1 else "tt_out_char(')');")


def tuple_functions(t: TupleT) -> list[str]:
    if temporal(t):
        return key_functions(t)
    m, ct = mangle(t), ctype(t)
    owned = [(i, e) for i, e in enumerate(t.elems) if not is_copy(e)]
    defs: list[str] = []
    if owned:
        drops = " ".join(drop(e, f"&p->f{i}") for i, e in reversed(owned))
        copies = " ".join(f"r.f{i} = tt_copy_{mangle(e)}(&p->f{i});" for i, e in owned)
        defs += owner_functions(t, drops, copies)
    if printable(t):
        defs.append(f"static void tt_repr_{m}({ct} *p) {{ {tuple_repr(t)} }}")
    if t in PARTED:
        defs += partition_functions(ct, ctype(PARTED[t]))
    return defs + (key_functions(t) if hashable(t) else [])


def is_boxed(t: Type, boxed: set[str]) -> bool:
    return isinstance(t, OptT) and isinstance(t.inner, ClassT) and t.inner.name in boxed


def struct_order(prog: Program, roots: list[Type]) -> list[Type]:
    order: list[Type] = []
    seen: set[Type] = set()
    boxed = prog.boxed()

    def visit(t: Type) -> None:
        t = SetT(t.elem) if isinstance(t, FrozenSetT) else t
        if not isinstance(t, ClassT | DictT | SetT | OptT | TupleT | UnionT) or t in seen:
            return
        seen.add(t)
        if isinstance(t, ClassT):
            deps = list(prog.classes[t.name].fields.values())
        else:
            deps = [] if is_boxed(t, boxed) else embedded(t)
        for dep in deps:
            visit(dep)
        order.append(t)

    for t in roots:
        visit(t)
    return order


def struct_def(prog: Program, t: Type) -> str:
    if isinstance(t, ClassT):
        fields = " ".join(f"{ctype(ft)} f_{fn};" for fn, ft in prog.classes[t.name].fields.items())
        return f"struct {ctype(t)} {{ {fields or 'char unused;'} }};"
    if isinstance(t, DictT):
        return (
            f"struct {ctype(t)} {{ {' '.join(f'{ctype(ft)} {name};' for name, ft in dict_fields(t).items())} "
            "int64_t *slots; int64_t nslots; int64_t used; int64_t spent; };"
        )
    if isinstance(t, SetT):
        return (
            f"struct {ctype(t)} {{ {ctype(ListT(t.elem))} keys; int64_t *hashes; uint8_t *live; "
            "int64_t fill, used, finger; };"
        )
    if isinstance(t, OptT):
        pointer = "*" if is_boxed(t, prog.boxed()) else ""
        return f"struct {ctype(t)} {{ bool has; {ctype(t.inner)} {pointer}val; }};"
    if isinstance(t, UnionT):
        fields = " ".join(f"{ctype(e)} {name};" for e, name in zip(t.members, variant_fields(t), strict=True))
        return f"struct {ctype(t)} {{ int64_t tag; union {{ {fields} }}; }};"
    assert isinstance(t, TupleT)
    fields = " ".join(f"{ctype(e)} f{i};" for i, e in enumerate(t.elems))
    return f"struct {ctype(t)} {{ {fields} }};"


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
    if t.inner in (INT, FLOAT, STR, DECIMAL):
        defs += fold_steps(t)
    if printable(t):
        none = 'if (!o->has) tt_out_text("None"); else'
        defs += [
            f"static void tt_{name}_{m}({arg}) {{ {none} {{ {item(t.inner, val)} }} }}"
            for name, item in (("print", str_item), ("repr", repr_item))
        ]
    return defs


def fold_steps(t: OptT) -> list[str]:
    m, ct, e, em, text = mangle(t), ctype(t), ctype(t.inner), mangle(t.inner), not is_copy(t.inner)
    arg, x = (f"{e} *x", "x") if text else (f"{e} v", "&v")
    keep, old = (f"tt_copy_{em}(x)", f"if (a->has) {drop(t.inner, '&a->val')} ") if text else ("v", "")
    steps = [
        f"static void tt_{name}_step_{m}({ct} *a, {arg}) {{ "
        f"if (!a->has || tt_lt_{em}({low}, {high})) {{ {old}*a = ({ct}){{true, {keep}}}; }} }}"
        for name, low, high in (("min", x, "&a->val"), ("max", "&a->val", x))
    ]
    ends = [
        f"static {e} tt_{name}_end_{m}({ct} a, int line) {{ if (!a.has) {{ "
        f'tt_raise(TT_VALUE_ERROR, "{name}() {EMPTY}", line); return {zero(t.inner)}; }} return a.val; }}'
        for name in ("min", "max")
    ]
    dropped = drop(t.inner, "&dflt") + " " if text else ""
    return [
        *steps,
        *ends,
        f"static {e} tt_or_{m}({ct} a, {e} dflt) {{ if (!a.has) return dflt; {dropped}return a.val; }}",
    ]


def variants(t: UnionT, each: Callable[[Type, str], str], tag: str, members: list[int] | None = None) -> str:
    chosen = range(len(t.members)) if members is None else members
    branches = [f"if ({tag} == {i}) {{ {each(t.members[i], f'm{i}')} }}" for i in chosen]
    if members is None:
        branches[-1] = branches[-1][branches[-1].index("{") :]
    return " else ".join(branches)


def union_functions(t: UnionT) -> list[str]:
    m, ct = mangle(t), ctype(t)
    owned = [i for i, e in enumerate(t.members) if not is_copy(e)]
    defs: list[str] = []
    if owned:
        drops = variants(t, lambda e, name: drop(e, f"&p->{name}"), "p->tag", owned)
        copies = variants(t, lambda e, name: f"r.{name} = tt_copy_{mangle(e)}(&p->{name});", "p->tag", owned)
        defs += owner_functions(t, drops, copies)
    if printable(t):
        defs += [
            f"static void tt_{name}_{m}({ct} *p) {{ {each_variant(t, item)} }}"
            for name, item in (("print", str_item), ("repr", repr_item))
        ]
    return defs + (key_functions(t) if hashable(t) else [])


def each_variant(t: UnionT, item: Callable[[Type, str], str]) -> str:
    return variants(t, lambda e, name: item(e, f"&p->{name}"), "p->tag")


def user_text(func: str) -> str:
    return (
        f"if (tt_unwinding) return; tt_text *was = tt_capture(NULL); tt_str s = {c_function(func)}(p); "
        "tt_capture(was); if (!tt_unwinding) tt_print_str(&s); tt_drop_str(&s);"
    )


def thrown_functions(prog: Program, name: str, user_str: Func | None) -> list[str]:
    m, ct = mangle(ClassT(name)), ctype(ClassT(name))
    code, shown = exception_code(prog, name), f"tt_shown_{m}" if user_str else "NULL"
    reader = (
        f"static tt_str tt_shown_{m}(void *p) {{ tt_text *was = tt_capture(NULL); "
        f"tt_str s = {c_function(user_str.name)}(p); tt_capture(was); return s; }}"
        if user_str
        else ""
    )
    finalized = runs_user_code(prog.funcs, prog.classes, ClassT(name), ("__del__",))
    shared = "if (!tt_copies_objects) return tt_hold_again(p); " if finalized else ""
    return [
        *filter(None, [reader]),
        f"static void tt_forget_{m}(void *p) {{ if (tt_let_go(p)) {{ tt_drop_{m}(p); tt_free_held(p); }} }}",
        f"static void *tt_clone_{m}(void *p) {{ {shared}{ct} v = tt_copy_{m}(p); return tt_hold(&v, sizeof v); }}",
        f"static void tt_throw_{m}({ct} v, int line) {{ if (tt_unwinding) {{ tt_drop_{m}(&v); return; }} "
        f"tt_raise_str({code}, v.f_args_text, line); tt_raised.data = tt_hold(&v, sizeof v); "
        f"tt_raised.drop = tt_forget_{m}; tt_raised.clone = tt_clone_{m}; tt_raised.shown = {shown}; }}",
        f"static tt_exception tt_exception_made_{m}({ct} v, int line) {{ tt_exception e = {{0}}; "
        f"tt_keep(&e.text, v.f_args_text, line); e.error = {code}; e.line = line; "
        f"e.data = tt_hold(&v, sizeof v); e.drop = tt_forget_{m}; e.clone = tt_clone_{m}; e.shown = {shown}; "
        "tt_identify(&e); return e; }",
        f"static tt_exception tt_exception_of_{m}({ct} *p, int line) {{ "
        f"return tt_exception_made_{m}(tt_copy_{m}(p), line); }}",
    ]


def class_shown(prog: Program, name: str) -> list[str]:
    c = prog.classes[name]
    t, m, ct = ClassT(name), mangle(ClassT(name)), ctype(ClassT(name))
    user_repr, user_str = method_of(prog.funcs, name, "__repr__"), method_of(prog.funcs, name, "__str__")
    fields = [(fn, ft, f"&p->f_{fn}") for fn, ft in c.fields.items() if fn not in c.unshown]
    if c.thrown:
        shown = f'tt_out_text("{name}("); tt_repr_str(&p->f_args_text); tt_out_text(")");'
        text = "tt_print_str(&p->f_args_text);"
    else:
        shown, text = shown_fields(name.partition("[")[0], fields), f"tt_repr_{mangle(t)}(p);"
    shown = user_text(user_repr.name) if user_repr else shown
    text = user_text(user_str.name) if user_str else text
    guard = "if (tt_too_deep()) return; " if reaches_itself(prog.classes, name) else ""
    return [
        f"static void tt_repr_{m}({ct} *p) {{ (void)p; {guard}{shown} }}",
        f"static void tt_print_{m}({ct} *p) {{ (void)p; {text} }}",
        *(thrown_functions(prog, name, user_str) if c.thrown else []),
    ]


def class_less(prog: Program, name: str) -> list[str]:
    body = user_compare(prog, name, "__lt__")
    ct = ctype(ClassT(name))
    return [] if body is None else [f"static bool tt_lt_{mangle(ClassT(name))}({ct} *a, {ct} *b) {{ {body} }}"]


def user_less(prog: Program) -> frozenset[str]:
    return frozenset(name for name in prog.classes if class_less(prog, name))


def finalizer(prog: Program, name: str) -> str:
    final = method_of(prog.funcs, name, "__del__")
    if final is None:
        return ""
    return f"{{ tt_suspended was = tt_made_begin(); {c_function(final.name)}(p); tt_close_end(was); }} "


def class_functions(prog: Program) -> list[str]:
    defs: list[str] = []
    for name in prog.class_order:
        c = prog.classes[name]
        t = ClassT(name)
        owned = [(fn, ft) for fn, ft in c.fields.items() if not is_copy(ft)]
        drops = " ".join(drop(ft, f"&p->f_{fn}") for fn, ft in owned)
        copies = " ".join(f"r.f_{fn} = tt_copy_{mangle(ft)}(&p->f_{fn});" for fn, ft in owned)
        drops = f"(void)p; {finalizer(prog, name)}{drops}"
        if reaches_itself(prog.classes, name):
            m = mangle(t)
            defs.append(f"static void tt_late_{m}(void *p) {{ tt_drop_{m}(p); }}")
            drops = f"if (tt_drop_later(p, sizeof *p, tt_late_{m})) return; tt_drop_depth++; {drops} tt_drop_end();"
            copies = f"if (tt_too_deep()) return ({ctype(t)}){{0}}; {copies}"
        defs += owner_functions(t, drops, copies)
        defs += class_shown(prog, name)
        defs += class_less(prog, name)
    return defs


def error_code(name: str) -> str:
    return "TT_" + re.sub(r"(?<!^)(?=[A-Z])", "_", name).upper()


def exception_code(prog: Program, name: str) -> str:
    bases = prog.exceptions
    return f"(tt_error)(TT_USER + {list(bases).index(name)})" if name in bases else error_code(name)


def error_test(prog: Program, errors: tuple[str, ...], subject: str) -> str:
    bases = prog.exceptions
    names = [n for n in [*EXCEPTIONS, *bases] if set(ancestors(n, bases)) & set(errors)]
    return " || ".join(f"({subject}).error == {exception_code(prog, n)}" for n in names)


def raised_test(prog: Program, errors: tuple[str, ...]) -> str:
    return error_test(prog, errors, "tt_raised")


def declared_type(decl: LocalDecl) -> str:
    if decl.nullable:
        assert isinstance(decl.ty, OptT)
        return ctype(decl.ty.inner) + " *"
    return ctype(decl.ty) + (" *" if decl.ref else "")
