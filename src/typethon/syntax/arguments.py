import ast
from collections.abc import Iterable, Mapping, Sequence
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.syntax.astutil import is_none, placed, starred

Given = TypeVar("Given")


def given_arguments(node: ast.Call, params: Sequence[str], label: str) -> dict[str, ast.expr]:
    found = dict(zip(params, node.args, strict=False))
    if len(node.args) > len(params) or starred(node.args):
        raise error_at(node, Code.INVALID_ARGUMENTS, f"`{label}` takes at most {len(params)} arguments")
    for kw in node.keywords:
        if kw.arg is None:
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"`{label}` takes its arguments written out, not `**`")
        if kw.arg not in params or kw.arg in found:
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"`{label}` has no parameter `{kw.arg}` to give here")
        found[kw.arg] = kw.value
    return found


def by_position(params: Iterable[tuple[ast.arg, ast.expr | None]], given: Iterable[Given]) -> dict[str, Given]:
    return dict(zip([param.arg for param, _ in params], given, strict=False))


def with_defaults(
    given: Mapping[str, ast.expr] | Mapping[str | None, ast.expr],
    defaults: Mapping[str, str | int | None],
    at: ast.AST,
) -> dict[str, ast.expr]:
    return {name: given.get(name) or placed(ast.Constant(value), at) for name, value in defaults.items()}


def second_of_two(call: ast.Call) -> ast.expr | None:
    return call.args[1] if len(call.args) == 2 else None


def defaults_to_none(call: ast.Call) -> bool:
    default = second_of_two(call)
    return default is not None and is_none(default)
