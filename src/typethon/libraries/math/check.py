import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.math.table import ARITIES, CALLS
from typethon.middle.library import Site
from typethon.middle.types import FLOAT, INT, ListT, Mode, OptT, TupleT, Type, show
from typethon.syntax.astutil import placed
from typethon.syntax.walk import copied
from typethon.typeck.arguments import no_keywords
from typethon.typeck.reductions import start_fix

ROUNDING = ("floor", "ceil", "trunc")


def point_items(t: Type) -> tuple[Type, ...]:
    if isinstance(t, TupleT):
        return t.elems
    return (t.elem,) if isinstance(t, ListT) else ()


def numeric(site: Site, e: ast.Call, name: str, what: str) -> Type:
    if name == "isclose":
        bind_isclose(site, e, what)
    given = site.arguments.get(e, e.args)
    if name in ("gcd", "lcm") and len(given) > 2:
        first = placed(ast.Call(copied(e.func), given[:2], []), e)
        e.args = [first, *given[2:]]
        return numeric(site, e, name, what)
    if name != "hypot":
        site.arity(e, given, ARITIES[name], what)
    call = None if name == "hypot" else CALLS[(name, len(given))]
    for i, a in enumerate(given):
        number(site, a, call is None or (call.floats and i not in call.ints), i, what)
    return FLOAT if call is None else call.result


def number(site: Site, a: ast.expr, floats: bool, i: int, what: str) -> None:
    if not floats:
        site.typed_argument(a, INT, Mode.READ, i, what)
        return
    got = site.expr(a, None, Mode.READ)
    if isinstance(got, OptT) and got.inner in (INT, FLOAT):
        got = site.typed_argument(a, got.inner, Mode.READ, i, what)
    if got not in (INT, FLOAT):
        message = f"argument {i + 1} of {what} must be int or float, got {show(got)}"
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, message)


def bind_isclose(site: Site, e: ast.Call, what: str) -> None:
    if len(e.args) > 2:
        message = f"{what} takes two positional arguments; pass the tolerances by keyword"
        raise error_at(e, Code.INVALID_ARGUMENTS, message)
    params: list[tuple[str, ast.expr | None]] = [("a", None), ("b", None)]
    params += [("rel_tol", placed(ast.Constant(1e-09), e)), ("abs_tol", placed(ast.Constant(0.0), e))]
    site.bind(e, params, what)


def list_of(site: Site, arg: ast.expr, what: str) -> ListT:
    t = site.expr(arg, None, Mode.READ)
    if not isinstance(t, ListT) or t.elem not in (INT, FLOAT):
        raise error_at(arg, Code.INVALID_ARGUMENT_TYPE, f"{what} takes a list of int or float, got {show(t)}")
    return t


def fsum(site: Site, e: ast.Call, what: str) -> Type:
    site.arity(e, e.args, 1, what)
    list_of(site, e.args[0], what)
    return FLOAT


def prod(site: Site, e: ast.Call, what: str) -> Type:
    if len(e.args) != 1 or [kw.arg for kw in e.keywords] not in ([], ["start"]):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes one list and the `start` keyword")
    elem = list_of(site, e.args[0], what).elem
    if not e.keywords and elem == FLOAT:
        raise error_at(
            e,
            Code.INVALID_ARGUMENT_TYPE,
            "a float product needs a start, like `math.prod(xs, start=1.0)`; CPython gives the int 1 for no items",
            start_fix(e, "start=1.0"),
        )
    for kw in e.keywords:
        if site.expr(kw.value, elem, Mode.READ) != elem:
            raise error_at(kw.value, Code.INVALID_ARGUMENT_TYPE, f"the start of this product must be {show(elem)}")
        site.arguments[e] = [*e.args, kw.value]
    return elem


def dist(site: Site, e: ast.Call, what: str) -> Type:
    site.arity(e, e.args, 2, what)
    points = [site.expr(a, None, Mode.READ) for a in e.args]
    for a, t in zip(e.args, points, strict=True):
        items = point_items(t)
        if not items or any(x not in (INT, FLOAT) for x in items):
            message = f"{what} takes tuples or lists of int or float, got {show(t)}"
            raise error_at(a, Code.INVALID_ARGUMENT_TYPE, message)
    first, second = points
    if isinstance(first, TupleT) and isinstance(second, TupleT) and len(first.elems) != len(second.elems):
        raise error_at(e, Code.INVALID_ARGUMENTS, "both points must have the same number of dimensions")
    return FLOAT


def spread(site: Site, e: ast.Call, name: str) -> Type:
    items, wanted = e.args[0], (INT, FLOAT) if name == "hypot" else (INT,)
    assert isinstance(items, ast.Starred)
    e.args = [items.value]
    t = site.expr(items.value, None, Mode.READ)
    if not isinstance(t, ListT | TupleT) or any(x not in wanted for x in point_items(t)):
        kinds = " or ".join(map(show, wanted))
        message = f"`math.{name}` takes the items of a list or tuple of {kinds}, got {show(t)}"
        raise error_at(items, Code.INVALID_ARGUMENT_TYPE, message)
    site.derive(e, f"math.{SPREAD[name]}")
    return FLOAT if name == "hypot" else INT


SPREAD = {name: f"${name}_items" for name in ("hypot", "gcd", "lcm")}
LISTS = {"prod": prod, "fsum": fsum, "dist": dist}


def typed(name: str, site: Site, e: ast.Call, expected: Type | None) -> Type:
    what = f"`math.{name}`"
    if name not in ("isclose", "prod"):
        no_keywords(e)
    if name in SPREAD and len(e.args) == 1 and isinstance(e.args[0], ast.Starred):
        return spread(site, e, name)
    if name in ROUNDING:
        return site.rounded(e, name)
    site.derive(e, f"math.{name}")
    return LISTS[name](site, e, what) if name in LISTS else numeric(site, e, name, what)
