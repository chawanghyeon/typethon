import argparse
import ast
from argparse import ArgumentParser
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, Note, error_at, span_of, written_after
from typethon.libraries.argparse.collect import CONSUMERS, Collected, Collector, Node
from typethon.libraries.argparse.commands import Commands, Tested, loop_words, rows_of, words_in
from typethon.libraries.argparse.flow import DROPPED, OWN, PARSES, Flow, hand_parsers, own_place
from typethon.libraries.argparse.source import Dest, Generated, Known, generate, given_name, present_name
from typethon.libraries.argparse.subclasses import calls_base, class_read
from typethon.libraries.argparse.values import Function, fail, once_stored
from typethon.middle.contracts import type_fix
from typethon.middle.function_names import UNKNOWN
from typethon.middle.natives import built
from typethon.middle.program import completes
from typethon.syntax.arguments import keyword_defaults, positional_defaults, with_defaults
from typethon.syntax.astutil import anchor_of, placed, tree_text
from typethon.syntax.calls import called_name, is_method, keyword_values, method_call
from typethon.syntax.declarations import classes_by_name, definition_names
from typethon.syntax.expressions import is_none, string_literal, visited
from typethon.syntax.import_forms import imports_module, reads_module, unfold_imports
from typethon.syntax.imports import imports_by_name, imports_whole
from typethon.syntax.names import names_within, read_names, stored_attributes
from typethon.syntax.new_nodes import called, is_present, loaded, module_import, name_import
from typethon.syntax.scopes import Comprehension, bound_in, bound_names, own_parameters, parameter_names
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, copied, visit_items, walk
from typethon.validate.class_shape import constant

MEMBERS = frozenset(vars(argparse))
ADVICE = {
    "Action": "give the option a `type=` function that returns the value, or change the value after `parse_args()`",
}
NAMES = (
    ("dataclasses", "dataclass"),
    ("typing", "NoReturn"),
    ("typing", "Self"),
    ("typethon", "inout"),
    ("typethon", "own"),
    ("typethon", "borrow"),
)
BAD_VALUE = "_argp_ArgumentTypeError"
NAMESPACE, PARSER = "argparse.Namespace", "argparse.ArgumentParser"
HANDED = ("ArgumentParser", "_SubParsersAction", "_ArgumentGroup", "_MutuallyExclusiveGroup")
PARSER_MEMBERS = frozenset(dir(ArgumentParser()))
HELP_CALLS = {"print_help": "_argp_print_help", "print_usage": "_argp_print_usage"}
Wrap = Callable[[ast.expr], ast.expr]


def names_in(tree: ast.Module) -> set[str]:
    return read_names(tree) | definition_names(walk(tree)) | parameter_names(tree)


