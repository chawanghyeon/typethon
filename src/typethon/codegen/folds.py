import sys

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import drop, zero
from typethon.middle.types import OptT, is_copy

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
