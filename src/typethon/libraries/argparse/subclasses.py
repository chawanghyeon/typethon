import argparse
import ast
from dataclasses import dataclass, field

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.argparse.values import fail, is_argparse
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import assigned_name, is_docstring

ERROR = "error"
SHAPE = "a subclass of `argparse.ArgumentParser` holds constants and `def error(self, message: str) -> NoReturn`"


@dataclass
class OwnParsers:
    types: dict[str, type[argparse.ArgumentParser]] = field(default_factory=dict)
    errors: dict[str, ast.FunctionDef] = field(default_factory=dict)
    constants: dict[str, set[str]] = field(default_factory=dict)

    def made(self, e: ast.expr) -> type[argparse.ArgumentParser] | None:
        if is_argparse(e, "ArgumentParser"):
            return argparse.ArgumentParser
        return self.types.get(e.id) if isinstance(e, ast.Name) else None

    def error_of(self, parser: argparse.ArgumentParser) -> str | None:
        found = self.errors.get(type(parser).__name__) if type(parser) is not argparse.ArgumentParser else None
        return None if found is None else found.name

    def take(self, node: ast.ClassDef) -> list[ast.stmt]:
        body = [s for s in node.body if not is_docstring(s) and not isinstance(s, ast.Pass)]
        methods = [s for s in body if isinstance(s, ast.FunctionDef)]
        constants = {name for s in body if (name := assigned_name(s)) is not None}
        wrong = next((s for s in body if s not in methods and assigned_name(s) is None), None)
        wrong = wrong or next((m for m in methods if m.name != ERROR or len(own_parameters(m.args)) != 2), None)
        if wrong is not None or node.decorator_list or node.keywords:
            raise fail(wrong or node, SHAPE, "write the rest as functions that take what they need")
        self.types[node.name] = type(node.name, (argparse.ArgumentParser,), {})
        self.constants[node.name] = constants
        node.bases = []
        node.body = [s for s in body if s not in methods] or [placed(ast.Pass(), node)]
        for method in methods:
            self.lift(node.name, method)
        return [node, *methods]

    def lift(self, owner: str, method: ast.FunctionDef) -> None:
        method.name = f"_argp_error_{owner}"
        method.returns = loaded("NoReturn", method.returns or method)
        own_parameters(method.args)[0].annotation = loaded("int", method)
        self.errors[owner] = method


def own_parsers(tree: ast.Module, errors: Diagnostics) -> OwnParsers:
    found, body = OwnParsers(), list[ast.stmt]()
    for node in tree.body:
        kept = [node]
        if isinstance(node, ast.ClassDef) and len(node.bases) == 1 and is_argparse(node.bases[0], "ArgumentParser"):
            with errors.within():
                kept = found.take(node)
        body += kept
    tree.body = body
    return found


def calls_base(e: ast.expr) -> bool:
    return isinstance(e, ast.Attribute) and e.attr == ERROR and called_name(e.value) == "super"


def class_read(e: ast.expr) -> ast.Name | None:
    if called_name(e) == "type" and isinstance(e, ast.Call) and len(e.args) == 1 and isinstance(e.args[0], ast.Name):
        return e.args[0]
    return e if isinstance(e, ast.Name) else None
