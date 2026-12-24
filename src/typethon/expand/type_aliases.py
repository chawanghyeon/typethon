import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.library import Libraries
from typethon.middle.types import PRIMS
from typethon.syntax.annotation_parts import carries_metadata
from typethon.syntax.astutil import named, relocated, type_names, unquoted, write_as
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import constant, declared_alias, is_type_form

Aliases = dict[str, ast.expr]


def written_aliases(tree: ast.Module, known: set[str]) -> Aliases:
    found: Aliases = {}
    for node in tree.body:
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


def write_aliases(tree: ast.Module, written: AliasWriter) -> None:
    for node in walk(tree):
        if isinstance(node, ast.arg | ast.AnnAssign) and node.annotation is not None:
            node.annotation = written.annotation(node.annotation)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.returns is not None:
            node.returns = written.annotation(node.returns)


def expand_type_aliases(tree: ast.Module, errors: Diagnostics, libraries: Libraries) -> None:
    classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    with errors.within():
        found = written_aliases(tree, {*PRIMS, *libraries.types, *libraries.hidden, *classes})
        aliases = closed({name: value for name, value in found.items() if not carries_metadata(value)})
        if aliases:
            write_aliases(tree, AliasWriter(aliases))
