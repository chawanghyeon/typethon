import ast
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import replace

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.argparse.collect import CONSUMERS, FORMATTERS, Collected, Collector, Function, Node, fail
from typethon.libraries.argparse.source import Generated, generate
from typethon.middle.natives import built
from typethon.syntax.arguments import with_defaults
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import definition_names
from typethon.syntax.expressions import string_literal, visited
from typethon.syntax.import_forms import imports_module, reads_module, unfold_imports
from typethon.syntax.imports import imports_by_name, imports_whole
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import called, loaded, module_import, name_import
from typethon.syntax.scopes import bound_in, parameter_names
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, visit_items, walk

MEMBERS = ("ArgumentParser", "ArgumentTypeError", "Namespace", "BooleanOptionalAction", "SUPPRESS", "OPTIONAL")
MEMBERS += ("ZERO_OR_MORE", "ONE_OR_MORE", *FORMATTERS)
ARGV = "sys.argv[1:]"
NAMES = (
    ("dataclasses", "dataclass"),
    ("typing", "NoReturn"),
    ("typing", "Self"),
    ("typethon", "inout"),
    ("typethon", "own"),
    ("typethon", "borrow"),
)
HELP_CALLS = {"print_help": "_argp_print_help", "print_usage": "_argp_print_usage"}
TEXT_CALLS = {"format_help": False, "format_usage": True}


def names_in(tree: ast.Module) -> set[str]:
    return read_names(tree) | definition_names(walk(tree)) | parameter_names(tree)


Held = list[tuple[str, dict[str, str]]]


def words_in(e: ast.AST) -> list[str]:
    if isinstance(e, ast.MatchOr):
        return [word for p in e.patterns for word in words_in(p) or [""]]
    if isinstance(e, ast.Tuple | ast.List | ast.Set):
        return [word for item in e.elts for word in words_in(item) or [""]]
    value = e.value if isinstance(e, ast.MatchValue) else e
    text = string_literal(value) if isinstance(value, ast.expr) else None
    return [] if text is None else [text]


