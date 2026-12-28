import ast
import re

from typethon.diagnostics.private_names import as_spelled
from typethon.middle.special import QUALIFIED, stands_in
from typethon.resolve.nested_imports import Renaming
from typethon.resolve.project_rename import unused
from typethon.syntax.annotation_parts import generic_name
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import is_literal
from typethon.syntax.imports import imports_in
from typethon.syntax.names import own_stores
from typethon.syntax.scopes import Scope, binder_name, bound_names, holder, names_inside, scope_table, scopes_in
from typethon.syntax.statements import assigned_value, is_docstring
from typethon.syntax.walk import Transformer, walk

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
KEPT = "kept_in_function"


def made_early(cls: ast.ClassDef) -> set[str]:
    methods = [n for n in cls.body if isinstance(n, FUNCTIONS)]
    later = {n for m in methods for s in m.body for n in walk(s)}
    return {n.id for n in walk(cls) if isinstance(n, ast.Name) and n not in later}


def captured(cls: Scope) -> list[str]:
    assert isinstance(cls.node, ast.ClassDef)
    outside, around = [], cls.parent
    while around is not None and not isinstance(around.node, ast.Module):
        outside.append(around)
        around = around.parent
    held = {name for s in outside if isinstance(s.node, FUNCTIONS) for name in s.sites} - {cls.node.name}
    read = {n.id for s in scopes_in(cls) for n in s.reads if holder(s, n.id) in outside}
    changed = {name for s in scopes_in(cls) for name, node in s.outer.items() if isinstance(node, ast.Nonlocal)}
    return sorted(held & (read | changed | made_early(cls.node)))


def makes_value(node: ast.stmt) -> bool:
    if isinstance(node, (*FUNCTIONS, ast.Pass)) or is_docstring(node):
        return False
    value = assigned_value(node) if isinstance(node, ast.Assign | ast.AnnAssign) else node
    return value is not None and not (isinstance(value, ast.expr) and is_literal(value))


def reason_to_stay(cls: Scope) -> str | None:
    assert isinstance(cls.node, ast.ClassDef)
    name, read = cls.node.name, captured(cls)
    if read:
        return f"`{name}` reads the local `{read[0]}` of the function that defines it"
    if cls.node.decorator_list:
        return f"CPython prints a dataclass of a function with the name of the function before `{name}`"
    if any(map(makes_value, cls.node.body)):
        return f"each call makes the values in the body of `{name}` again"
    return None


def place_for(tree: ast.Module, cls: ast.ClassDef, top: int) -> int:
    needed = made_early(cls)
    given = [i + 1 for i, s in enumerate(tree.body) if names_defined(s) & needed]
    return max([top, *given])


def names_defined(node: ast.stmt) -> set[str]:
    if isinstance(node, (*FUNCTIONS, ast.ClassDef)):
        return {node.name}
    return own_stores(node)


class Quoted(Transformer):
    def __init__(self, name: str, made: str) -> None:
        self.word, self.made = re.compile(rf"\b{name}\b"), made

    def visit_Subscript(self, node: ast.Subscript) -> ast.Subscript:
        if generic_name(node) != "Literal":
            self.generic_visit(node)
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.Constant:
        if isinstance(node.value, str):
            node.value = self.word.sub(self.made, node.value)
        return node


def rename_class(cls: ast.ClassDef, function: ast.FunctionDef | ast.AsyncFunctionDef, made: str) -> None:
    Renaming({cls.name: made}).generic_visit(function)
    for node in walk(function):
        given = node.returns if isinstance(node, FUNCTIONS) else None
        annotation = node.annotation if isinstance(node, ast.arg | ast.AnnAssign) else given
        if annotation is not None:
            Quoted(cls.name, made).visit(annotation)
    cls.name = made


def next_class(tree: ast.Module) -> tuple[Scope, int] | None:
    root = scope_table(tree)
    inside = {node: i for i, s in enumerate(tree.body) for node in walk(s)}
    for scope in scopes_in(root):
        node, around = scope.node, scope.parent
        if not isinstance(node, ast.ClassDef) or around is None or not isinstance(around.node, FUNCTIONS):
            continue
        if len(around.sites[node.name]) > 1:
            reason = f"`{node.name}` is given another value there"
        else:
            reason = reason_to_stay(scope) if node in around.node.body else "it stands in a branch"
        if reason is None:
            return scope, place_for(tree, node, inside[node])
        vars(node)[KEPT] = reason
    return None


def qualified(scope: Scope) -> str:
    node, around = scope.node, scope.parent
    assert isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
    known = vars(node).get(QUALIFIED)
    if known is not None or around is None or isinstance(around.node, ast.Module):
        return known or node.name
    if isinstance(around.node, ast.ClassDef):
        return f"{qualified(around)}.{as_spelled(node.name, around.node.name)}"
    return f"{qualified(around)}.<locals>.{node.name}"


def raise_classes(tree: ast.Module, executable: bool) -> dict[str, str]:
    renames: dict[str, str] = {}
    if not any(isinstance(n, ast.ClassDef) for f in walk(tree) if isinstance(f, FUNCTIONS) for n in f.body):
        return renames
    while (found := next_class(tree)) is not None:
        scope, at = found
        cls, around = scope.node, scope.parent
        assert isinstance(cls, ast.ClassDef) and around is not None and isinstance(around.node, FUNCTIONS)
        name = cls.name
        stands_in(cls, qualified(scope))
        imported = {i.local for i in imports_in(tree)}
        shared = sum(binder_name(n) == name for n in walk(tree)) > 1 or name in bound_names(tree) | imported
        elsewhere = names_inside(tree) | imported | {n.id for n in walk(tree) if isinstance(n, ast.Name)}
        if shared or not executable:
            made = unused(f"_{name}", elsewhere)
            rename_class(cls, around.node, made)
            renames[made] = name
        around.node.body[around.node.body.index(cls)] = placed(ast.Pass(), cls)
        tree.body.insert(at, cls)
    return renames