class Consumers(Transformer):
    def __init__(self, tree: ast.Module, found: Collected, generated: Generated, errors: Diagnostics) -> None:
        self.errors = errors
        self.held: Tested = []
        self.flow = Flow(tree, found)
        self.scope: ast.AST = tree
        self.wanted: int | None = None
        self.found = found
        self.generated = generated
        self.commands = Commands(self.flow, generated)
        self.scopes: list[tuple[dict[str, Node], set[str]]] = [(found.envs.get(id(tree), {}), set())]
        self.words: dict[str, list[str]] = {}
        self.tables = found.constants
        self.numbers: set[ast.expr] = set()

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
        outer, self.scope = (self.scope, self.words, self.tables), node
        self.words, self.tables = {}, self.tables_in(node)
        try:
            with self.holding(self.commands.of(node)):
                node.returns = None if node.returns is None else self.typed(node.returns, self.flow.gives.get(id(node)))
                self.generic_visit(node)
        finally:
            self.scope, self.words, self.tables = outer
            self.scopes.pop()
        return node

    def typed(self, annotation: ast.expr, root: int | None) -> ast.expr:
        outer, self.wanted = self.wanted, root
        try:
            return self.expression(annotation)
        finally:
            self.wanted = outer

    def holds(self, name: str) -> int | None:
        return self.flow.root(ast.Name(name, ast.Load()), self.scope)

    def visit_arg(self, node: ast.arg) -> ast.arg:
        root = self.holds(node.arg)
        given = self.given_type(node) if node.annotation is None else None
        if given is not None:
            fix = type_fix(self.errors, written_after(node, f": {given}"), "the type its calls pass")
            message = f"parameter `{node.arg}` needs a type annotation"
            self.errors.record(error_at(node, Code.MISSING_ANNOTATION, message, fix), self.scope)
            node.annotation = placed(ast.Name(UNKNOWN, ast.Load()), node)
        elif node.annotation is not None:
            handed = self.is_handed(node.arg) and self.found.own.made(node.annotation) is not None
            node.annotation = loaded("int", node.annotation) if handed else self.typed(node.annotation, root)
        return node

    def is_handed(self, name: str) -> bool:
        return (id(self.scope), name) in self.found.handed

    def given_type(self, node: ast.arg) -> str | None:
        if not isinstance(self.scope, Function):
            return None
        params = [*positional_defaults(self.scope.args), *keyword_defaults(self.scope.args)]
        own = [default for param, default in params if param is node]
        if not own:
            return None
        default = own[0]
        if self.is_handed(node.arg):
            return PARSER if default is None else None
        if default is None and self.flow.only_given(self.scope, node.arg):
            return NAMESPACE
        if default is None and (self.scope.name in self.found.converters or self.is_error(self.scope, node)):
            return "str"
        return self.words_type(self.scope, node.arg, default)

    def is_error(self, function: Function, param: ast.arg) -> bool:
        return function in self.found.own.errors.values() and own_parameters(function.args)[0] is not param

    def words_type(self, function: Function, name: str, default: ast.expr | None) -> str | None:
        if not self.flow.reads_command_line(function, name) or not (default is None or is_none(default)):
            return None
        return "list[str]" if default is None else "list[str] | None"

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.stmt:
        root = self.holds(node.target.id) if isinstance(node.target, ast.Name) else None
        node.annotation = self.typed(node.annotation, root)
        node.value = None if node.value is None else self.expression(node.value)
        self.generic_visit(node.target)
        return node

    @contextmanager
    def holding(self, held: Tested) -> Generator[None]:
        count = len(self.held)
        self.held += held
        try:
            yield
        finally:
            del self.held[count:]

    def block(self, body: list[ast.stmt], held: Tested) -> None:
        with self.holding(held):
            self.generic_visit(ast.Module(body, []))

    def chosen(self, e: ast.expr) -> str | None:
        owner, name, default = attribute_read(e)
        if owner is None or name not in self.generated.dispatch or default is None or not is_none(default):
            return None
        root = self.flow.root(owner, self.scope)
        known = isinstance(e, ast.Call) or (root is not None and self.generated.dests[root][name].always_given())
        return name if root is not None and known else None

    def set_test(self, e: ast.expr, given: bool) -> ast.expr:
        owner, name, _ = attribute_read(e)
        assert owner is not None
        read = placed(ast.Attribute(self.expression(owner), name, ast.Load()), e)
        op = ast.NotEq() if given else ast.Eq()
        return placed(ast.Compare(read, [op], [placed(ast.Constant(0), e)]), e)

    def condition(self, e: ast.expr) -> ast.expr:
        if self.chosen(e) is not None:
            return self.set_test(e, True)
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not):
            e.operand = self.condition(e.operand)
            return e
        read = self.expression(e)
        return placed(ast.Constant(False), e) if is_none(read) and not is_none(e) else read

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        if len(node.ops) == 1 and is_none(node.comparators[0]) and self.chosen(node.left) is not None:
            return self.set_test(node.left, isinstance(node.ops[0], ast.IsNot | ast.NotEq))
        self.generic_visit(node)
        return node

    def visit_While(self, node: ast.While) -> ast.stmt:
        node.test = self.condition(node.test)
        self.block([*node.body, *node.orelse], [])
        return node

    def visit_If(self, node: ast.If) -> ast.stmt:
        held = self.commands.tested(node.test)
        node.test = self.condition(node.test)
        self.block(node.body, held)
        self.block(node.orelse, [])
        return node

    def visit_IfExp(self, node: ast.IfExp) -> ast.expr:
        held = self.commands.tested(node.test)
        node.test, node.orelse = self.condition(node.test), self.expression(node.orelse)
        with self.holding(held):
            node.body = self.expression(node.body)
        return node

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.expr:
        with self.holding([]):
            for i, part in enumerate(node.values):
                held = self.commands.tested(part) if isinstance(node.op, ast.And) else []
                node.values[i] = self.condition(part)
                self.held += held
        return node

    def visit_Match(self, node: ast.Match) -> ast.stmt:
        for case in node.cases:
            with self.holding(self.commands.chosen(node.subject, words_in(case.pattern))):
                self.generic_visit(case)
        node.subject = self.expression(node.subject)
        return node

    def owner(self, e: ast.expr) -> Node | None:
        if isinstance(e, ast.Name):
            return self.lookup(e.id)
        return self.found.made_by(e)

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
        if owner.kind not in ("parser", OWN) or name not in CONSUMERS:
            raise fail(
                node,
                f"`{name}` of a parser is read when the program is compiled, so it stands at the top of the function "
                "that builds the parser, or is one of parse_args, error, exit, print_help, print_usage, "
                "format_help, format_usage",
            )
        if owner.kind == OWN and name in PARSES:
            raise fail(
                node,
                f"`{name}` is called here for more than one parser, and each parser gives a type of its own",
                f"call `{name}` where each parser is made, and pass on the values it gives",
            )
        number = self.number(owner, node)
        if isinstance(number, ast.Call):
            return number
        if name in PARSES:
            return self.parsed(node, owner, "_argp_parse_" if name == "parse_args" else "_argp_parse_known_")
        return self.helped(node, number, name)

    def helped(self, node: ast.Call, number: ast.expr, name: str) -> ast.expr:
        if name == "error":
            return called("_argp_fail", [number, *self.arguments(node, ("message",), "error")], node)
        if name == "exit":
            return called("_argp_exit", self.exit_arguments(node), node)
        given = self.arguments(node, ("file",) if name in HELP_CALLS else (), name)
        if name in HELP_CALLS and not (given and not is_none(given[0])):
            return called(HELP_CALLS[name], [number], node)
        text = called("_argp_help_of", [number, placed(ast.Constant("usage" in name), node)], node)
        if name not in HELP_CALLS:
            return text
        return placed(ast.Call(placed(ast.Attribute(given[0], "write", ast.Load()), node), [text], []), node)

    def own_parser(self, e: ast.expr) -> Node | None:
        read = class_read(e)
        owner = None if read is None else self.lookup(read.id)
        return owner if owner is not None and owner.kind == OWN else None

    def class_constant(self, node: ast.Attribute) -> ast.expr | None:
        owner, read = self.own_parser(node.value), self.owner(node.value)
        if owner is not None:
            holder = next((name for name, made in self.found.own.errors.items() if made is self.scope), None)
            if holder is not None and node.attr in self.found.own.constants[holder]:
                return placed(ast.Attribute(loaded(holder, node), node.attr, node.ctx), node)
        if node.attr != "prog" or read is None or read.kind not in ("parser", OWN):
            return None
        return called("_argp_prog_of", [self.number(read, node)], node)

    def number(self, owner: Node, node: ast.expr) -> ast.expr:
        if owner.kind == OWN:
            made = loaded(str(owner.real), node)
            self.numbers.add(made)
            return made
        if id(owner.root) in self.found.parents:
            raise fail(node, "this parser only gives its arguments to others through `parents=`")
        index = self.generated.indices.get(id(owner.real))
        return called(UNKNOWN, [], node) if index is None else placed(ast.Constant(index), node)

    def parsed(self, node: ast.Call, owner: Node, name: str) -> ast.expr:
        if owner.real is not owner.root:
            raise fail(node, "`parse_args` of a subcommand's parser is not supported; parse the whole command line")
        argv = self.arguments(node, ("args",), "parse_args") or [placed(ast.Constant(None), node)]
        return called(f"{name}{self.found.roots.index(owner.root)}", argv, node)

    @contextmanager
    def naming(self, hidden: set[str], words: dict[str, list[str]]) -> Generator[None]:
        outer = self.words
        self.words = {name: given for name, given in outer.items() if name not in hidden} | words
        try:
            yield
        finally:
            self.words = outer

    def words_of(self, target: ast.expr, items: ast.expr) -> dict[str, list[str]]:
        return loop_words(target, rows_of(items, self.tables))

    def tables_in(self, node: Function) -> dict[str, ast.expr]:
        once, bound = once_stored(node), bound_names(node)
        given = [found for stmt in node.body if (found := constant(stmt)) is not None]
        own = {name: c.value for name, c in given if name in once and isinstance(c.value, ast.Tuple)}
        return {name: e for name, e in self.tables.items() if name not in bound} | own

    def visit_For(self, node: ast.For | ast.AsyncFor) -> ast.stmt:
        words, targets = self.words_of(node.target, node.iter), {n.id for n in names_within(node.target)}
        stored = bound_in(ast.Module(node.body, []))[0]
        node.iter, node.target = self.expression(node.iter), self.expression(node.target)
        with self.naming(targets, {name: given for name, given in words.items() if name not in stored}):
            self.block(node.body, [])
        self.block(node.orelse, [])
        return node

    visit_AsyncFor = visit_For

    def comprehension(self, node: Comprehension) -> ast.expr:
        words, targets = dict[str, list[str]](), set[str]()
        for part in node.generators:
            words |= self.words_of(part.target, part.iter)
            targets |= {n.id for n in names_within(part.target)}
        with self.naming(targets, words):
            self.generic_visit(node)
        return node

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = comprehension

    def visit_Lambda(self, node: ast.Lambda) -> ast.expr:
        with self.naming(parameter_names(node.args), {}):
            self.generic_visit(node)
        return node

    def by_name(self, node: ast.Call) -> ast.expr | None:
        reads = called_name(node) in ("getattr", "hasattr", "setattr") and len(node.args) > 1 and not node.keywords
        root = self.flow.root(node.args[0], self.scope) if reads else None
        if root is None or not isinstance(node.args[0], ast.Name):
            return None
        name = node.args[1]
        if string_literal(name) is not None:
            two = called_name(node) == "getattr" and len(node.args) == 2
            return self.field_named(node, name) if two else None
        if root == DROPPED:
            return called(UNKNOWN, [], node)
        words = self.words.get(name.id, []) if isinstance(name, ast.Name) else []
        if called_name(node) == "setattr" or not words:
            raise fail(
                name,
                "each field of `argparse.Namespace` has a type of its own, so its name must be known when the program "
                "is compiled",
                f"write `{node.args[0].id}.NAME` for each field, or read them in a loop over names written out, as "
                '`for name in ("a", "b"):`',
            )
        *others, last = [placed(ast.Constant(word), name) for word in words]
        chain = self.field_named(node, last)
        for word in reversed(others):
            test = placed(ast.Compare(copied(name), [ast.Eq()], [copied(word)]), node)
            chain = placed(ast.IfExp(test, self.field_named(node, word), chain), node)
        return chain

    def field_named(self, node: ast.Call, name: ast.expr) -> ast.expr:
        owner, text = copied(node.args[0]), string_literal(name)
        if called_name(node) == "getattr" and len(node.args) == 2:
            return self.expression(placed(ast.Attribute(owner, text or "", ast.Load()), node))
        given = [owner, copied(name), *(copied(a) for a in node.args[2:])]
        return self.expression(placed(ast.Call(copied(node.func), given, []), node))

    def one_parser(self, node: ast.Call) -> None:
        for function, position, value in self.flow.namespaces(node, self.scope):
            held = self.flow.held.get((id(function), self.flow.parameter(function, position) or ""), DROPPED)
            root = self.flow.root(value, self.scope)
            if DROPPED not in (held, root) and held != root:
                raise fail(
                    value,
                    f"`{function.name}` is given the namespace of another parser elsewhere, and each parser has a "
                    "type of its own",
                    "give it the values it needs, as `args.name`, or write one function for each parser",
                )

    def give_numbers(self, node: ast.Call) -> None:
        numbers: dict[int, ast.expr] = {}
        for function, position, value in self.flow.passes(node, self.scope):
            owner = self.owner(value)
            if owner is None or owner.kind not in ("parser", OWN):
                continue
            if (id(function), self.flow.parameter(function, position)) in self.found.handed:
                numbers[id(value)] = self.number(owner, value)
        node.args = [numbers.get(id(a), a) for a in node.args]
        for kw in node.keywords:
            kw.value = numbers.get(id(kw.value), kw.value)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.one_parser(node)
        self.give_numbers(node)
        found = self.by_name(node)
        return self.other_call(node) if found is None else found

    def other_call(self, node: ast.Call) -> ast.expr:
        func = node.func
        owner, name, default = attribute_read(node)
        root = None if owner is None else self.flow.root(owner, self.scope)
        if root == DROPPED:
            return called(UNKNOWN, [], node)
        if owner is not None and root is not None:
            return self.field(node, name, default, self.generated.dests[root])
        if isinstance(func, ast.Attribute):
            if (
                calls_base(func)
                and isinstance(self.scope, ast.FunctionDef)
                and self.scope in self.found.own.errors.values()
            ):
                first = loaded(own_parameters(self.scope.args)[0].arg, node)
                return called("_argp_usual_error", [first, *self.arguments(node, ("message",), "error")], node)
            owner = self.owner(func.value)
            if owner is not None:
                return self.consume(node, owner, func.attr)
            if func.attr in self.generated.dispatch:
                return self.dispatched(node, func, lambda call: call)
        self.generic_visit(node)
        return node

    def field(self, node: ast.Call, name: str, default: ast.expr | None, dests: dict[str, Dest]) -> ast.expr:
        owner, dest = self.expression(node.args[0]), dests.get(name)
        if default is None and name in self.generated.dispatch:
            return self.set_test(node, True)
        found = self.known(node.args[0], name)
        if found is None:
            self.of_one_command(node, name, dest)
        elif dest is not None and dest.others:
            dest = next(d for d in [dest, *dest.others] if d.name == found.field)
        if dest is None:
            return placed(ast.Constant(False), node) if default is None else self.expression(default)
        read = placed(ast.Attribute(owner, dest.name, ast.Load()), node)
        always, mixed = dest.always_given(), dest.mixed()
        if default is not None and not dest.absent() and tree_text(default) == dest.segments[0].default:
            return read
        if name in self.generated.dispatch or not (always or mixed):
            raise fail(node, f"whether `{name}` was given is known by the command only", f"read `args.{name}`")
        if always:
            return placed(ast.Constant(True), node) if default is None else read
        given = is_present(read, node)
        if default is None or is_none(default):
            return given if default is None else read
        return placed(ast.IfExp(given, copied(read), self.expression(default)), node)

    def dispatched(self, node: ast.Call, func: ast.Attribute, wrap: Wrap) -> ast.expr:
        args, name = node.args, func.attr
        place = own_place(node, name)
        if place is None:
            raise fail(node, f"`{name}` is called with its own namespace: `args.{name}(args)`")
        given = [self.expression(a) for a in args]
        keywords = [ast.keyword(kw.arg, self.expression(kw.value)) for kw in node.keywords]
        missing = called("_argp_not_chosen", [placed(ast.Constant(name), node)], node)
        chain: ast.expr = missing
        for k, function in reversed(list(enumerate(self.generated.dispatch[name], 1))):
            call = called(function, [copied(a) for a in given], node)
            call.keywords = [placed(ast.keyword(kw.arg, copied(kw.value)), node) for kw in keywords]
            read = placed(ast.Attribute(copied(given[place]), name, ast.Load()), node)
            test = placed(ast.Compare(read, [ast.Eq()], [placed(ast.Constant(k), node)]), node)
            chain = placed(ast.IfExp(test, wrap(call), chain), node)
        return chain

    def dispatch_of(self, e: ast.expr | None) -> tuple[ast.Call, ast.Attribute] | None:
        found = None if e is None else method_call(e)
        return found if found is not None and found[1].attr in self.generated.dispatch else None

    def visit_Await(self, node: ast.Await) -> ast.expr:
        found = self.dispatch_of(node.value)
        if found is not None:
            return self.dispatched(*found, lambda call: placed(ast.Await(call), node))
        self.generic_visit(node)
        return node

    def visit_Return(self, node: ast.Return) -> ast.stmt:
        waited = node.value.value if isinstance(node.value, ast.Await) else node.value
        chosen = self.dispatch_of(waited) is not None
        node.value = None if node.value is None else self.expression(node.value)
        return returned_by(node.value, node) if chosen and node.value is not None else node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node in self.numbers:
            return node
        held = isinstance(node.ctx, ast.Load) and self.lookup(node.id) is not None
        if held or reads_module(node, "argparse"):
            raise fail(
                node,
                f"`{node.id}` is read when the program is compiled, so it is used only through its methods",
                "pass it to a function of the program: a list, a dict or an object cannot keep it" if held else None,
            )
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if reads_module(node.value, "argparse"):
            return self.module_name(node)
        found = self.class_constant(node)
        if found is not None:
            return found
        self.has_member(node)
        if node.attr in self.generated.dispatch and isinstance(node.ctx, ast.Load):
            raise fail(
                node,
                f"`{node.attr}` is a function chosen by the command, so it is only called: `args.{node.attr}(args)`",
            )
        known = self.known(node.value, node.attr)
        root = None if known is not None else self.flow.root(node.value, self.scope)
        if root not in (None, DROPPED):
            dest = self.generated.dests[root].get(node.attr)
            self.of_one_command(node, node.attr, dest)
            known = None if dest is None else self.anywhere(dest)
        self.generic_visit(node)
        if known is None:
            return node
        name, node.attr = node.attr, known.field
        if not isinstance(node.ctx, ast.Load) or not (known.given or known.absent):
            return node
        return called(present_name(known.ann, name) if known.absent else given_name(known.ann), [node], node)

    def has_member(self, node: ast.Attribute) -> None:
        owner, own = self.owner(node.value), self.found.own.constants.values()
        known = node.attr in PARSER_MEMBERS or any(node.attr in names for names in own)
        if owner is not None and owner.kind in ("parser", OWN) and not known:
            advice = "the values of the command line are in the result of `parse_args()`"
            raise fail(node, f"a parser has no attribute `{node.attr}`", advice)

    def anywhere(self, dest: Dest) -> Known | None:
        if dest.absent():
            return Known(dest.name, dest.plain, False, True)
        return None if dest.of_command is None else Known(dest.name, dest.of_command, True)

    def known(self, owner: ast.expr, name: str) -> Known | None:
        if not isinstance(owner, ast.Name):
            return None
        tests = [self.commands.fields(parsers) for held, parsers in reversed(self.held) if held == owner.id]
        return next((fields[name] for fields in tests if name in fields), None)

    def of_one_command(self, node: ast.expr, name: str, dest: Dest | None) -> None:
        if dest is None or not dest.others:
            return
        raise fail(
            node,
            f"`{name}` holds `{dest.ann}` for one command and `{dest.others[0].ann}` for another, and no test here "
            "says which command it is",
            'read it in the function of its command, or after a test such as `if args.command == "add":`',
        )

    def module_name(self, node: ast.Attribute) -> ast.expr:
        if node.attr == "ArgumentTypeError":
            return loaded(BAD_VALUE, node)
        if node.attr == "Namespace":
            return self.namespace(node)
        if node.attr in HANDED:
            raise fail(
                node,
                f"`argparse.{node.attr}` is only the type of a parameter that takes what the program makes with "
                "argparse, or of a result that gives it",
                "make it in this program and pass it to this function, or remove what nothing calls",
            )
        raise fail(node, f"`argparse.{node.attr}` is not supported here", ADVICE.get(node.attr))

    def namespace(self, node: ast.Attribute) -> ast.expr:
        names = self.generated.namespaces
        if self.wanted is None and len(names) > 1:
            raise fail(
                node,
                "the program has several parsers, and no call shows which of them gives this `argparse.Namespace`",
                "pass the result of `parse_args()` to this function, or remove it when nothing calls it",
            )
        return loaded(names[self.wanted or 0] if names and self.wanted != DROPPED else UNKNOWN, node)


