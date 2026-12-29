from collections.abc import Container

from typethon.codegen.c_names import c_function, c_name, ctype, mangle, table_name
from typethon.codegen.values import live_entry, members, variants
from typethon.middle.program import Enumeration, Program
from typethon.middle.special import method_of, reaches_itself
from typethon.middle.types import (
    FLOAT,
    STR,
    ClassT,
    DictT,
    DynT,
    EnumT,
    ListT,
    NewT,
    OptT,
    PythonTwin,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    equal_number,
    held_function,
    is_copy,
    library_number,
    ordered_by,
    plain,
    without_none,
)

NOT_EQUAL = "return false;"
Enums = dict[str, Enumeration]
MIRRORED = {"lt": "gt", "le": "ge", "gt": "lt", "ge": "le"}


def by_identity(t: Type, own: Container[str]) -> bool:
    if isinstance(t, OptT):
        return by_identity(t.inner, own)
    if isinstance(t, UnionT):
        return any(by_identity(m, own) for m in t.members)
    return isinstance(t, ClassT | DynT) and t.name in own


def item_equal(t: Type, own: Container[str]) -> str:
    return f"tt_{'same' if by_identity(t, own) else 'eq'}_{mangle(t)}"


def same_or_equal(t: Type) -> str:
    m, ct, held = mangle(t), ctype(t), ("a->data", "b->data") if isinstance(t, DynT) else ("a", "b")
    return f"static bool tt_same_{m}({ct} *a, {ct} *b) {{ return {held[0]} == {held[1]} || tt_eq_{m}(a, b); }}"


def unequal(t: Type, a: str, b: str, own: Container[str] = ()) -> str:
    return f"if (!{item_equal(t, own)}(&{a}, &{b})) return false;"


def numbers_equal(a: Type, b: Type, x: str, y: str) -> str:
    if library_number(a):
        return f"tt_eq_{mangle(a)}_{'float' if b == FLOAT else 'int'}(&{x}, {y})"
    if a == FLOAT and not library_number(b):
        return f"tt_cmp_if({y}, {x}) == 0"
    if b == FLOAT or library_number(b):
        return numbers_equal(b, a, y, x)
    return f"{x} == {y}"


def told_apart(t: Type) -> list[PythonTwin | None]:
    parts = components(held_function(t))
    return [t.twin if isinstance(t, NewT) else None, *(twin for part in parts for twin in told_apart(part))]


def value_read(t: Type, at: str, enums: Enums) -> tuple[Type, str]:
    if isinstance(t, EnumT) and enums[t.name].mixin:
        held = enums[t.name]
        return held.value_type(), f"tt_{'etext' if held.mixin == 'str' else 'evalue'}_{mangle(t)}({at})"
    return plain(t), at


def crossed_values(a: Type, b: Type, x: str, y: str, enums: Enums) -> str:
    if told_apart(a)[0] != told_apart(b)[0]:
        return NOT_EQUAL
    (left, first), (right, second) = value_read(a, x, enums), value_read(b, y, enums)
    if left == right == STR:
        return f"{{ tt_str s = {first}, t = {second}; if (!tt_str_eq(&s, &t)) return false; }}"
    numbers = equal_number(left) and equal_number(right)
    if not numbers or (library_number(left) and library_number(right)):
        return NOT_EQUAL
    return f"if (!({numbers_equal(left, right, first, second)})) return false;"


def loop_index(x: str, y: str) -> str:
    return f"i{x.count('[') + y.count('[')}"


def crossed_lists(a: ListT, b: ListT, x: str, y: str, enums: Enums) -> str:
    i = loop_index(x, y)
    each = crossed(a.elem, b.elem, f"{x}.data[{i}]", f"{y}.data[{i}]", enums)
    return f"if ({x}.len != {y}.len) return false; for (int64_t {i} = 0; {i} < {x}.len; {i}++) {{ {each} }}"


def crossed_tuples(a: TupleT, b: TupleT | VarTupleT, x: str, y: str, enums: Enums) -> str:
    if isinstance(b, VarTupleT):
        others = [(b.elem, f"{y}.data[{i}]") for i in range(len(a.elems))]
        head = [f"if ({y}.len != {len(others)}) return false;"]
    else:
        others, head = [(e, f"{y}.f{i}") for i, e in enumerate(b.elems)], []
    if len(others) != len(a.elems):
        return NOT_EQUAL
    pairs = enumerate(zip(a.elems, others, strict=True))
    parts = [crossed(e, other, f"{x}.f{i}", at, enums) for i, (e, (other, at)) in pairs]
    return NOT_EQUAL if NOT_EQUAL in parts else " ".join([*head, *parts])


