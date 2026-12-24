from typethon.codegen.c_names import c_function, c_name, ctype, mangle, table_name
from typethon.codegen.values import live_entry, members, variants
from typethon.middle.program import Program
from typethon.middle.special import method_of, reaches_itself
from typethon.middle.types import (
    FLOAT,
    ClassT,
    DictT,
    DynT,
    Fields,
    ListT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    is_copy,
    library_number,
    number_pairs,
    ordered,
    plain,
    without_none,
)


def unequal(t: Type, a: str, b: str) -> str:
    return f"if (!tt_eq_{mangle(t)}(&{a}, &{b})) return false;"


def numbers_equal(a: Type, b: Type, x: str, y: str) -> str:
    if library_number(a):
        return f"tt_eq_{mangle(a)}_{'float' if b == FLOAT else 'int'}(&{x}, {y})"
    if a == FLOAT and not library_number(b):
        return f"tt_cmp_if({y}, {x}) == 0"
    if b == FLOAT or library_number(b):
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
    view = f"tt_V_{v} w = {{{table_name(name, other.name)}(), b}};"
    return f"if (tt_unwinding) return false; {view} return {c_function(f.name)}(a, &w);"


def user_equality(prog: Program) -> dict[str, str]:
    return without_none({name: user_compare(prog, name, "__eq__") for name in prog.classes})


def class_equality(prog: Program) -> dict[str, str]:
    deep = [name for name in prog.classes if reaches_itself(prog.classes, name)]
    bodies = {name: equality_body(ClassT(name), prog.compared()) for name in deep}
    guarded = {name: f"if (tt_too_deep()) return false; {body} return true;" for name, body in bodies.items()}
    return guarded | user_equality(prog)


def equality_functions(t: Type, fields: Fields, given: dict[str, str]) -> list[str]:
    m, ct = mangle(t), ctype(t)
    head = f"static bool tt_eq_{m}({ct} *a, {ct} *b)"
    if isinstance(t, ClassT) and t.name in given:
        return [f"{head} {{ {given[t.name]} }}"]
    return [f"{head} {{ (void)a; (void)b; {equality_body(t, fields)} return true; }}"]


def order_functions(t: ListT | TupleT) -> list[str]:
    if not ordered(t):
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


def class_less(prog: Program, name: str) -> list[str]:
    body = user_compare(prog, name, "__lt__")
    ct = ctype(ClassT(name))
    return [] if body is None else [f"static bool tt_lt_{mangle(ClassT(name))}({ct} *a, {ct} *b) {{ {body} }}"]


def user_less(prog: Program) -> frozenset[str]:
    return frozenset(name for name in prog.classes if class_less(prog, name))