def attribute_read(e: ast.expr) -> tuple[ast.expr | None, str, ast.expr | None]:
    if isinstance(e, ast.Attribute):
        return e.value, e.attr, placed(ast.Constant(None), e)
    name = called_name(e)
    if not isinstance(e, ast.Call) or e.keywords or len(e.args) != {"hasattr": 2, "getattr": 3}.get(name or "", -1):
        return None, "", None
    text = string_literal(e.args[1])
    return (None, "", None) if text is None else (e.args[0], text, e.args[2] if name == "getattr" else None)


def returned_by(e: ast.expr, at: ast.Return) -> ast.stmt:
    if not isinstance(e, ast.IfExp):
        return placed(ast.Return(e), at)
    return placed(ast.If(e.test, [returned_by(e.body, at)], [returned_by(e.orelse, at)]), at)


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
    found.drop([r for r in found.roots if not errors.survivors([found.makers[id(r)]])])


def check_parsers(tree: ast.Module, found: Collected, errors: Diagnostics) -> None:
    drop_parsers(tree, found, errors)
    for root in found.roots:
        check_together(found, [root], errors)
    first = found.roots[:1]
    for root in found.roots[1:]:
        check_together(found, [*first, root], errors)
    drop_parsers(tree, found, errors)


def check_together(found: Collected, roots: list[ArgumentParser], errors: Diagnostics) -> None:
    fits = False
    with errors.within():
        generate(replace(found, roots=roots), set(), runs=False)
        fits = True
    if not fits:
        found.drop(roots[-1:])


