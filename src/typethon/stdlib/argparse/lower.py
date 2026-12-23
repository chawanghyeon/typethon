import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.natives import built
from typethon.stdlib.argparse.collect import FORMATTERS, Collected, Collector, Node, fail
from typethon.stdlib.argparse.source import Generated, generate
from typethon.syntax.astutil import (
    after_imports,
    anchor_of,
    bound_in,
    called,
    called_name,
    definition_names,
    imports_by_name,
    imports_whole,
    loaded,
    module_import,
    name_import,
    parameter_names,
    placed,
    read_names,
    visited,
)
from typethon.syntax.import_forms import imports_module, unfold_imports

MEMBERS = ("ArgumentParser", "ArgumentTypeError", "Namespace", "BooleanOptionalAction", "SUPPRESS", "OPTIONAL")
MEMBERS += ("ZERO_OR_MORE", "ONE_OR_MORE", *FORMATTERS)
ARGV = "sys.argv[1:]"
HELP_CALLS = {"print_help": "_argp_print_help", "print_usage": "_argp_print_usage"}
TEXT_CALLS = {"format_help": False, "format_usage": True}


def names_in(tree: ast.Module) -> set[str]:
    return read_names(tree) | definition_names(ast.walk(tree)) | parameter_names(tree)


class Consumers(ast.NodeTransformer):
    def __init__(self, tree: ast.Module, found: Collected, generated: Generated) -> None:
        self.found = found
        self.generated = generated
        self.scopes: list[tuple[dict[str, Node], set[str]]] = [(found.envs.get(id(tree), {}), set())]

    def lookup(self, name: str) -> Node | None:
        for env, hidden in reversed(self.scopes):
            if name in env:
                return env[name]
            if name in hidden:
                return None
        return None

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        stored, params = bound_in(node)
        env = self.found.envs.get(id(node), {})
        self.scopes.append((env, (stored | params) - set(env)))
        self.generic_visit(node)
        self.scopes.pop()
        return node

    def owner(self, e: ast.expr) -> Node | None:
        if isinstance(e, ast.Name):
            return self.lookup(e.id)
        return self.found.factories.get(called_name(e) or "")

    def expression(self, e: ast.expr) -> ast.expr:
        return visited(self, e)

    def arguments(self, node: ast.Call, names: tuple[str, ...], label: str) -> list[ast.expr]:
        if any(kw.arg not in names for kw in node.keywords) or len(node.args) + len(node.keywords) > len(names):
            raise fail(node, f"`{label}` is read with {', '.join(names) or 'no arguments'} only")
        return [self.expression(a) for a in node.args] + [self.expression(kw.value) for kw in node.keywords]

    def consume(self, node: ast.Call, owner: Node, name: str) -> ast.expr:
        index = self.generated.indices[id(owner.real)]
        number = placed(ast.Constant(index), node)
        if name == "parse_args":
            if owner.real is not self.found.roots[owner.root]:
                raise fail(node, "`parse_args` of a subcommand's parser is not supported; parse the whole command line")
            given = self.arguments(node, ("args",), "parse_args")
            argv = given[0] if given else placed(ast.parse(ARGV, mode="eval").body, node)
            return called(self.generated.parses[owner.root], [argv], node)
        if name == "error":
            return called("_argp_user_error", [number, *self.arguments(node, ("message",), "error")], node)
        if name in HELP_CALLS:
            return called(HELP_CALLS[name], [number, *self.arguments(node, (), name)], node)
        if name in TEXT_CALLS:
            self.arguments(node, (), name)
            return called("_argp_help_of", [number, placed(ast.Constant(TEXT_CALLS[name]), node)], node)
        if name == "parse_known_args":
            raise fail(
                node, "`parse_known_args` is not supported: it gives a namespace that holds fields it does not know"
            )
        raise fail(
            node,
            f"`{name}` of a parser is read when the program is compiled, so it stands at the top of the function "
            "that builds the parser, or is one of parse_args, error, print_help, print_usage, "
            "format_help, format_usage",
        )

    def visit_Call(self, node: ast.Call) -> ast.expr:
        func = node.func
        if isinstance(func, ast.Attribute):
            owner = self.owner(func.value)
            if owner is not None:
                return self.consume(node, owner, func.attr)
            if func.attr in self.generated.dispatch:
                return self.dispatched(node, func)
        self.generic_visit(node)
        return node

    def dispatched(self, node: ast.Call, func: ast.Attribute) -> ast.expr:
        same = (
            isinstance(func.value, ast.Name)
            and len(node.args) == 1
            and not node.keywords
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id == func.value.id
        )
        if not same:
            raise fail(node, f"`{func.attr}` is called with its own namespace: `args.{func.attr}(args)`")
        return called(self.generated.dispatch[func.attr], [self.expression(func.value)], node)

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id == "argparse" or (isinstance(node.ctx, ast.Load) and self.lookup(node.id) is not None):
            raise fail(
                node,
                f"`{node.id}` is read when the program is compiled, so it is used only through its methods",
            )
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if isinstance(node.value, ast.Name) and node.value.id == "argparse":
            return self.module_name(node)
        if node.attr in self.generated.dispatch and isinstance(node.ctx, ast.Load):
            raise fail(
                node,
                f"`{node.attr}` is a function chosen by the command, so it is only called: `args.{node.attr}(args)`",
            )
        self.generic_visit(node)
        return node

    def module_name(self, node: ast.Attribute) -> ast.expr:
        if node.attr == "ArgumentTypeError":
            return loaded("_argp_ArgumentTypeError", node)
        if node.attr == "Namespace" and len(self.generated.namespaces) == 1:
            return loaded(self.generated.namespaces[0], node)
        if node.attr == "Namespace":
            raise fail(
                node, "`argparse.Namespace` is ambiguous with several parsers; annotate with the parser's own type"
            )
        raise fail(node, f"`argparse.{node.attr}` is not supported here")


def without_argparse(tree: ast.Module) -> None:
    body: list[ast.stmt] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.Import):
            stmt.names = [a for a in stmt.names if a.name != "argparse"]
            if not stmt.names:
                continue
        body.append(stmt)
    tree.body = body


def lower_argparse(tree: ast.Module, errors: Diagnostics) -> None:
    if not imports_module(tree, "argparse"):
        return
    with errors.within():
        rewrite(tree)
    errors.abort_if_errors()


def rewrite(tree: ast.Module) -> None:
    unfold_imports(tree, "argparse", MEMBERS)
    found = Collector(tree).collect()
    generated = generate(found, names_in(tree))
    Consumers(tree, found, generated).visit(tree)
    without_argparse(tree)
    anchor = anchor_of(tree.body)
    wanted = ["sys", *(["os"] if generated.uses_prog else [])]
    head: list[ast.stmt] = [module_import(m, anchor) for m in wanted if not imports_whole(tree, m)]
    if not imports_by_name(tree, "dataclass"):
        head.append(name_import("dataclasses", "dataclass", anchor))
    at = after_imports(tree.body)
    tree.body[at:at] = [*head, *built(generated.source, anchor)]
