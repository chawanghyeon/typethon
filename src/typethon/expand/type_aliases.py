import ast
from collections import Counter
from collections.abc import Container

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.library import Libraries
from typethon.middle.types import PRIMS
from typethon.syntax.annotation_parts import carries_metadata, type_names, unquoted
from typethon.syntax.astutil import relocated, write_as
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import named
from typethon.syntax.scopes import Shadowing, global_names
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import constant, declared_alias, is_type_form
from typethon.validate.exports import bound_by

Aliases = dict[str, ast.expr]


def written_aliases(tree: ast.Module, known: set[str], errors: Diagnostics) -> Aliases:
    found: Aliases = {}
    for node in tree.body:
        with errors.within():
            declared, assigned = declared_alias(node), constant(node)
            if declared is not None and not declared[2]:
                found[declared[0]] = unquoted(declared[1])
            elif assigned is not None and isinstance(node, ast.Assign) and is_type_form(node.value, known | set(found)):
                found[assigned[0]] = node.value
    return found


def closed(found: Aliases) -> Aliases:
    left, done = dict(found), Aliases()
    while ready := [name for name, value in left.items() if not type_names(value) & set(left)]:
        done |= {name: left.pop(name) for name in ready}
    return done


class AliasWriter(Transformer):
    def __init__(self, aliases: Aliases) -> None:
        self.aliases = aliases

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if not named(node, self.aliases):
            return node
        made: ast.expr = self.visit(copied(self.aliases[node.id]))
        return relocated(made, node)

    def annotation(self, ann: ast.expr) -> ast.expr:
        if not type_names(ann) & set(self.aliases):
            return ann
        before = copied(ann)
        made: ast.expr = self.visit(unquoted(ann))
        write_as(made, before)
        return made


def write_aliases(stmt: ast.stmt, written: AliasWriter) -> None:
    for node in walk(stmt):
        if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation is not None:
            node.annotation = written.annotation(node.annotation)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns is not None:
            node.returns = written.annotation(node.returns)


def names_classes(value: ast.expr, known: Container[str]) -> bool:
    parts = value.elts if isinstance(value, ast.Tuple) and value.elts else [value]
    return all(named(part, known) for part in parts)


def class_aliases(tree: ast.Module, given: set[str]) -> Aliases:
    times = Counter(name for stmt in tree.body for name in bound_by(stmt))
    known = {name for name in given if name not in times}
    once = {name for name, count in times.items() if count == 1} - global_names(walk(tree))
    found: Aliases = {}
    for stmt in tree.body:
        assigned = constant(stmt) if isinstance(stmt, ast.Assign) else None
        if isinstance(stmt, ast.ClassDef) and stmt.name in once:
            known.add(stmt.name)
        elif assigned is not None and assigned[0] in once and names_classes(assigned[1].value, {*known, *found}):
            found[assigned[0]] = assigned[1].value
    return found


class ClassWriter(Shadowing):
    def __init__(self, aliases: Aliases) -> None:
        super().__init__()
        self.aliases = aliases

    def visit_Name(self, node: ast.Name) -> ast.expr:
        name = self.visible(node, self.aliases) if isinstance(node.ctx, ast.Load) else None
        if name is None:
            return node
        made: ast.expr = relocated(self.visit(copied(self.aliases[name])), node)
        write_as(made, node)
        return made

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        node.bases = [self.visit(base) for base in node.bases]
        node.decorator_list = [self.visit(part) for part in node.decorator_list]
        node.keywords = [self.visit(part) for part in node.keywords]
        own = {name for item in node.body for name in bound_by(item)}
        for item in node.body:
            self.hidden.append(set() if defines(item) else own)
            self.visit(item)
            self.hidden.pop()
        return node


def write_classes(tree: ast.Module, aliases: Aliases) -> None:
    if not aliases:
        return
    ClassWriter(aliases).visit(tree)
    dropped = {name for name, value in aliases.items() if not named(value, PRIMS)}
    tree.body = [s for s in tree.body if not (isinstance(s, ast.Assign) and dropped.intersection(bound_by(s)))]


def expand_type_aliases(tree: ast.Module, errors: Diagnostics, libraries: Libraries) -> None:
    classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    found = written_aliases(tree, {*PRIMS, *libraries.types, *libraries.hidden, *classes}, errors)
    plain = {name: value for name, value in found.items() if name not in classes and not carries_metadata(value)}
    aliases = closed(plain)
    for node in tree.body if aliases else []:
        with errors.within():
            write_aliases(node, AliasWriter(aliases))
    write_classes(tree, class_aliases(tree, {*PRIMS, *libraries.exceptions}))
