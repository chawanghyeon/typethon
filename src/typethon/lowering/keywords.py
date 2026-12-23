import ast
from collections.abc import Callable
from dataclasses import dataclass, replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.natives import built
from typethon.middle.program import Param, ParamKind, Taken, Taking, positional_params, taken_from
from typethon.middle.types import ListT, TupleT, Type
from typethon.syntax.arguments import Bound, Mismatch, MismatchKind, Parameters, bind, missing_argument
from typethon.syntax.astutil import after_imports, anchor_of, called, called_method, constant_list, loaded, placed
from typethon.syntax.walk import walk

CLASH = "$clash"
CLASH_SOURCE = """
def ttw__clash(key: str, positional: list[str], named: list[str], what: str) -> bool:
    if key in positional:
        raise TypeError(f"{what} got multiple values for argument '{key}'")
    if key in named:
        raise TypeError(f"__main__.{what} got multiple values for keyword argument '{key}'")
    return False
"""


def spreads_keywords(tree: ast.Module) -> bool:
    return any(isinstance(n, ast.Call) and any(kw.arg is None for kw in n.keywords) for n in walk(tree))


def lower_keywords(tree: ast.Module) -> None:
    if spreads_keywords(tree):
        index = after_imports(tree.body)
        tree.body[index:index] = built(CLASH_SOURCE, anchor_of(tree.body))


def spread_arguments(e: ast.Call, held: Callable[[ast.Name], Type | None]) -> None:
    out: list[ast.expr] = []
    for a in e.args:
        t = held(a.value) if isinstance(a, ast.Starred) and isinstance(a.value, ast.Name) else None
        if isinstance(a, ast.Starred) and type(t) is TupleT:
            out += [
                placed(ast.Subscript(a.value, placed(ast.Constant(i), a), ast.Load()), a) for i in range(len(t.elems))
            ]
        elif isinstance(a, ast.Starred) and type(t) is ListT:
            made = called("tuple", [called_method(a.value, "copy", [], a)], a)
            out.append(placed(ast.Starred(made, ast.Load()), a))
        else:
            out.append(a)
    e.args = out


def takes_keywords(params: list[Param]) -> bool:
    return any(p.kind is ParamKind.KWARGS for p in params)


def parameters_of(params: list[Param]) -> Parameters:
    positional = [p.name for p in positional_params(params)]
    by_keyword = [p.name for p in params if p.kind is ParamKind.KEYWORD]
    names = [*positional, *by_keyword]
    return Parameters(
        names,
        len(positional),
        required=[p.name for p in params if p.default is None and p.name in names],
        only=[p.name for p in params if p.only],
        takes_extra=any(p.kind is ParamKind.PACKED for p in params),
        takes_keywords=takes_keywords(params),
    )


def mismatch_error(e: ast.Call, wanted: Parameters, found: Mismatch, what: str) -> CompileError:
    if found.kind is MismatchKind.TOO_MANY:
        message = f"{what} takes {len(wanted.by_position)} positional argument(s), got {len(e.args)}"
        return error_at(found.at, Code.INVALID_ARGUMENTS, message, help_only("pass the rest by keyword"))
    if found.kind is MismatchKind.SPREAD:
        message = "`**` in a call fills only a `**kwargs` parameter, and this one has none"
        return error_at(found.at, Code.UNSUPPORTED_SYNTAX, message)
    messages = {
        MismatchKind.UNKNOWN: f"{what} has no parameter `{found.name}`",
        MismatchKind.TWICE: f"{what} got two values for `{found.name}`",
        MismatchKind.MISSING: f"{what} is missing argument `{found.name}`",
    }
    return error_at(found.at, Code.INVALID_ARGUMENTS, messages[found.kind])


def matched_call(e: ast.Call, wanted: Parameters, what: str) -> Bound:
    found = bind(e, wanted)
    if isinstance(found, Mismatch):
        raise mismatch_error(e, wanted, found, what)
    return found


@dataclass
class Hidden:
    fresh: Callable[[], object]
    taken: dict[str, Taken]


@dataclass
class Given:
    positional: list[str]
    named: list[str]
    what: str


def checked_spread(value: ast.expr, given: Given, hidden: Hidden) -> ast.expr:
    positional, named = given.positional, given.named
    if not positional and not named:
        return value
    if not isinstance(value, ast.Name | ast.Attribute):
        raise error_at(
            value,
            Code.UNSUPPORTED_SYNTAX,
            "a `**` argument next to other keywords or named parameters is a variable or a field",
            help_only("assign it to a variable first"),
        )
    key, item = f"$k{hidden.fresh()}", f"$v{hidden.fresh()}"
    hidden.taken[item] = taken_from(value, value, Taking.DICTS)
    items = placed(ast.Call(placed(ast.Attribute(value, "items", ast.Load()), value), [], []), value)
    clash = placed(
        ast.Call(
            loaded(CLASH, value),
            [
                loaded(key, value),
                constant_list(positional, value),
                constant_list(named, value),
                placed(ast.Constant(given.what), value),
            ],
            [],
        ),
        value,
    )
    target = placed(
        ast.Tuple([placed(ast.Name(key, ast.Store()), value), placed(ast.Name(item, ast.Store()), value)], ast.Store()),
        value,
    )
    loop = ast.comprehension(target, items, [placed(ast.UnaryOp(ast.Not(), clash), value)], 0)
    return placed(ast.DictComp(loaded(key, value), loaded(item, value), [loop]), value)


def last_given(e: ast.Call, names: list[str]) -> ast.Call:
    last = {kw.arg: kw for kw in e.keywords}
    kept = [kw for kw in e.keywords if kw.arg not in names or last[kw.arg] is kw]
    return placed(ast.Call(e.func, e.args, kept), e)


def keyword_binding(e: ast.Call, params: list[Param], what: str, name: str, hidden: Hidden) -> Bound:
    wanted = parameters_of(params)
    by_position = [n for n in wanted.by_position[: len(e.args)] if n not in wanted.only]
    by_keyword = [kw.arg for kw in e.keywords if kw.arg is not None]
    free = [n for n in wanted.names if n not in wanted.only and n not in by_position]
    found = matched_call(last_given(e, free), replace(wanted, required=()), what)
    spread = [kw.value for kw in found.keywords if kw.arg is None]
    if len(spread) > 1:
        raise error_at(spread[1], Code.UNSUPPORTED_SYNTAX, "a call takes one `**` argument")
    loose = [n for n in free if n not in found.given]
    if spread and loose:
        raise error_at(
            spread[0],
            Code.INVALID_ARGUMENTS,
            f"the keys of `**` may fill `{loose[0]}` of {what}, which only they can tell",
            help_only(f"pass `{loose[0]}` by name"),
        )
    keys: list[ast.expr | None] = []
    values: list[ast.expr] = []
    for kw in found.keywords:
        spreads = kw.arg is None
        keys.append(None if spreads else placed(ast.Constant(kw.arg), kw.value))
        given = Given(by_position, by_keyword, f"{name}()")
        values.append(checked_spread(kw.value, given, hidden) if spreads else kw.value)
    rest = next(p for p in params if p.kind is ParamKind.KWARGS)
    found.given[rest.name] = placed(ast.Dict(keys, values), e)
    lacking = missing_argument(e, found.given, wanted.required)
    if lacking is not None:
        raise mismatch_error(e, wanted, lacking, what)
    return found
