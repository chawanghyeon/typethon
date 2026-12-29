import ast
from collections.abc import Iterator

from typethon.diagnostics.errors import Edit, replaced
from typethon.syntax.expressions import dotted_name
from typethon.syntax.names import identifiers
from typethon.syntax.scopes import global_names, names_inside, parameter_names
from typethon.syntax.typed_before import assigned_once
from typethon.syntax.walk import own_nodes, walk

CAST = "cast"
NOT_A_TYPE = "object"
TYPE_VARIABLES = ("TypeVar", "typing.TypeVar")
SINGLE = (ast.Name, ast.Attribute, ast.Subscript, ast.Call, ast.Constant, ast.List, ast.Dict, ast.Set)
ENCLOSED = (ast.NamedExpr, ast.Yield, ast.YieldFrom)


def cast_in(e: ast.expr | None) -> ast.Call | None:
    if not isinstance(e, ast.Call) or not isinstance(e.func, ast.Name) or e.func.id != CAST:
        return None
    whole = len(e.args) == 2 and not e.keywords and not any(isinstance(a, ast.Starred) for a in e.args)
    return e if whole else None


def makes_type_variable(e: ast.expr) -> bool:
    return isinstance(e, ast.Call) and dotted_name(e.func) in TYPE_VARIABLES


def type_variables(tree: ast.Module) -> set[str]:
    made = [s for s in tree.body if isinstance(s, ast.Assign) and makes_type_variable(s.value)]
    return {t.id for s in made for t in s.targets if isinstance(t, ast.Name)}


def value_text(source: str, value: ast.expr) -> str:
    text = ast.get_source_segment(source, value) or ""
    return f"({text})" if "\n" in text or isinstance(value, ENCLOSED) else text


def names_from_outside(scope: ast.AST) -> set[str]:
    nodes = own_nodes(scope)
    given = parameter_names(scope.args) if isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef) else set[str]()
    return given | global_names(nodes) | global_names(nodes, ast.Nonlocal)


def typed_target(scope: ast.AST, s: ast.Assign) -> ast.Name | None:
    target = s.targets[0]
    if not isinstance(target, ast.Name) or target.id in names_from_outside(scope):
        return None
    return target if assigned_once(scope, target.id) is target else None


class Claims:
    def __init__(self, source: str) -> None:
        self.source, self.tree = source, ast.parse(source)
        self.open = {NOT_A_TYPE, *type_variables(self.tree)}

    def closed(self, call: ast.Call) -> bool:
        return self.open.isdisjoint(identifiers(ast.get_source_segment(self.source, call.args[0]) or ""))

    def taken_out(self, scope: ast.AST, s: ast.AST) -> tuple[ast.Call, list[Edit]] | None:
        call = cast_in(s.value) if isinstance(s, ast.Return | ast.Assign | ast.AnnAssign) else None
        if call is None or not self.closed(call):
            return None
        edits = [replaced(call, value_text(self.source, call.args[1]))]
        if isinstance(s, ast.Return):
            return (call, edits) if getattr(scope, "returns", None) is not None else None
        if isinstance(s, ast.Assign):
            target = typed_target(scope, s)
            if target is None:
                return None
            written = ast.get_source_segment(self.source, call.args[0])
            edits.append(replaced(target, f"{target.id}: {written}"))
        return call, edits

    def found(self) -> Iterator[tuple[ast.Call, list[Edit]]]:
        functions = [n for n in walk(self.tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
        for scope in (self.tree, *functions):
            for s in own_nodes(scope):
                taken = self.taken_out(scope, s)
                if taken is not None:
                    yield taken


def left_out(source: str, call: ast.Call) -> Edit:
    value = call.args[1]
    text = value_text(source, value)
    return replaced(call, text if isinstance(value, SINGLE) or text.startswith("(") else f"({text})")


def without_casts(source: str) -> tuple[tuple[Edit, ...], bool]:
    claims = Claims(source)
    found = list(claims.found())
    named = {n for n in walk(claims.tree) if isinstance(n, ast.Name) and n.id == CAST}
    calls = [call for n in walk(claims.tree) if isinstance(n, ast.Call) and (call := cast_in(n)) is not None]
    nested = any(
        cast_in(n) is not None for call in calls for a in call.args for n in walk(a) if isinstance(n, ast.expr)
    )
    if nested or CAST in names_inside(claims.tree) or {call.func for call in calls} != named:
        return (), False
    told = {call for call, _ in found}
    rest = [left_out(source, call) for call in calls if call not in told]
    return (*(edit for _, edits in found for edit in edits), *rest), not rest