def key_read(a: Type, b: Type, at: str, enums: Enums) -> str | None:
    if a == b:
        return at if told_apart(a) == told_apart(b) else None
    held, read = value_read(a, at, enums)
    return read if held == b and told_apart(a)[0] == told_apart(b)[0] else None


def crossed_tables(a: DictT | SetT, b: DictT | SetT, x: str, y: str, enums: Enums) -> str:
    key, other, i = components(a)[0], components(b)[0], loop_index(x, y)
    read = key_read(key, other, f"{x}.keys.data[{i}]", enums)
    if read is None and key_read(other, key, "", enums) is not None:
        return crossed_tables(b, a, y, x, enums)
    if read is None:
        return f"if ({x}.used || {y}.used) return false;"
    if isinstance(a, DictT) and isinstance(b, DictT):
        live = live_entry(f"&{x}.gone", i)
        value = crossed(a.value, b.value, f"{x}.vals.data[{i}]", f"{y}.vals.data[e{i}]", enums)
        each = f"int64_t e{i} = tt_find_{mangle(b)}(&{y}, &k{i}); if (e{i} < 0) return false; {value}"
    else:
        live = f"{x}.live[{i}] == 1"
        each = f"if (!tt_has_{mangle(b)}(&{y}, {'' if is_copy(other) else '&'}k{i})) return false;"
    loop = f"for (int64_t {i} = 0; {i} < {x}.keys.len; {i}++) if ({live})"
    return f"if ({x}.used != {y}.used) return false; {loop} {{ {ctype(other)} k{i} = {read}; {each} }}"


def crossed_optional(a: OptT, b: Type, x: str, y: str, enums: Enums) -> str:
    held = f"(*tt_val_{mangle(a)}(&{x}))"
    if not isinstance(b, OptT):
        return f"if (!{x}.has) return false; {crossed(a.inner, b, held, y, enums)}"
    each = crossed(a.inner, b.inner, held, f"(*tt_val_{mangle(b)}(&{y}))", enums)
    return f"if ({x}.has != {y}.has) return false; if ({x}.has) {{ {each} }}"


def crossed_items(a: Type, b: Type, x: str, y: str, enums: Enums) -> str:
    if isinstance(a, TupleT) and isinstance(b, TupleT | VarTupleT):
        return crossed_tuples(a, b, x, y, enums)
    if isinstance(a, VarTupleT) and isinstance(b, TupleT):
        return crossed_tuples(b, a, y, x, enums)
    if isinstance(a, ListT) and isinstance(b, ListT) and isinstance(a, VarTupleT) == isinstance(b, VarTupleT):
        return crossed_lists(a, b, x, y, enums)
    if (isinstance(a, DictT) and isinstance(b, DictT)) or (isinstance(a, SetT) and isinstance(b, SetT)):
        return crossed_tables(a, b, x, y, enums)
    return crossed_values(a, b, x, y, enums)


def crossed(a: Type, b: Type, x: str, y: str, enums: Enums) -> str:
    if a == b and told_apart(a) == told_apart(b):
        return unequal(a, x, y)
    if isinstance(a, UnionT):
        return variants(a, lambda e, name: crossed(e, b, f"{x}.{name}", y, enums), f"{x}.tag")
    if isinstance(a, OptT):
        return crossed_optional(a, b, x, y, enums)
    if isinstance(b, UnionT | OptT):
        return crossed(b, a, y, x, enums)
    return crossed_items(a, b, x, y, enums)


def crossed_members(t: UnionT, enums: Enums) -> str:
    found = [
        (i, j, crossed(a, b, f"a->m{i}[0]", f"b->m{j}[0]", enums))
        for i, a in enumerate(t.members)
        for j, b in enumerate(t.members)
        if i != j
    ]
    met = [f"if (a->tag == {i} && b->tag == {j}) {{ {c} return true; }}" for i, j, c in found if c != NOT_EQUAL]
    return " ".join([*met, NOT_EQUAL])


