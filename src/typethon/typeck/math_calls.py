import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.conversions import MATH_ARITIES, MATH_CALLS, MATH_ROUNDING
from typethon.middle.program import CallTarget, Intrinsic
from typethon.middle.types import FLOAT, INT, ListT, Mode, NamedT, TupleT, Type, show
from typethon.syntax.astutil import placed
from typethon.syntax.walk import copied
from typethon.typeck.context import CheckContext
from typethon.typeck.methods import no_keywords

MATH_LISTS = ("prod", "fsum", "dist")
GAMMA_REASON = "CPython computes it with its own Lanczos approximation, whose digits the C library does not give"
MATH_REASONS = {"gamma": GAMMA_REASON, "lgamma": GAMMA_REASON}
MATH_NAMES = {*MATH_ARITIES, "hypot", *MATH_LISTS}


class MathCalls(CheckContext):
    math: bool
    calls: dict[ast.Call, CallTarget]
    arguments: dict[ast.Call, list[ast.expr]]

    def math_call(self, e: ast.Call, f: ast.Attribute) -> Type:
        name, what = f.attr, f"`math.{f.attr}`"
        if not self.math:
            raise error_at(
                f, Code.MISSING_IMPORT, f"`math.{name}` is used without `import math`", self.import_fix("math")
            )
        if name not in ("isclose", "prod"):
            no_keywords(e)
        if name in MATH_ROUNDING:
            self.calls[e] = Intrinsic(name)
            return self.builtin(e, name)
        if name not in MATH_NAMES:
            why = MATH_REASONS.get(name)
            raise error_at(f, Code.UNRESOLVED_IMPORT, f"`math.{name}` is not supported" + (f": {why}" if why else ""))
        self.calls[e] = Intrinsic(name)
        if name in MATH_LISTS:
            return getattr(self, f"math_{name}")(e, what)
        return self.math_numeric(e, name, what)

    def math_numeric(self, e: ast.Call, name: str, what: str) -> Type:
        if name == "isclose":
            self.bind_isclose(e, what)
        given = self.arguments.get(e, e.args)
        if name in ("gcd", "lcm") and len(given) > 2:
            first = placed(ast.Call(copied(e.func), given[:2], []), e)
            e.args = [first, *given[2:]]
            return self.math_numeric(e, name, what)
        if name != "hypot":
            self.arity(e, given, MATH_ARITIES[name], what)
        call = None if name == "hypot" else MATH_CALLS[(name, len(given))]
        for i, a in enumerate(given):
            self.math_number(a, call is None or (call.floats and i not in call.ints), i, what)
        return FLOAT if call is None else call.result

    def math_number(self, a: ast.expr, floats: bool, i: int, what: str) -> None:
        if not floats:
            self.typed_argument(a, INT, Mode.READ, i, what)
            return
        got = self.expr(a, None, Mode.READ)
        if got not in (INT, FLOAT):
            message = f"argument {i + 1} of {what} must be int or float, got {show(got)}"
            raise error_at(a, Code.INVALID_ARGUMENT_TYPE, message)

    def bind_isclose(self, e: ast.Call, what: str) -> None:
        if len(e.args) > 2:
            message = f"{what} takes two positional arguments; pass the tolerances by keyword"
            raise error_at(e, Code.INVALID_ARGUMENTS, message)
        params: list[tuple[str, ast.expr | None]] = [("a", None), ("b", None)]
        params += [("rel_tol", placed(ast.Constant(1e-09), e)), ("abs_tol", placed(ast.Constant(0.0), e))]
        self.bind(e, params, what)

    def math_list(self, arg: ast.expr, what: str) -> ListT:
        t = self.expr(arg, None, Mode.READ)
        if not isinstance(t, ListT) or t.elem not in (INT, FLOAT):
            raise error_at(arg, Code.INVALID_ARGUMENT_TYPE, f"{what} takes a list of int or float, got {show(t)}")
        return t

    def math_fsum(self, e: ast.Call, what: str) -> Type:
        self.arity(e, e.args, 1, what)
        self.math_list(e.args[0], what)
        return FLOAT

    def math_prod(self, e: ast.Call, what: str) -> Type:
        if len(e.args) != 1 or [kw.arg for kw in e.keywords] not in ([], ["start"]):
            raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes one list and the `start` keyword")
        elem = self.math_list(e.args[0], what).elem
        if not e.keywords and elem == FLOAT:
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                "a float product needs a start, like `math.prod(xs, start=1.0)`; CPython gives the int 1 for no items",
            )
        for kw in e.keywords:
            if self.expr(kw.value, elem, Mode.READ) != elem:
                raise error_at(kw.value, Code.INVALID_ARGUMENT_TYPE, f"the start of this product must be {show(elem)}")
            self.arguments[e] = [*e.args, kw.value]
        return elem

    def math_dist(self, e: ast.Call, what: str) -> Type:
        self.arity(e, e.args, 2, what)
        points = [self.expr(a, None, Mode.READ) for a in e.args]
        for a, t in zip(e.args, points, strict=True):
            items = point_items(t)
            if not items or any(x not in (INT, FLOAT) for x in items):
                message = f"{what} takes tuples or lists of int or float, got {show(t)}"
                raise error_at(a, Code.INVALID_ARGUMENT_TYPE, message)
        first, second = points
        if isinstance(first, TupleT) and isinstance(second, TupleT) and len(first.elems) != len(second.elems):
            raise error_at(e, Code.INVALID_ARGUMENTS, "both points must have the same number of dimensions")
        return FLOAT


def point_items(t: Type) -> tuple[Type, ...]:
    if isinstance(t, TupleT) and not isinstance(t, NamedT):
        return t.elems
    return (t.elem,) if isinstance(t, ListT) else ()