class Consumers(Transformer):
    def __init__(self, tree: ast.Module, found: Collected, generated: Generated) -> None:
        self.held: Held = []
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

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        return self.function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.stmt:
        return self.function(node)

    def function(self, node: Function) -> Function:
        stored, params = bound_in(node)
        env = self.found.envs.get(id(node), {})
        self.scopes.append((env, (stored | params) - set(env)))
        fields = self.generated.strict.get(("", node.name), {})
        first = [a.arg for a in [*node.args.posonlyargs, *node.args.args][:1]]
        try:
            with self.holding([(name, fields) for name in first]):
                self.generic_visit(node)
        finally:
            self.scopes.pop()
        return node

    @contextmanager
    def holding(self, held: Held) -> Generator[None]:
        count = len(self.held)
        self.held += held
        try:
            yield
        finally:
            del self.held[count:]

    def block(self, body: list[ast.stmt], held: Held) -> None:
        with self.holding(held):
            self.generic_visit(ast.Module(body, []))

    def required(self, subject: ast.expr, words: list[str]) -> Held:
        if not words or not isinstance(subject, ast.Attribute) or not isinstance(subject.value, ast.Name):
            return []
        first, *others = [self.generated.strict.get((subject.attr, word), {}) for word in words]
        fields = {name: ann for name, ann in first.items() if all(fields.get(name) == ann for fields in others)}
        return [(subject.value.id, fields)]

    def tested(self, test: ast.expr) -> Held:
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            return [held for part in test.values for held in self.tested(part)]
        if not isinstance(test, ast.Compare) or len(test.ops) != 1:
            return []
        given, wanted = test.comparators[0], ast.Eq if string_literal(test.comparators[0]) is not None else ast.In
        return self.required(test.left, words_in(given)) if isinstance(test.ops[0], wanted) else []

    def visit_If(self, node: ast.If) -> ast.stmt:
        held = self.tested(node.test)
        node.test = self.expression(node.test)
        self.block(node.body, held)
        self.block(node.orelse, [])
        return node

    def visit_IfExp(self, node: ast.IfExp) -> ast.expr:
        held = self.tested(node.test)
        node.test, node.orelse = self.expression(node.test), self.expression(node.orelse)
        with self.holding(held):
            node.body = self.expression(node.body)
        return node

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.expr:
        with self.holding([]):
            for i, part in enumerate(node.values):
                held = self.tested(part) if isinstance(node.op, ast.And) else []
                node.values[i] = self.expression(part)
                self.held += held
        return node

    def visit_Match(self, node: ast.Match) -> ast.stmt:
        for case in node.cases:
            with self.holding(self.required(node.subject, words_in(case.pattern))):
                self.generic_visit(case)
        node.subject = self.expression(node.subject)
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

    def exit_arguments(self, node: ast.Call) -> list[ast.expr]:
        names = ("status", "message")
        given = self.arguments(node, names, "exit")
        written = dict(zip([*names[: len(node.args)], *(kw.arg for kw in node.keywords)], given, strict=True))
        if len(written) < len(given):
            raise fail(node, "`exit` is given `status` twice")
        return list(with_defaults(written, {"status": 0, "message": None}, node).values())

    def consume(self, node: ast.Call, owner: Node, name: str) -> ast.expr:
        if owner.kind != "parser" or name not in CONSUMERS:
            raise fail(
                node,
                f"`{name}` of a parser is read when the program is compiled, so it stands at the top of the function "
                "that builds the parser, or is one of parse_args, error, exit, print_help, print_usage, "
                "format_help, format_usage",
            )
        index = self.generated.indices[id(owner.real)]
        number = placed(ast.Constant(index), node)
        if name == "parse_args":
            if owner.real is not owner.root:
                raise fail(node, "`parse_args` of a subcommand's parser is not supported; parse the whole command line")
            given = self.arguments(node, ("args",), "parse_args")
            argv = given[0] if given else placed(ast.parse(ARGV, mode="eval").body, node)
            return called(self.generated.parses[self.found.roots.index(owner.root)], [argv], node)
        if name == "error":
            return called("_argp_user_error", [number, *self.arguments(node, ("message",), "error")], node)
        if name == "exit":
            return called("_argp_exit", self.exit_arguments(node), node)
        if name in HELP_CALLS:
            return called(HELP_CALLS[name], [number, *self.arguments(node, (), name)], node)
        if name in TEXT_CALLS:
            self.arguments(node, (), name)
            return called("_argp_help_of", [number, placed(ast.Constant(TEXT_CALLS[name]), node)], node)
        raise fail(node, "`parse_known_args` is not supported: it gives a namespace that holds fields it does not know")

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
        if reads_module(node, "argparse") or (isinstance(node.ctx, ast.Load) and self.lookup(node.id) is not None):
            raise fail(
                node,
                f"`{node.id}` is read when the program is compiled, so it is used only through its methods",
            )
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if reads_module(node.value, "argparse"):
            return self.module_name(node)
        if node.attr in self.generated.dispatch and isinstance(node.ctx, ast.Load):
            raise fail(
                node,
                f"`{node.attr}` is a function chosen by the command, so it is only called: `args.{node.attr}(args)`",
            )
        self.generic_visit(node)
        ann = self.given_type(node)
        return node if ann is None else called(f"_argp_given_{ann}", [node], node)

    def given_type(self, node: ast.Attribute) -> str | None:
        if not isinstance(node.ctx, ast.Load) or not isinstance(node.value, ast.Name):
            return None
        name = node.value.id
        return next((fields[node.attr] for held, fields in self.held if held == name and node.attr in fields), None)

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


def drop_parsers(tree: ast.Module, found: Collected, errors: Diagnostics) -> None:
    errors.settle(tree)
    found.roots = [r for r in found.roots if errors.survivors([found.makers[id(r)]])]


def check_parsers(tree: ast.Module, found: Collected, errors: Diagnostics) -> None:
    drop_parsers(tree, found, errors)
    for root in found.roots:
        with errors.within():
            generate(replace(found, roots=[root]), set())
    drop_parsers(tree, found, errors)
    first = found.roots[:1]
    for root in found.roots[1:]:
        with errors.within():
            generate(replace(found, roots=[*first, root]), set())
    drop_parsers(tree, found, errors)


def lower_argparse(tree: ast.Module, errors: Diagnostics) -> None:
    if not imports_module(tree, "argparse"):
        return
    unfold_imports(tree, "argparse", MEMBERS, errors)
    found = Collector(tree, errors).collect()
    check_parsers(tree, found, errors)
    generated = generate(found, names_in(tree))
    visit_items(tree, Consumers(tree, found, generated).visit, errors)
    errors.settle(tree)
    without_argparse(tree)
    anchor = anchor_of(tree.body)
    wanted = ["sys", *(["os"] if generated.uses_prog else [])]
    head: list[ast.stmt] = [module_import(m, anchor) for m in wanted if not imports_whole(tree, m)]
    head += [name_import(module, name, anchor) for module, name in NAMES if not imports_by_name(tree, name)]
    at = after_imports(tree.body)
    tree.body[at:at] = [*head, *built(generated.source, anchor)]
