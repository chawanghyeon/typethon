from typethon.codegen.comparisons import compare_head
from typethon.codegen.intrinsics import c_string, constant
from typethon.codegen.keys import key_shown
from typethon.codegen.shown import raise_shown, user_text
from typethon.middle.program import Enumeration
from typethon.middle.special import QUALIFIED


def text_arrays(texts: list[str]) -> tuple[str, str]:
    literals = [c_string(text) for text in texts]
    data, sizes = ", ".join(literal for literal, _ in literals), ", ".join(f"INT64_C({n})" for _, n in literals)
    return f"{{{data}}}", f"{{{sizes}}}"


def text_table(name: str, texts: list[str]) -> str:
    data, sizes = text_arrays(texts)
    return f"static const char *const {name}[] = {data}; static const int64_t {name}_n[] = {sizes};"


def value_table(e: Enumeration) -> str:
    return text_table("t", [str(v) for v in e.values])


def int_table(e: Enumeration) -> str:
    return f"static const int64_t t[] = {{{', '.join(constant(v) for v in e.values)}}};"


def lookup(e: Enumeration, m: str, name: str) -> str:
    error = f'tt_out_text(" is not a valid {name}");'
    if isinstance(e.values[0], int):
        return (
            f"static int64_t tt_enum_{m}(int64_t v, int line) {{ {int_table(e)} "
            f"for (int64_t i = 0; i < {len(e.values)}; i++) if (t[i] == v) return i; "
            f"{raise_shown('TT_VALUE_ERROR', 'tt_print_int(v); ' + error, 'return 0;')} }}"
        )
    return (
        f"static int64_t tt_enum_{m}(tt_str *v, int line) {{ {value_table(e)} "
        f"for (int64_t i = 0; i < {len(e.values)}; i++) "
        "if (v->len == t_n[i] && (t_n[i] == 0 || memcmp(v->ptr, t[i], (size_t)t_n[i]) == 0)) return i; "
        f"{raise_shown('TT_VALUE_ERROR', 'tt_repr_str(v); ' + error, 'return 0;')} }}"
    )


def value_function(e: Enumeration, m: str) -> str:
    if isinstance(e.values[0], int):
        return f"static int64_t tt_evalue_{m}(int64_t v) {{ {int_table(e)} return t[v]; }}"
    table = value_table(e)
    return f"static tt_str tt_evalue_{m}(int64_t v) {{ {table} return tt_str_new(t[v], t_n[v]); }}"


def lent_text(e: Enumeration, m: str) -> list[str]:
    if e.mixin != "str":
        return []
    return [f"static tt_str tt_etext_{m}(int64_t v) {{ {value_table(e)} return tt_str_view(t[v], t_n[v]); }}"]


def order_function(e: Enumeration, m: str) -> list[str]:
    if not e.mixin:
        return []
    texts = f"tt_str s = tt_etext_{m}(*a), t = tt_etext_{m}(*b); int c = tt_str_cmp(&s, &t);"
    numbers = f"int c = tt_sign(tt_evalue_{m}(*a), tt_evalue_{m}(*b));"
    held = texts if e.mixin == "str" else numbers
    return [
        f"{compare_head(e.type())} {{ {held} return tt_order(c, op); }}",
        *(
            f"static int64_t tt_{name}_{m}(int64_t a, int64_t b) {{ return tt_cmp_{m}(&b, &a, {op}) ? b : a; }}"
            for name, op in (("min", "TT_LT"), ("max", "TT_GT"))
        ),
    ]


def hash_function(e: Enumeration, m: str) -> str:
    text = f"tt_str s = tt_etext_{m}(*k); return (int64_t)tt_hash_str(&s);"
    number = f"return tt_pyhash_int({f'tt_evalue_{m}(*k)' if e.mixin == 'int' else '*k'});"
    return f"static int64_t tt_pyhash_{m}(int64_t *k) {{ {text if e.mixin == 'str' else number} }}"


def enum_functions(e: Enumeration, name: str) -> list[str]:
    m = f"E_{e.name}"
    pairs = list(zip(e.members, e.values, strict=True))
    texts = [str(v) if e.prints_value else f"{name}.{member}" for member, v in pairs]
    shown = f"{text_table('t', texts)} tt_out_put(t[v], (size_t)t_n[v]);"
    names = text_table("t", list(e.members))
    inside = e.tools.shown or [repr(v) for v in e.values]
    reprs = text_table("t", [f"<{name}.{member}: {v}>" for member, v in zip(e.members, inside, strict=True)])
    return [
        f"static void tt_print_{m}(int64_t v) {{ {user_text(e.tools.text, 'v') if e.tools.text else shown} }}",
        f"static void tt_repr_{m}(int64_t v) {{ {reprs} tt_out_put(t[v], (size_t)t_n[v]); }}",
        f"static tt_str tt_ename_{m}(int64_t v) {{ {names} return tt_str_new(t[v], t_n[v]); }}",
        value_function(e, m),
        *lent_text(e, m),
        *order_function(e, m),
        lookup(e, m, vars(e.node).get(QUALIFIED, name)),
        f"static bool tt_eq_{m}(int64_t *a, int64_t *b) {{ return *a == *b; }}",
        f"static uint64_t tt_hash_{m}(int64_t *k) {{ return tt_hash_int(k); }}",
        hash_function(e, m),
        f"static void tt_key_error_{m}(int64_t k, int line) {{ if (tt_unwinding) return; "
        f"{key_shown(f'tt_repr_{m}(k);')} }}",
    ]
