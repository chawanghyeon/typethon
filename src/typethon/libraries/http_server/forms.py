import ast
from collections.abc import Iterable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, written_after
from typethon.expand.library_definitions import moved_into_library
from typethon.middle.contracts import type_fix
from typethon.middle.library import internal_name
from typethon.syntax.annotation_parts import named_base
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import dotted_name, is_literal
from typethon.syntax.imports import imports_in
from typethon.syntax.made_names import parsed
from typethon.syntax.names import plain_names, untaken
from typethon.syntax.new_nodes import loaded
from typethon.syntax.walk import Transformer, walk

MODULE = "http.server"
SERVER, CONNECTION = "HTTPServer", "Connection"
HANDLERS = ("BaseHTTPRequestHandler", "SimpleHTTPRequestHandler")
PARAMETERS = ("request", "client_address", "server")
DO, INIT = "do_", "__init__"
EXTENDED = (
    "keep what the server shares in a module value, which each handler reads, "
    "and turn a client away in the handler, by `self.client_address`"
)
DISPATCH = """def ttw__dispatch_to_do(self: inout[Self], command: str) -> bool:
{tests}
    return super().ttw__dispatch_to_do(command)
"""
TEST = """    if command == {command!r}:
        self.{name}()
        return True"""


def member_names(node: ast.ClassDef) -> list[str]:
    functions = [s.name for s in node.body if isinstance(s, ast.FunctionDef)]
    stored = [t.id for s in node.body if isinstance(s, ast.Assign) for t in s.targets if isinstance(t, ast.Name)]
    return [*functions, *stored]


def answers_commands(node: ast.ClassDef, names: list[str]) -> None:
    if not names:
        return
    tests = "\n".join(TEST.format(command=name.removeprefix(DO), name=name) for name in names)
    method = parsed(DISPATCH.format(tests=tests)).body[0]
    moved_into_library(method)
    node.body.append(method)


def spellings(tree: ast.Module, module: str, names: Iterable[str]) -> set[str]:
    found = [i for i in imports_in(tree) if i.module == module]
    return {i.path for i in found if i.name in names} | {f"{i.path}.{n}" for i in found if i.whole for n in names}


def spread_name(e: ast.AST) -> str | None:
    return e.value.id if isinstance(e, ast.Starred) and isinstance(e.value, ast.Name) else None


def spread_table(kw: ast.keyword) -> str | None:
    return kw.value.id if kw.arg is None and isinstance(kw.value, ast.Name) else None


class Handlers(Transformer):
    def __init__(self, known: set[str]) -> None:
        self.known = known
        self.inside = False

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        if not any(isinstance(s, ast.ClassDef) for s in node.body):
            self.generic_visit(node)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.inside = any(dotted_name(base) in self.known for base in node.bases)
        if self.inside:
            self.known.add(node.name)
            self.handler(node)
        self.generic_visit(node)
        self.inside = False
        return node

    def handler(self, node: ast.ClassDef) -> None: ...


class Commands(Handlers):
    def __init__(self, tree: ast.Module) -> None:
        super().__init__(spellings(tree, MODULE, HANDLERS))
        self.partial = spellings(tree, "functools", ("partial",))
        self.commands: dict[str, list[str]] = {}

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        mixins = [named_base(base) or "" for base in node.bases if dotted_name(base) not in self.known]
        inherited = [command for name in mixins for command in self.commands.get(name, [])]
        own = [name for name in member_names(node) if name.startswith(DO)]
        self.commands[node.name] = list(dict.fromkeys([*own, *inherited]))
        return super().visit_ClassDef(node)

    def handler(self, node: ast.ClassDef) -> None:
        answers_commands(node, self.commands[node.name])

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if dotted_name(node.func) not in self.partial or not node.args or dotted_name(node.args[0]) not in self.known:
            return node
        bound = [*node.args[1:], *(kw.value for kw in node.keywords)]
        if not all(is_literal(b) or dotted_name(b) is not None for b in bound):
            return node
        names = [untaken(name, set(plain_names(bound))) for name in PARAMETERS]
        given = [*node.args[1:], *(loaded(name, node) for name in names)]
        call = placed(ast.Call(node.args[0], given, node.keywords), node)
        params = ast.arguments([], [placed(ast.arg(name), node) for name in names], None, [], [], None, [])
        return placed(ast.Lambda(params, call), node)


