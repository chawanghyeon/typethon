import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.annotation_parts import generic_name, unquoted
from typethon.syntax.arguments import keyword_defaults, positional_defaults
from typethon.syntax.astutil import in_library, source_text
from typethon.syntax.contracts import written_contract
from typethon.syntax.declarations import definition_names
from typethon.syntax.names import read_names, untaken
from typethon.syntax.new_nodes import declaring, loaded
from typethon.syntax.walk import copied, walk
from typethon.validate.type_names import ABSTRACT

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def held_items(e: ast.expr | None) -> bool:
    return bool(e.elts) if isinstance(e, ast.List | ast.Set) else isinstance(e, ast.Dict) and bool(e.keys)


def held_type(arg: ast.arg) -> ast.expr | None:
    ann = arg.annotation
    return None if ann is None or generic_name(unquoted(ann)) in ABSTRACT else copied(ann)


def takes_part(arg: ast.arg) -> bool:
    return arg.annotation is not None and written_contract(arg.annotation)[0] is not None


class Defaults:
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        self.taken = read_names(tree) | definition_names(walk(tree))
        self.errors = errors
        self.made: list[ast.stmt] = []

    def held(self, func: ast.FunctionDef | ast.AsyncFunctionDef, arg: ast.arg, default: ast.expr) -> ast.expr:
        if not held_items(default) or takes_part(arg):
            return default
        name = untaken(f"{func.name}__{arg.arg}", self.taken)
        self.errors.shown[name] = source_text(default)
        self.made.append(declaring(name, held_type(arg), default, default))
        return loaded(name, default)

    def of(self, func: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        a = func.args
        a.defaults = [self.held(func, arg, value) for arg, value in positional_defaults(a) if value is not None]
        a.kw_defaults = [None if d is None else self.held(func, arg, d) for arg, d in keyword_defaults(a)]


def keep_default_values(tree: ast.Module, errors: Diagnostics) -> None:
    defaults, body = Defaults(tree, errors), list[ast.stmt]()
    for node in tree.body:
        for func in [node, *(node.body if isinstance(node, ast.ClassDef) else [])]:
            if isinstance(func, FUNCTIONS) and not in_library(func):
                defaults.of(func)
        body += [*defaults.made, node]
        defaults.made = []
    tree.body = body
