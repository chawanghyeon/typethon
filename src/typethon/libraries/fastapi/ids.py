import ast
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.fastapi.params import Function
from typethon.libraries.fastapi.web_model import Route, path_format
from typethon.syntax.astutil import source_text
from typethon.syntax.compile_time import STRING_METHODS, evaluated, single_return, unknown_part

ROUTE_ATTRIBUTES = ("name", "path", "path_format", "tags", "summary", "operation_id", "methods", "deprecated")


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


def returned_expression(function: Function) -> tuple[str, ast.expr]:
    found = single_return(function)
    if found is None:
        raise error_at(
            function,
            Code.UNSUPPORTED_SYNTAX,
            f"`{function.name}` is run when the program is compiled, so it takes the route and is one `return`",
            help_only('write `return f"{route.tags[0]}-{route.name}"`'),
        )
    return found


def checked(e: ast.expr, parameter: str, function: Function) -> None:
    node = unknown_part(e, (parameter, "str"), (*ROUTE_ATTRIBUTES, *STRING_METHODS))
    if node is None:
        return
    text = f"{parameter}.{node.attr}" if isinstance(node, ast.Attribute) else source_text(node)
    raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{text}` is not known when `{function.name}` runs")


def evaluated_id(function: Function, route: Route) -> str:
    parameter, expression = returned_expression(function)
    checked(expression, parameter, function)
    try:
        found = evaluated(expression, {"str": str}, {parameter: view_of(route)})
    except (ArithmeticError, LookupError, TypeError, ValueError, AttributeError) as e:
        raise error_at(function, Code.INVALID_CALL, f"`{function.name}` fails for `{route.name}`: {e}") from e
    if not isinstance(found, str):
        kind = type(found).__name__
        raise error_at(expression, Code.INVALID_RETURN_TYPE, f"`{function.name}` gives text, not {kind}")
    return found