class Unpacking(Handlers):
    def __init__(self, errors: Diagnostics) -> None:
        super().__init__({internal_name(MODULE, name) for name in HANDLERS})
        self.errors = errors

    def makes_handler(self, call: ast.Call) -> bool:
        f = call.func
        return (self.inside and isinstance(f, ast.Attribute) and f.attr == INIT) or dotted_name(f) in self.known

    def forwarded(self, node: ast.FunctionDef | ast.Lambda, given: str) -> list[ast.Call] | None:
        calls = [n for n in walk(node) if isinstance(n, ast.Call) and self.makes_handler(n)]
        passed = [c for c in calls if any(spread_name(a) == given for a in c.args)]
        table = node.args.kwarg.arg if node.args.kwarg is not None else None
        tables = [kw for c in passed for kw in c.keywords if spread_table(kw) == table is not None]
        reads = plain_names(walk(node))
        whole = reads.count(given) == len(passed) and (table is None or reads.count(table) == len(tables))
        return passed if passed and whole and not node.args.defaults else None

    def parameters(self, names: list[str], at: ast.arg, typed: bool) -> list[ast.arg]:
        pair = placed(ast.Tuple([loaded("str", at), loaded("int", at)], ast.Load()), at)
        types: list[ast.expr] = [
            loaded(internal_name(MODULE, CONNECTION), at),
            placed(ast.Subscript(loaded("tuple", at), pair, ast.Load()), at),
            loaded(internal_name(MODULE, SERVER), at),
        ]
        return [placed(ast.arg(n, t if typed else None), at) for n, t in zip(names, types, strict=True)]

    def require_types(self, params: list[ast.arg | None]) -> None:
        for param in params:
            if param is not None and param.annotation is None:
                fix = type_fix(self.errors, written_after(param, ": Any"), "the type of values of different types")
                message = f"parameter `{param.arg}` needs a type annotation"
                self.errors.record(error_at(param, Code.MISSING_ANNOTATION, message, fix))

    def unpack(self, node: ast.FunctionDef | ast.Lambda) -> None:
        packed, table = node.args.vararg, node.args.kwarg
        calls = None if packed is None else self.forwarded(node, packed.arg)
        if packed is None or calls is None:
            return
        typed = isinstance(node, ast.FunctionDef)
        if typed:
            self.require_types([packed, table])
        taken = {*plain_names(walk(node)), *(a.arg for a in walk(node.args) if isinstance(a, ast.arg))}
        names = [untaken(name, taken) for name in PARAMETERS]
        node.args.args += self.parameters(names, packed, typed)
        node.args.vararg = node.args.kwarg = None
        for call in calls:
            spread = [[loaded(n, a) for n in names] if spread_name(a) == packed.arg else [a] for a in call.args]
            call.args = [part for parts in spread for part in parts]
            call.keywords = [kw for kw in call.keywords if table is None or spread_table(kw) != table.arg]

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        self.unpack(node)
        self.generic_visit(node)
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        self.unpack(node)
        self.generic_visit(node)
        return node


def refuse_servers(tree: ast.Module, errors: Diagnostics) -> None:
    servers = spellings(tree, MODULE, (SERVER,))
    for base in [b for n in walk(tree) if isinstance(n, ast.ClassDef) for b in n.bases]:
        if dotted_name(base) in servers:
            errors.unsupported(base, f"`{SERVER}` cannot be extended", EXTENDED)
    errors.settle(tree)


def lower_handlers(tree: ast.Module, errors: Diagnostics) -> None:
    if any(i.module == MODULE for i in imports_in(tree)):
        refuse_servers(tree, errors)
        Commands(tree).visit(tree)


def unpack_parameters(tree: ast.Module, errors: Diagnostics) -> None:
    if any(isinstance(s, ast.ClassDef) and s.name == internal_name(MODULE, HANDLERS[0]) for s in tree.body):
        Unpacking(errors).visit(tree)
        errors.settle(tree)
