import ast
from collections.abc import Callable
from dataclasses import dataclass, replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.natives import built
from typethon.middle.near_names import near_name
from typethon.middle.program import Param, ParamKind, Taken, Taking, positional_params, taken_from
from typethon.middle.types import ListT, TupleT, Type
from typethon.syntax.arguments import Bound, Mismatch, MismatchKind, Parameters, bind, missing_argument
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.made_names import MARK
from typethon.syntax.new_nodes import called, called_method, conjunction, constant_list, loaded, store_name
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import walk

CLASH = "$clash"
SPREAD = "$spread"
CLASH_SOURCE = """
def ttw__clash(key: str, positional: list[str], named: list[str], names: list[str]) -> bool:
    what, method = names
    if key in positional:
        raise TypeError(f"{method} got multiple values for argument '{key}'")
    if key in named:
        raise TypeError(f"{what} got multiple values for keyword argument '{key}'")
    return False


def ttw__listed(names: list[str]) -> str:
    shown = [repr(name) for name in names]
    if len(shown) < 3:
        return " and ".join(shown)
    return ", ".join(shown[:-1]) + ", and " + shown[-1]


def ttw__spread(
    keys: list[str], given: list[list[str]], known: list[str], lacking: list[list[str]], any_key: bool, names: list[str]
) -> bool:
    what, method = names
    for key in keys:
        if key in given[1]:
            raise TypeError(f"{what} got multiple values for keyword argument '{key}'")
    for key in keys:
        if key in given[0]:
            raise TypeError(f"{method} got multiple values for argument '{key}'")
        if not any_key and key not in known:
            raise TypeError(f"{method} got an unexpected keyword argument '{key}'")
    for kind, wanted in zip(["positional", "keyword-only"], lacking, strict=True):
        left = [name for name in wanted if name not in keys]
        if left:
            count = f"{len(left)} required {kind} argument{'' if len(left) == 1 else 's'}"
            raise TypeError(f"{method} missing {count}: {ttw__listed(left)}")
    return True
"""


def spreads_keywords(tree: ast.Module) -> bool:
    return any(isinstance(n, ast.Call) and any(kw.arg is None for kw in n.keywords) for n in walk(tree))


def lower_keywords(tree: ast.Module) -> None:
    if spreads_keywords(tree):
        index = after_imports(tree.body)
        tree.body[index:index] = built(CLASH_SOURCE, anchor_of(tree.body))


def spread_arguments(
    e: ast.Call, held: Callable[[ast.expr], Type | None], copied: Callable[[ast.expr], ast.expr]
) -> None:
    out: list[ast.expr] = []
    for a in e.args:
        t = held(a.value) if isinstance(a, ast.Starred) else None
        if isinstance(a, ast.Starred) and type(t) is TupleT:
            parts = [a.value if i == 0 else copied(a.value) for i in range(len(t.elems))]
            out += [placed(ast.Subscript(v, placed(ast.Constant(i), a), ast.Load()), a) for i, v in enumerate(parts)]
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
    if any(name.startswith(MARK) for name in wanted.required):
        message = f"a program does not make {what} itself; its library returns one"
        help_text = help_only("call the function of the library that returns one")
        return error_at(e, Code.INVALID_ARGUMENTS, message, help_text)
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
    near = near_name(found.name, wanted.names) if found.kind is MismatchKind.UNKNOWN else None
    fix = None if near is None else help_only(f"did you mean `{near}`?")
    return error_at(found.at, Code.INVALID_ARGUMENTS, messages[found.kind], fix)


def matched_call(e: ast.Call, wanted: Parameters, what: str) -> Bound:
    found = bind(e, wanted)
    if isinstance(found, Mismatch):
        raise mismatch_error(e, wanted, found, what)
    return found


@dataclass
class Hidden:
    fresh: Callable[[], object]
    taken: dict[str, Taken]


def callee_names(name: str, module: str) -> tuple[str, str]:
    return f"{module}.{name.removesuffix('.__init__').removesuffix('.__new__')}()", f"{name}()"


@dataclass
class Given:
    positional: list[str]
    named: list[str]
    names: tuple[str, str]


def checked_spread(value: ast.expr, given: Given, hidden: Hidden) -> ast.expr:
    positional, named = given.positional, given.named
    if isinstance(value, ast.DictComp) or (not positional and not named):
        return value
    if not isinstance(value, ast.Name | ast.Attribute):
        raise unnamed_spread(value)
    names = [constant_list(positional, value), constant_list(named, value), constant_list(list(given.names), value)]
    return items_where(value, lambda key: called(CLASH, [key, *names], value), hidden)


def unnamed_spread(value: ast.expr) -> CompileError:
    return error_at(
        value,
        Code.UNSUPPORTED_SYNTAX,
        "a `**` argument next to other keywords or named parameters is a variable or a field",
        help_only("assign it to a variable first"),
    )


