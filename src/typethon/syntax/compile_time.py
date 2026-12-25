import ast
from collections.abc import Collection, Mapping

from typethon.syntax.names import free_attribute, free_name
from typethon.syntax.statements import own_statements
from typethon.syntax.walk import copied, walk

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
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Attribute,
    ast.Subscript,
    ast.Name,
    ast.Call,
    ast.IfExp,
    ast.Compare,
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Is,
    ast.IsNot,
    ast.In,
    ast.NotIn,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.UnaryOp,
    ast.Not,
    ast.USub,
    ast.Tuple,
    ast.List,
    ast.Load,
    ast.Store,
    ast.Slice,
    ast.ListComp,
    ast.GeneratorExp,
    ast.comprehension,
)


def single_return(function: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, ast.expr] | None:
    body, params = own_statements(function), function.args.args
    only = body[0] if len(body) == 1 else None
    if not isinstance(only, ast.Return) or only.value is None or len(params) != 1:
        return None
    return params[0].arg, only.value


def unknown_part(e: ast.expr, names: Collection[str], attributes: Collection[str]) -> ast.AST | None:
    for node in walk(e):
        if not isinstance(node, ALLOWED_NODES):
            return node
        if free_name(node, names) or free_attribute(node, attributes):
            return node
    return None


def evaluated(e: ast.expr, builtins: Mapping[str, object], values: Mapping[str, object]) -> object:
    code = compile(ast.fix_missing_locations(ast.Expression(copied(e))), "<typethon>", "eval")
    return eval(code, {"__builtins__": dict(builtins), **values})
