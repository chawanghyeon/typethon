import ast
from collections.abc import Container, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.syntax.astutil import placed
from typethon.syntax.calls import starred
from typethon.syntax.expressions import is_none

Given = TypeVar("Given")


class MismatchKind(Enum):
    TOO_MANY = "too many"
    MISSING = "missing"
    UNKNOWN = "unknown name"
    TWICE = "given twice"
    SPREAD = "`**` with nothing to take it"


@dataclass(frozen=True)
class Mismatch:
    kind: MismatchKind
    at: ast.expr
    name: str = ""


@dataclass(frozen=True)
class Parameters:
    names: Sequence[str]
    positional: int | None = None
    required: Sequence[str] = ()
    only: Sequence[str] = ()
    takes_extra: bool = False
    takes_keywords: bool = False

    @property
    def by_position(self) -> Sequence[str]:
        return self.names[: self.positional]


@dataclass(frozen=True)
class Bound:
    given: dict[str, ast.expr]
    extra: list[ast.expr]
    keywords: list[ast.keyword]


def missing_argument(call: ast.Call, given: Container[str], required: Iterable[str]) -> Mismatch | None:
    name = next((name for name in required if name not in given), None)
    return None if name is None else Mismatch(MismatchKind.MISSING, call, name)


def bind(call: ast.Call, params: Parameters) -> Bound | Mismatch:
    extra = call.args[len(params.by_position) :]
    if extra and not params.takes_extra:
        return Mismatch(MismatchKind.TOO_MANY, extra[0])
    given = dict(zip(params.by_position, call.args, strict=False))
    keywords: list[ast.keyword] = []
    for i, kw in enumerate(call.keywords):
        if kw.arg is not None and kw.arg in [earlier.arg for earlier in call.keywords[:i]]:
            return Mismatch(MismatchKind.TWICE, kw.value, kw.arg)
        if kw.arg is not None and kw.arg in params.names and kw.arg not in params.only:
            if kw.arg in given:
                return Mismatch(MismatchKind.TWICE, kw.value, kw.arg)
            given[kw.arg] = kw.value
        elif params.takes_keywords:
            keywords.append(kw)
        elif kw.arg is None:
            return Mismatch(MismatchKind.SPREAD, kw.value)
        else:
            return Mismatch(MismatchKind.UNKNOWN, kw.value, kw.arg)
    return missing_argument(call, given, params.required) or Bound(given, extra, keywords)


def given_arguments(node: ast.Call, params: Sequence[str], label: str) -> dict[str, ast.expr]:
    found = bind(node, Parameters(params))
    if starred(node.args) or (isinstance(found, Mismatch) and found.kind is MismatchKind.TOO_MANY):
        raise error_at(node, Code.INVALID_ARGUMENTS, f"`{label}` takes at most {len(params)} arguments")
    if isinstance(found, Bound):
        return found.given
    if found.kind is MismatchKind.SPREAD:
        raise error_at(found.at, Code.INVALID_ARGUMENTS, f"`{label}` takes its arguments written out, not `**`")
    raise error_at(found.at, Code.INVALID_ARGUMENTS, f"`{label}` has no parameter `{found.name}` to give here")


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


def only_positional(a: ast.arguments) -> bool:
    return not (a.vararg or a.kwarg or a.kwonlyargs)


def fixed_parameters(a: ast.arguments) -> list[ast.arg]:
    return [*a.posonlyargs, *a.args, *a.kwonlyargs]


def positional_defaults(a: ast.arguments) -> list[tuple[ast.arg, ast.expr | None]]:
    given = [*a.posonlyargs, *a.args]
    return list(zip(given, [*([None] * (len(given) - len(a.defaults))), *a.defaults], strict=True))


def defaults_by_name(a: ast.arguments) -> dict[str, ast.expr | None]:
    return {p.arg: default for p, default in [*positional_defaults(a), *keyword_defaults(a)]}


def keyword_defaults(a: ast.arguments) -> list[tuple[ast.arg, ast.expr | None]]:
    return list(zip(a.kwonlyargs, a.kw_defaults, strict=True))
