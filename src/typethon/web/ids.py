import ast
import copy
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.web_model import Route, path_format
from typethon.syntax.astutil import own_statements, source_text
from typethon.web.params import Function

ROUTE_ATTRIBUTES = ("name", "path", "path_format", "tags", "summary", "operation_id", "methods", "deprecated")
STRING_METHODS = (
    "lower",
    "upper",
    "title",
    "capitalize",
    "strip",
    "replace",
    "removeprefix",
    "removesuffix",
    "join",
    "split",
)
ALLOWED_NODES = (
    ast.Constant,
    ast.JoinedStr,
    ast.FormattedValue,
    ast.BinOp,
    ast.Add,
    ast.Mod,
    ast.Attribute,
    ast.Subscript,
    ast.Name,
    ast.Call,
    ast.IfExp,
    ast.Compare,
    ast.Eq,
    ast.NotEq,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.UnaryOp,
    ast.Not,
    ast.Tuple,
    ast.List,
    ast.Load,
    ast.Slice,
)


@dataclass(frozen=True)
class RouteView:
    name: str
    path: str
    path_format: str
    tags: list[str]
    summary: str | None
    operation_id: str | None
    methods: set[str]
    deprecated: bool


def view_of(route: Route) -> RouteView:
    return RouteView(
        route.name,
        route.path,
        path_format(route.path),
        list(route.tags),
        route.summary,
        route.operation_id,
        set(route.methods),
        route.deprecated,
    )


def returned_expression(function: Function) -> ast.expr:
    body = own_statements(function)
    only = body[0] if len(body) == 1 else None
    if not isinstance(only, ast.Return) or only.value is None or len(function.args.args) != 1:
        raise error_at(
            function,
            Code.UNSUPPORTED_SYNTAX,
            f"`{function.name}` is run when the program is compiled, so it takes the route and is one `return`",
            help_only('write `return f"{route.tags[0]}-{route.name}"`'),
        )
    return only.value


def unknown(node: ast.AST, text: str, function: Function) -> CompileError:
    return error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{text}` is not known when `{function.name}` runs")


def checked(e: ast.expr, parameter: str, function: Function) -> None:
    for node in ast.walk(e):
        if not isinstance(node, ALLOWED_NODES):
            raise unknown(node, source_text(node), function)
        if isinstance(node, ast.Name) and node.id not in (parameter, "str"):
            raise unknown(node, node.id, function)
        if isinstance(node, ast.Attribute) and node.attr not in (*ROUTE_ATTRIBUTES, *STRING_METHODS):
            raise unknown(node, f"{parameter}.{node.attr}", function)


def evaluated_id(function: Function, route: Route) -> str:
    expression = returned_expression(function)
    parameter = function.args.args[0].arg
    checked(expression, parameter, function)
    code = compile(ast.fix_missing_locations(ast.Expression(copy.deepcopy(expression))), function.name, "eval")
    try:
        found = eval(code, {"__builtins__": {"str": str}}, {parameter: view_of(route)})
    except (LookupError, TypeError, ValueError, AttributeError) as e:
        raise error_at(function, Code.INVALID_CALL, f"`{function.name}` fails for `{route.name}`: {e}") from e
    if not isinstance(found, str):
        kind = type(found).__name__
        raise error_at(expression, Code.INVALID_RETURN_TYPE, f"`{function.name}` gives text, not {kind}")
    return found
