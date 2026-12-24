import ast
import re
from collections.abc import Callable
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.fastapi.web_model import UrlRoute
from typethon.syntax.astutil import placed
from typethon.syntax.calls import keyword_values
from typethon.syntax.expressions import string_literal
from typethon.syntax.new_nodes import called

URL_CALLS = ("url_for", "url_path_for")
PARAM = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)(?::([a-zA-Z_][a-zA-Z0-9_]*))?\}")


@dataclass
class Urls:
    routes: dict[str, list[UrlRoute]]
    root: str
    own: set[str]
    needs: set[str]


def params_of(path: str) -> dict[str, str]:
    return {found.group(1): found.group(2) or "str" for found in PARAM.finditer(path)}


def converted(kind: str, value: ast.expr, at: ast.AST) -> ast.expr:
    if kind == "str":
        return called("$url_text", [called("str", [value], at)], at)
    if kind == "int":
        return called("$url_whole", [called("int", [value], at)], at)
    if kind in ("path", "uuid"):
        return called("str", [value], at)
    raise error_at(
        value,
        Code.UNSUPPORTED_SYNTAX,
        f"a path parameter of the convertor `{kind}` is not supported by `url_for` yet",
        help_only("build the url with an f-string"),
    )


def path_expression(route: UrlRoute, values: dict[str, ast.expr], at: ast.AST) -> ast.expr:
    parts: list[ast.expr] = []
    last = 0
    for found in PARAM.finditer(route.path):
        parts += [placed(ast.Constant(route.path[last : found.start()]), at)] if found.start() > last else []
        parts.append(converted(found.group(2) or "str", values[found.group(1)], at))
        last = found.end()
    parts += [placed(ast.Constant(route.path[last:]), at)] if last < len(route.path) else []
    whole = parts[0]
    for part in parts[1:]:
        whole = placed(ast.BinOp(whole, ast.Add(), part), at)
    return whole


def missing(node: ast.Call, name: str, table: list[UrlRoute], given: set[str]) -> CompileError:
    same = [route for route in table if route.name == name]
    shown = ", ".join(sorted(given)) or "none"
    if same:
        takes = ", ".join(params_of(same[0].path)) or "none"
        message = f"no route named `{name}` takes the path parameters ({shown}); it takes ({takes})"
    else:
        message = f"no route is named `{name}`, so Starlette raises `NoMatchFound`"
    return error_at(node, Code.UNRESOLVED_REFERENCE, message)


def lower_url_call(node: ast.Call, urls: Urls, visit: Callable[[ast.expr], ast.expr]) -> ast.expr | None:
    func = node.func
    if not isinstance(func, ast.Attribute) or func.attr not in URL_CALLS or func.attr in urls.own:
        return None
    holder = func.value
    table = urls.routes.get(urls.root) if func.attr == "url_for" else None
    if func.attr == "url_path_for" and isinstance(holder, ast.Name):
        table = urls.routes.get(holder.id)
    if table is None:
        return None
    name = string_literal(node.args[0]) if len(node.args) == 1 else None
    if name is None or any(k.arg is None for k in node.keywords):
        raise error_at(
            node,
            Code.INVALID_ARGUMENTS,
            f"`{func.attr}` takes the name of a route as a text written out, then its path parameters by name",
        )
    values = keyword_values(node)
    route = next((r for r in table if r.name == name and params_of(r.path).keys() == values.keys()), None)
    if route is None:
        raise missing(node, name, table, {*values})
    urls.needs.add("urls")
    path = path_expression(route, {key: visit(value) for key, value in values.items()}, node)
    if func.attr == "url_path_for":
        return called("$url_path", [path], node)
    return called("$url_of", [visit(holder), path, placed(ast.Constant(route.websocket), node)], node)