def converters_in(tree: ast.Module) -> set[str]:
    calls = [e for e in walk(tree) if isinstance(e, ast.Call) and is_method(e, "add_argument")]
    given = [keyword_values(e).get("type") for e in calls]
    return {e.id for e in given if isinstance(e, ast.Name)}


def asked_literals(tree: ast.Module, found: Collected) -> dict[tuple[int, str], list[set[object]]]:
    names = read_names(tree)
    if "Literal" not in names or "setattr" in names:
        return {}
    stored = {n.attr for n in stored_attributes(tree)}
    return {key: held for key, held in Flow(tree, found).asked_literals().items() if key[1] not in stored}


def when_used(namespace: ast.ClassDef, anchor: ast.stmt) -> None:
    note = Note(span_of(anchor), "`argparse.Namespace` shows and compares every field", inherited=True)
    for method in namespace.body:
        if isinstance(method, ast.FunctionDef) and method.name != "__init__":
            completes(method, note)


def lower_argparse(tree: ast.Module, errors: Diagnostics, runs: bool) -> None:
    if not imports_module(tree, "argparse"):
        return
    unfold_imports(tree, "argparse", MEMBERS, errors)
    converters = converters_in(tree)
    found = Collector(tree, errors).collect()
    found.converters = converters
    found.asked = asked_literals(tree, found)
    for method in found.own.errors.values():
        receiver = own_parameters(method.args)[0].arg
        found.envs[id(method)] = {receiver: Node(OWN, receiver, ArgumentParser())}
    check_parsers(tree, found, errors)
    hand_parsers(tree, found)
    generated = generate(found, names_in(tree), runs)
    visit_items(tree, Consumers(tree, found, generated, errors), errors)
    errors.settle(tree)
    without_argparse(tree)
    anchor = anchor_of(tree.body)
    wanted = ["sys", *(("shutil", "textwrap") if runs else ()), *(["os"] if generated.uses_prog else [])]
    head: list[ast.stmt] = [module_import(m, anchor) for m in wanted if not imports_whole(tree, m)]
    head += [name_import(module, name, anchor) for module, name in NAMES if not imports_by_name(tree, name)]
    at = after_imports(tree.body)
    errors.shown |= dict.fromkeys(generated.namespaces, NAMESPACE) | {BAD_VALUE: "argparse.ArgumentTypeError"}
    made = built(generated.source, anchor)
    for name in generated.namespaces:
        when_used(classes_by_name(made)[name], anchor)
    tree.body[at:at] = [*head, *made]