def equality_body(t: Type, prog: Program, own: Container[str]) -> str:
    if isinstance(t, ListT):
        each = unequal(t.elem, "a->data[i]", "b->data[i]", own)
        return f"if (a->len != b->len) return false; for (int64_t i = 0; i < a->len; i++) {each}"
    if isinstance(t, OptT):
        m = mangle(t)
        each = unequal(t.inner, f"(*tt_val_{m}(a))", f"(*tt_val_{m}(b))")
        return f"if (a->has != b->has) return false; if (!a->has) return true; {each}"
    if isinstance(t, UnionT):
        each = variants(t, lambda e, name: unequal(e, f"a->{name}", f"b->{name}"), "a->tag")
        return f"if (a->tag != b->tag) {{ {crossed_members(t, prog.enums)} }} {each}"
    if isinstance(t, DictT):
        return (
            "if (a->used != b->used) return false; for (int64_t i = 0; i < a->keys.len; i++) "
            f"if ({live_entry('&a->gone', 'i')}) "
            f"{{ int64_t e = tt_find_{mangle(t)}(b, &a->keys.data[i]); if (e < 0) return false; "
            f"{unequal(t.value, 'a->vals.data[i]', 'b->vals.data[e]', own)} }}"
        )
    if isinstance(t, SetT):
        key = "a->keys.data[i]" if is_copy(t.elem) else "&a->keys.data[i]"
        return (
            "if (a->used != b->used) return false; for (int64_t i = 0; i < a->keys.len; i++) "
            f"if (a->live[i] == 1 && !tt_has_{mangle(t)}(b, {key})) return false;"
        )
    return " ".join(unequal(e, f"a->{name}", f"b->{name}", own) for e, name in members(t, prog.compared()))


def user_compare(prog: Program, name: str, method: str) -> str | None:
    f = method_of(prog.funcs, name, method)
    if f is None:
        return None
    other = f.params[1].type
    if not isinstance(other, DynT):
        return f"if (tt_unwinding) return false; return {c_function(f.name)}(a, b);"
    v = c_name(other.name)
    view = f"tt_V_{v} w = {{{table_name(name, other.name)}(), b}};"
    return f"if (tt_unwinding) return false; {view} return {c_function(f.name)}(a, &w);"


def user_equality(prog: Program) -> dict[str, str]:
    return without_none({name: user_compare(prog, name, "__eq__") for name in prog.classes})


def class_equality(prog: Program) -> dict[str, str]:
    own = user_equality(prog)
    deep = [name for name in prog.classes if reaches_itself(prog.classes, name)]
    bodies = {name: equality_body(ClassT(name), prog, own) for name in deep}
    guarded = {name: f"if (tt_too_deep()) return false; {body} return true;" for name, body in bodies.items()}
    return guarded | own


def equality_functions(t: Type, prog: Program, given: dict[str, str], own: Container[str]) -> list[str]:
    m, ct = mangle(t), ctype(t)
    head = f"static bool tt_eq_{m}({ct} *a, {ct} *b)"
    same = [same_or_equal(t)] if by_identity(t, own) else []
    if isinstance(t, ClassT) and t.name in given:
        return [f"{head} {{ {given[t.name]} }}", *same]
    return [f"{head} {{ (void)a; (void)b; {equality_body(t, prog, own)} return true; }}", *same]


def order_functions(t: ListT | TupleT, equal: Container[str], lesser: Container[str]) -> list[str]:
    if not ordered_by(t, lesser.__contains__):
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
        f"if (!{item_equal(e, equal)}(&{x}, &{y})) return tt_cmp_{mangle(e)}(&{x}, &{y}, op);" for e, x, y in pairs
    )
    return [f"{compare_head(t)} {{ {cmp} return {tail}; }}"]


def compare_head(t: Type) -> str:
    return f"static bool tt_cmp_{mangle(t)}({ctype(t)} *a, {ctype(t)} *b, tt_op op)"


def class_order(prog: Program, name: str) -> list[str]:
    ct, m = ctype(ClassT(name)), mangle(ClassT(name))
    bodies = without_none({op: user_compare(prog, name, f"__{op}__") for op in MIRRORED})
    chosen = {op: f"{op}_{m}(a, b)" if op in bodies else f"{other}_{m}(b, a)" for op, other in MIRRORED.items()}
    found = {op: call for op, call in chosen.items() if call[:2] in bodies}
    tests = [f"if (op == TT_{op.upper()}) return tt_{call};" for op, call in found.items()]
    each = [f"static bool tt_{op}_{m}({ct} *a, {ct} *b) {{ {body} }}" for op, body in bodies.items()]
    return [*each, f"{compare_head(ClassT(name))} {{ {' '.join(tests)} return false; }}"] if each else []


def user_less(prog: Program) -> frozenset[str]:
    return frozenset(name for name in prog.classes if method_of(prog.funcs, name, "__lt__") is not None)