def items_where(value: ast.expr, left_out: Callable[[ast.expr], ast.expr], hidden: Hidden) -> ast.expr:
    key, item = f"$k{hidden.fresh()}", f"$v{hidden.fresh()}"
    hidden.taken[item] = taken_from(value, value, Taking.DICTS)
    items = placed(ast.Call(placed(ast.Attribute(value, "items", ast.Load()), value), [], []), value)
    target = placed(ast.Tuple([store_name(key, value), store_name(item, value)], ast.Store()), value)
    kept = placed(ast.UnaryOp(ast.Not(), left_out(loaded(key, value))), value)
    return placed(
        ast.DictComp(loaded(key, value), loaded(item, value), [ast.comprehension(target, items, [kept], 0)]), value
    )


@dataclass
class Spread:
    value: ast.expr
    read: Callable[[], ast.expr]
    default: Callable[[ast.expr], ast.expr]
    names: tuple[str, str]


def loose_params(e: ast.Call, params: list[Param]) -> list[Param]:
    before = {p.name for p in positional_params(params)[: len(e.args)]}
    given = before | {kw.arg for kw in e.keywords}
    packed = (ParamKind.PACKED, ParamKind.KWARGS)
    return [p for p in params if p.name not in given and p.kind not in packed and not p.only]


def checked_keys(e: ast.Call, params: list[Param], loose: list[Param], spread: Spread, hidden: Hidden) -> ast.expr:
    at = spread.value
    key = f"$k{hidden.fresh()}"
    loop = ast.comprehension(store_name(key, at), spread.read(), [], 0)
    given = [
        [p.name for p in positional_params(params)[: len(e.args)] if not p.only],
        [kw.arg for kw in e.keywords if kw.arg is not None],
    ]
    needed = [p for p in loose if p.default is None]
    lacking = [[p.name for p in needed if p.kind is kind] for kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD)]
    arguments = [
        placed(ast.ListComp(loaded(key, at), [loop]), at),
        lists_of(given, at),
        constant_list([p.name for p in loose], at),
        lists_of(lacking, at),
        placed(ast.Constant(takes_keywords(params)), at),
        constant_list(list(spread.names), at),
    ]
    return called(SPREAD, arguments, at)


def item_of(spread: Spread, name: str) -> ast.expr:
    key = placed(ast.Constant(name), spread.value)
    return placed(ast.Subscript(spread.read(), key, ast.Load()), spread.value)


def spread_over(e: ast.Call, params: list[Param], loose: list[Param], spread: Spread, hidden: Hidden) -> None:
    at = spread.value
    tests = [checked_keys(e, params, loose, spread, hidden)]
    filled = []
    for p in loose:
        value = other = item_of(spread, p.name)
        if p.default is not None:
            other = spread.default(p.default)
            tests.append(placed(ast.Compare(placed(ast.Constant(p.name), at), [ast.In()], [spread.read()]), at))
        elif tests:
            other = item_of(spread, p.name)
        if tests:
            value = placed(ast.IfExp(conjunction(tests, at), value, other), at)
        filled.append(ast.keyword(p.name, value))
        tests = []
    if takes_keywords(params):
        names = [p.name for p in loose]
        filled.append(ast.keyword(None, items_where(spread.read(), lambda key: is_one_of(key, names, at), hidden)))
    place = next(i for i, kw in enumerate(e.keywords) if kw.value is at)
    e.keywords = [*e.keywords[:place], *filled, *e.keywords[place + 1 :]]


def lists_of(names: list[list[str]], at: ast.AST) -> ast.expr:
    return placed(ast.List([constant_list(held, at) for held in names], ast.Load()), at)


def is_one_of(key: ast.expr, names: list[str], at: ast.AST) -> ast.expr:
    return placed(ast.Compare(key, [ast.In()], [constant_list(names, at)]), at)


def keyword_binding(e: ast.Call, params: list[Param], what: str, names: tuple[str, str], hidden: Hidden) -> Bound:
    wanted = parameters_of(params)
    by_position = [n for n in wanted.by_position[: len(e.args)] if n not in wanted.only]
    by_keyword = [kw.arg for kw in e.keywords if kw.arg is not None]
    free = [n for n in wanted.names if n not in wanted.only and n not in by_position]
    found = matched_call(e, replace(wanted, required=()), what)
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
        given = Given(by_position, by_keyword, names)
        values.append(checked_spread(kw.value, given, hidden) if spreads else kw.value)
    rest = next(p for p in params if p.kind is ParamKind.KWARGS)
    found.given[rest.name] = placed(ast.Dict(keys, values), e)
    lacking = missing_argument(e, found.given, wanted.required)
    if lacking is not None:
        raise mismatch_error(e, wanted, lacking, what)
    return found
