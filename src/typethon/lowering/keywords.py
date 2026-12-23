import ast
from collections.abc import Callable
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.natives import built
from typethon.middle.program import Param, ParamKind, Taken, Taking, positional_params, taken_from
from typethon.middle.types import ListT, TupleT, Type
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


def given_twice(kw: ast.keyword, what: str) -> CompileError:
    return error_at(kw.value, Code.INVALID_ARGUMENTS, f"{what} got two values for `{kw.arg}`")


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


def keyword_binding(e: ast.Call, params: list[Param], what: str, name: str, hidden: Hidden) -> dict[str, ast.expr]:
    rest = next(p for p in params if p.kind is ParamKind.KWARGS)
    positional = positional_params(params)
    keyworded = [p.name for p in params if p.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD) and not p.only]
    given: dict[str, ast.expr] = dict(zip((p.name for p in positional), e.args, strict=False))
    by_position = [p.name for p in positional[: len(e.args)] if not p.only]
    entries: list[tuple[str | None, ast.expr]] = []
    by_keyword: list[str] = []
    for kw in e.keywords:
        if kw.arg is not None and kw.arg in keyworded:
            if kw.arg in by_position:
                raise given_twice(kw, what)
            given[kw.arg] = kw.value
        else:
            entries.append((kw.arg, kw.value))
        by_keyword += [kw.arg] if kw.arg is not None else []
    spread = [value for key, value in entries if key is None]
    if len(spread) > 1:
        raise error_at(spread[1], Code.UNSUPPORTED_SYNTAX, "a call takes one `**` argument")
    loose = [n for n in keyworded if n not in given]
    if spread and loose:
        raise error_at(
            spread[0],
            Code.INVALID_ARGUMENTS,
            f"the keys of `**` may fill `{loose[0]}` of {what}, which only they can tell",
            help_only(f"pass `{loose[0]}` by name"),
        )
    keys: list[ast.expr | None] = []
    values: list[ast.expr] = []
    for key, value in entries:
        keys.append(None if key is None else placed(ast.Constant(key), value))
        values.append(
            checked_spread(value, Given(by_position, by_keyword, f"{name}()"), hidden) if key is None else value
        )
    given[rest.name] = placed(ast.Dict(keys, values), e)
    return given
