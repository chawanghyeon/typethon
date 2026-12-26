import sys
from collections.abc import Callable, Sequence

from typethon.codegen.c_names import ctype
from typethon.codegen.intrinsics import tuple_fields
from typethon.libraries.math.table import CALLS
from typethon.middle.library import CText, DerivedCall
from typethon.middle.types import FLOAT, INT, ListT, TupleT, Type

ALGORITHM = "v311" if sys.version_info < (3, 12) else "v312"


def hypot_text(types: Sequence[Type], args: Sequence[str], line: int | str) -> str:
    if not args:
        return "0.0"
    items = ", ".join(f"(double)({a})" for a in args)
    return f"tt_hypot_{ALGORITHM}((double[]){{{items}}}, {len(args)})"


def points(t: Type, arg: str) -> tuple[str, str, str]:
    if isinstance(t, TupleT):
        fields = [f"(double)({x})" for _, x in tuple_fields(t, arg)]
        return (f"(double[]){{{', '.join(fields)}}}" if fields else "NULL"), str(len(fields)), "f"
    assert isinstance(t, ListT)
    return f"({arg})->data", f"({arg})->len", "f" if t.elem == FLOAT else "i"


def dist_text(types: Sequence[Type], args: Sequence[str], line: int | str) -> str:
    (p, n, pk), (q, m, qk) = (points(t, a) for t, a in zip(types, args, strict=True))
    return f"tt_dist_{pk}{qk}_{ALGORITHM}({p}, {n}, {q}, {m}, {line})"


def prod_text(types: Sequence[Type], args: Sequence[str], line: int | str) -> str:
    t = types[0]
    assert isinstance(t, ListT)
    items = f"({args[0]})->data, ({args[0]})->len"
    if t.elem == INT:
        return f"tt_prod_int({items}, {args[1] if len(args) > 1 else 1}, {line})"
    return f"tt_prod_float({items}, {args[1]})"


def fsum_text(types: Sequence[Type], args: Sequence[str], line: int | str) -> str:
    t = types[0]
    assert isinstance(t, ListT)
    return f"tt_fsum_{'floats' if t.elem == FLOAT else 'ints'}(({args[0]})->data, ({args[0]})->len)"


TEXTS: dict[str, Callable[[Sequence[Type], Sequence[str], int | str], str]] = {
    "hypot": hypot_text,
    "dist": dist_text,
    "prod": prod_text,
    "fsum": fsum_text,
}


def written(name: str, given: DerivedCall) -> CText:
    if name in TEXTS:
        return CText(TEXTS[name](given.types, given.args, given.line))
    call = CALLS[name, len(given.args)]
    args = [f"((double)({a}))" if call.floats and i not in call.ints else a for i, a in enumerate(given.args)]
    return CText(call.c.format(*args, line=given.line, result=ctype(call.result)))
