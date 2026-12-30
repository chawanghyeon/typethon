import ast
from collections.abc import Iterable, Iterator
from typing import TypeVar

from typethon.diagnostics.errors import INSIDE, inside_library
from typethon.syntax.made_names import parsed
from typethon.syntax.walk import Transformer, Written, copied, walk

N = TypeVar("N", bound=ast.AST)
E = TypeVar("E", bound=ast.expr)


def write_as(node: ast.AST, written: ast.AST) -> None:
    vars(node)["written"] = Written(written)


def side_by_side(tree: ast.AST, twin: ast.AST) -> Iterator[tuple[ast.AST, ast.AST]]:
    return zip(walk(tree), walk(twin), strict=True)


def keep_written(tree: ast.AST, source: ast.AST) -> None:
    for node, written in side_by_side(tree, source):
        if isinstance(node, ast.expr):
            write_as(node, written)


LOOPED = "looped"


def mark_looped(source: ast.AST) -> None:
    for node in walk(source):
        if isinstance(node, ast.For | ast.comprehension):
            vars(node.iter)[LOOPED] = True


def is_looped(node: ast.AST) -> bool:
    return bool(vars(stands_for(node)).get(LOOPED))


HANDED_ON = "handed_on"


def hand_on(node: ast.AST) -> None:
    vars(node)[HANDED_ON] = True


def is_handed_on(node: ast.AST) -> bool:
    return bool(vars(node).get(HANDED_ON))


COROUTINE = "coroutine"
SHARED = "shared"
LAST = "receiver_last"
WHOLE = "whole"
GIVEN = "given_for"
FILLS = "fills"
KEPT = ("written", "file", "rank", SHARED, INSIDE)


def keep_place(made: ast.AST, at: ast.AST, keys: tuple[str, ...] = KEPT) -> None:
    for key in keys:
        if key in vars(at):
            vars(made)[key] = vars(at)[key]


def keep_whole(node: ast.AST) -> None:
    if WHOLE not in vars(node):
        whole = type(node).__new__(type(node))
        vars(whole).update(vars(node))
        vars(node)[WHOLE] = whole


def whole_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.FunctionDef | ast.AsyncFunctionDef:
    whole = vars(node).get(WHOLE)
    return whole if isinstance(whole, ast.FunctionDef | ast.AsyncFunctionDef) else node


def is_coroutine(node: ast.AST) -> bool:
    return bool(vars(node).get(COROUTINE))


class CoroutineNodes(Transformer):
    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.FunctionDef:
        self.generic_visit(node)
        plain = ast.FunctionDef(**{name: getattr(node, name) for name in node._fields})
        vars(plain)[COROUTINE] = True
        keep_place(plain, node, (*KEPT, WHOLE))
        return ast.copy_location(plain, node)


def placed(made: N, at: ast.AST) -> N:
    keep_place(made, at)
    return ast.copy_location(made, at)


LOCATED = (ast.expr, ast.stmt, ast.arg, ast.keyword, ast.alias, ast.excepthandler, ast.pattern)


def relocated(node: N, at: ast.AST) -> N:
    for part in walk(node):
        if isinstance(part, LOCATED):
            placed(part, at)
    return node


def source_at(source: str, at: ast.AST) -> list[ast.stmt]:
    return all_placed(parsed(source), at)


def all_placed(tree: ast.Module, at: ast.AST) -> list[ast.stmt]:
    for part in walk(tree):
        placed(part, at)
    return tree.body


def rank_statements(nodes: Iterable[ast.stmt]) -> None:
    for rank, node in enumerate(nodes):
        for part in walk(node):
            if part._attributes:
                vars(part)["rank"] = rank


def order_of(node: ast.AST) -> tuple[int, int]:
    return getattr(node, "rank", 0), getattr(node, "lineno", 0)


def stands_for(node: ast.AST) -> ast.AST:
    written = vars(node).get("written")
    return written.node if isinstance(written, Written) else node


def put_for(made: N, source: ast.AST) -> N:
    if made is not source:
        vars(made)[GIVEN] = Written(given_for(source))
    return made


def given_for(node: ast.AST) -> ast.AST:
    source = vars(node).get(GIVEN)
    return source.node if isinstance(source, Written) else node


def fill_parameter(target: ast.Name, name: str, func: str) -> ast.Name:
    vars(target)[FILLS] = f"argument `{name}` of `{func}`"
    return target


def filled_parameter(target: ast.AST) -> str | None:
    return vars(target).get(FILLS)


def source_text(node: ast.AST) -> str:
    return ast.unparse(stands_for(node))


COMPOUND = (
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.Compare,
    ast.IfExp,
    ast.Lambda,
    ast.NamedExpr,
    ast.Await,
    ast.Yield,
    ast.YieldFrom,
)


def operand_text(node: ast.AST) -> str:
    text = source_text(node)
    return f"({text})" if isinstance(stands_for(node), COMPOUND) else text


CONVERSIONS = {115: "str", 114: "repr", 97: "ascii"}


class JoinedParts(Transformer):
    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.expr:
        parts = [self.part(value) for value in node.values]
        return ast.Call(ast.Attribute(ast.Constant(""), "join", ast.Load()), [ast.List(parts, ast.Load())], [])

    def part(self, value: ast.expr) -> ast.expr:
        if not isinstance(value, ast.FormattedValue):
            return value
        shown = self.visit(value.value)
        if value.conversion != -1:
            shown = ast.Call(ast.Name(CONVERSIONS[value.conversion], ast.Load()), [shown], [])
        spec = ast.Constant("") if value.format_spec is None else self.visit(value.format_spec)
        return ast.Call(ast.Name("format", ast.Load()), [shown, spec], [])


def tree_text(node: ast.AST) -> str:
    try:
        return ast.unparse(node)
    except ValueError:
        return ast.unparse(JoinedParts().visit(copied(node)))


def parsed_at(text: str, at: ast.AST) -> ast.expr:
    made = ast.parse(text, mode="eval").body
    for node in walk(made):
        keep_place(node, at, ("file", "rank"))
        ast.copy_location(node, at)
    return made


def in_order(names: Iterable[E]) -> list[E]:
    return sorted(names, key=lambda n: (n.lineno, n.col_offset))


def shared_at(node: ast.stmt) -> ast.stmt:
    made = placed(ast.Pass(), node)
    vars(made)[SHARED] = True
    return made


def is_shared(node: ast.AST) -> bool:
    return bool(vars(node).get(SHARED))


def of_compiler(node: ast.AST) -> bool:
    return inside_library(node) or is_shared(node)


def receiver_last(call: ast.Call) -> ast.Call:
    vars(call)[LAST] = True
    return call


def takes_receiver_last(call: ast.Call) -> bool:
    return bool(vars(call).get(LAST))


def in_library(node: ast.AST) -> bool:
    return getattr(node, "lineno", 1) < 0


def anchor_of(body: list[ast.stmt]) -> ast.stmt:
    made = shared_at(body[0] if body else ast.Pass(lineno=1, col_offset=0, end_lineno=1, end_col_offset=0))
    made.lineno = made.end_lineno = 0
    return made
