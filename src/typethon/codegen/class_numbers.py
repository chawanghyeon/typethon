from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.keys import key_functions
from typethon.codegen.values import drop
from typethon.middle.library import Libraries
from typethon.middle.program import Program
from typethon.middle.types import ClassT, NumberMethods


def number_functions(prog: Program, libraries: Libraries) -> list[str]:
    made = [libraries.object_type(name) for name in prog.class_order]
    keys = [d for t in made if t.rules.key for d in hash_functions(t, t.rules.key)]
    return keys + [d for t in made if t.rules.number is not None for d in functions_of(t, t.rules.number)]


def hash_functions(t: ClassT, method: str) -> list[str]:
    call = c_function(f"{t.name}.{method}")
    return [*key_functions(t), f"static int64_t tt_pyhash_{mangle(t)}({ctype(t)} *p) {{ return {call}(p); }}"]


def functions_of(t: ClassT, methods: NumberMethods) -> list[str]:
    m, ct = mangle(t), ctype(t)

    def called(method: str) -> str:
        return c_function(f"{t.name}.{method}")

    return [
        *hash_functions(t, methods.hash),
        f"static {ct} tt_add_{m}({ct} *a, {ct} *b, int line) {{ (void)line; "
        f"if (tt_unwinding) return ({ct}){{0}}; return {called(methods.add)}(a, b); }}",
        f"static void tt_sum_step_{m}({ct} *acc, {ct} *x, int line) {{ {ct} t = tt_add_{m}(acc, x, line); "
        f"{drop(t, 'acc')} *acc = t; }}",
        f"static bool tt_eq_{m}_int({ct} *a, int64_t b) {{ return {called(methods.equals_int)}(a, b); }}",
        f"static bool tt_eq_{m}_float({ct} *a, double b) {{ return {called(methods.equals_float)}(a, b); }}",
        f"static {ct} tt_min_{m}({ct} *a, {ct} *b) {{ return tt_copy_{m}(tt_lt_{m}(b, a) ? b : a); }}",
        f"static {ct} tt_max_{m}({ct} *a, {ct} *b) {{ return tt_copy_{m}(tt_lt_{m}(a, b) ? b : a); }}",
    ]
