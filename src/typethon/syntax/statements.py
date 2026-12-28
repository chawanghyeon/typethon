import ast
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TypeGuard

from typethon.syntax.astutil import placed, relocated
from typethon.syntax.calls import empty_table
from typethon.syntax.names import attributes_in, plain_names, stored_attributes
from typethon.syntax.walk import Transformer, walk

FROM_ITERATOR = "from_iterator"

LENT = "lent"
FOLLOWED = "followed"


def lend(node: ast.stmt, name: str) -> None:
    vars(node)[LENT] = name


def lent(node: ast.AST) -> str | None:
    return vars(node).get(LENT)


def follow(steps: Sequence[ast.stmt]) -> None:
    for step in steps[1:]:
        vars(step)[FOLLOWED] = steps[0]


def followed(step: ast.stmt) -> ast.stmt | None:
    return vars(step).get(FOLLOWED)


def called_statement(node: ast.stmt) -> ast.Call | None:
    return node.value if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) else None


def replaced_in(body: list[ast.stmt], visitor: Transformer) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in body:
        done = visitor.visit(stmt)
        out += done if isinstance(done, list) else [done]
    return out


def bare_constant(node: ast.AST) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)


def own_statements(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.stmt]:
    return [s for s in function.body if not is_docstring(s)]


def docstring_of(node: ast.stmt) -> str | None:
    text = node.value.value if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) else None
    return text if isinstance(text, str) else None


def is_docstring(node: ast.stmt) -> bool:
    return docstring_of(node) is not None


DOCSTRING = "docstring"


def written_doc(node: ast.AST) -> str | None:
    text = vars(node).get(DOCSTRING)
    return text if isinstance(text, str) else None


def class_docs(tree: ast.Module) -> dict[str, str | None]:
    return {node.name: ast.get_docstring(node, clean=False) for node in tree.body if isinstance(node, ast.ClassDef)}


def python_doc(text: str | None) -> str | None:
    values: dict[str, str | None] = {}
    exec(repr(text), values)
    return values.get("__doc__")


def paired(target: ast.expr, value: ast.expr) -> list[tuple[ast.expr, ast.expr]] | None:
    if not isinstance(target, ast.Tuple) or not isinstance(value, ast.Tuple) or len(target.elts) != len(value.elts):
        return None
    if any(isinstance(e, ast.Starred) for e in [*target.elts, *value.elts]):
        return None
    return list(zip(target.elts, value.elts, strict=True))


def late_value(target: ast.Tuple | ast.List, value: ast.expr | None, part: ast.expr) -> ast.expr | None:
    if not isinstance(value, ast.Tuple) or len(value.elts) != len(target.elts):
        return None
    at = target.elts.index(part)
    given = value.elts[at]
    starred = any(isinstance(e, ast.Starred) for e in [*target.elts, *value.elts])
    if starred or not (isinstance(given, ast.Constant | ast.Lambda) or empty_table(given)):
        return None
    value.elts[at] = placed(ast.Constant(0), given)
    return given


def after_imports(body: list[ast.stmt]) -> int:
    for i, node in enumerate(body):
        if not (is_docstring(node) or isinstance(node, ast.Import | ast.ImportFrom)):
            return i
    return len(body)


def only_name(node: ast.Assign) -> ast.Name:
    target = node.targets[0]
    assert isinstance(target, ast.Name)
    return target


def assigned_call(node: ast.stmt) -> ast.Call | None:
    if isinstance(node, ast.Assign | ast.AnnAssign) and isinstance(node.value, ast.Call):
        return node.value
    return None


def targets_given(nodes: Iterable[ast.AST], value: ast.AST) -> list[ast.expr]:
    return [s.targets[0] for s in nodes if isinstance(s, ast.Assign) and s.value is value and len(s.targets) == 1]


def assigned_targets(node: ast.Assign | ast.AnnAssign) -> list[ast.expr]:
    return node.targets if isinstance(node, ast.Assign) else [node.target]


def unpack_iterator(targets: list[ast.expr]) -> None:
    vars(targets[0])[FROM_ITERATOR] = True


def unpacks_iterator(targets: list[ast.expr]) -> bool:
    return bool(vars(targets[0]).get(FROM_ITERATOR))


def stored_places(targets: Iterable[ast.expr]) -> list[ast.expr]:
    found: list[ast.expr] = []
    for target in targets:
        place = target.value if isinstance(target, ast.Starred) else target
        found += stored_places(place.elts) if isinstance(place, ast.Tuple | ast.List) else [place]
    return found


def assigned_names(node: ast.Assign | ast.AnnAssign) -> list[str]:
    return plain_names(stored_places(assigned_targets(node)))


def assigned_target(node: ast.Assign | ast.AnnAssign) -> ast.expr | None:
    if isinstance(node, ast.AnnAssign):
        return node.target
    return node.targets[0] if len(node.targets) == 1 else None


def undocumented(body: list[ast.stmt]) -> list[ast.stmt]:
    return body[is_docstring(body[0]) :]


def caught_classes(handler: ast.ExceptHandler) -> list[ast.expr]:
    if handler.type is None:
        return []
    return handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]


def catches_missing(handler: ast.ExceptHandler, name: str) -> bool:
    caught = plain_names(caught_classes(handler))
    whole = handler.type is None or "Exception" in caught or "BaseException" in caught
    return "AttributeError" in caught or (whole and any(n.attr == name for n in stored_attributes(handler)))


def asked_by_try(tree: ast.AST, name: str) -> bool:
    tried = [n for n in walk(tree) if isinstance(n, ast.Try) and any(catches_missing(h, name) for h in n.handlers)]
    return any(name in attributes_in(s) for held in tried for s in held.body)


def assigned_value(node: ast.AST) -> ast.expr | None:
    return node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None


def assigned_name(node: ast.AST) -> str | None:
    target = assigned_target(node) if isinstance(node, ast.Assign | ast.AnnAssign) else None
    return target.id if isinstance(target, ast.Name) else None


def assignments(body: list[ast.stmt]) -> dict[str, ast.Assign | ast.AnnAssign]:
    found = [s for s in body if isinstance(s, ast.Assign | ast.AnnAssign)]
    return {name: s for s in found if (name := assigned_name(s)) is not None}


class OwnStatements(Transformer):
    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return node


def stores_part(s: ast.Assign | ast.AnnAssign) -> bool:
    return isinstance(assigned_target(s), ast.Attribute | ast.Subscript)


def yielding(s: ast.AST) -> TypeGuard[ast.Expr]:
    return isinstance(s, ast.Expr) and isinstance(s.value, ast.Yield)


def yielded(s: ast.AST) -> ast.expr | None:
    return s.value.value if yielding(s) and isinstance(s.value, ast.Yield) else None


def is_block(value: object) -> TypeGuard[list[ast.stmt]]:
    return isinstance(value, list) and bool(value) and isinstance(value[0], ast.stmt)


@dataclass(frozen=True)
class Stored:
    statement: ast.stmt
    target: ast.expr
    keys: list[ast.expr]
    appended: bool


def insert_at(tree: ast.Module) -> int:
    index = 0
    for node in tree.body:
        if not (is_docstring(node) or (isinstance(node, ast.ImportFrom) and node.module == "__future__")):
            break
        index += 1
    return index


def insert_located(tree: ast.Module, start: int, made: Sequence[ast.stmt], at: ast.AST) -> None:
    tree.body[start:start] = [relocated(n, at) for n in made]


def only_returned(body: list[ast.stmt]) -> ast.expr | None:
    return body[0].value if len(body) == 1 and isinstance(body[0], ast.Return) else None
