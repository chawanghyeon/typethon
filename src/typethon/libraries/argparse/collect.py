import argparse
import ast
import copy
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TypeVar

from typethon.diagnostics.errors import CompileError, Diagnostics
from typethon.libraries.argparse.subclasses import OwnParsers, class_read, own_parsers
from typethon.libraries.argparse.values import (
    CONV_FLOAT,
    CONV_FUNC,
    CONV_INT,
    CONV_PATH,
    CONV_STR,
    PLAIN_SPEC,
    FuncRef,
    Function,
    TypeSpec,
    Values,
    Written,
    argparse_name,
    fail,
    given_mode,
    is_argparse,
    joins_formatters,
)
from typethon.syntax.arguments import Bound, Parameters, bind, fixed_parameters, keyword_defaults, positional_defaults
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name, method_call
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.expressions import is_none, named
from typethon.syntax.names import loaded_names
from typethon.syntax.statements import after_imports, assigned_name, assigned_target, own_statements
from typethon.syntax.walk import copied, walk

PARSER_KEYS = ("prog", "usage", "description", "epilog", "formatter_class", "add_help", "allow_abbrev")
PARSER_KEYS += ("argument_default", "parents", "conflict_handler")
SUBPARSER_KEYS = ("title", "description", "prog", "dest", "required", "help", "metavar", "parser_class")
CHILD_KEYS = ("help", "aliases", "usage", "description", "epilog", "formatter_class", "add_help", "allow_abbrev")
CHILD_KEYS += ("prog", "parents", "conflict_handler")
ARGUMENT_KEYS = ("action", "nargs", "const", "default", "type", "choices", "required", "help", "metavar", "dest")
ARGUMENT_KEYS += ("version",)
ACTIONS = ("store", "store_const", "store_true", "store_false", "append", "extend", "count", "help", "version")
CONSUMERS = ("parse_args", "parse_known_args", "error", "exit")
CONSUMERS += ("print_help", "print_usage", "format_help", "format_usage")
PARSER_METHODS = ("add_argument", "add_argument_group", "add_mutually_exclusive_group", "add_subparsers")
PARSER_METHODS += ("set_defaults",)
SETS_UP = (*PARSER_METHODS, "add_parser")
DONE = object()
SETTINGS = {
    "parser": ("prog", "usage", "description", "epilog", "formatter_class", "allow_abbrev"),
    "subs": ("required", "dest", "metavar", "help"),
}
PLAIN: dict[str, object] = {"color": False} if sys.version_info >= (3, 14) else {}


@dataclass
class Node:
    kind: str
    real: object
    root: argparse.ArgumentParser


@dataclass
class Collected:
    roots: list[argparse.ArgumentParser] = field(default_factory=list)
    makers: dict[int, ast.stmt] = field(default_factory=dict)
    types: dict[int, TypeSpec] = field(default_factory=dict)
    envs: dict[int, dict[str, Node]] = field(default_factory=dict)
    factories: dict[str, Node] = field(default_factory=dict)
    removed: list[Function] = field(default_factory=list)
    kept: list[object] = field(default_factory=list)
    dropped: list[argparse.ArgumentParser] = field(default_factory=list)
    parents: set[int] = field(default_factory=set)
    functions: dict[str, Function] = field(default_factory=dict)
    handlers: list[ast.stmt] = field(default_factory=list)
    sites: dict[int, ast.Call] = field(default_factory=dict)
    own: OwnParsers = field(default_factory=OwnParsers)

    def drop(self, roots: list[argparse.ArgumentParser]) -> None:
        gone = {id(root) for root in roots}
        self.dropped += roots
        self.roots = [root for root in self.roots if id(root) not in gone]


T = TypeVar("T")


CALLED = re.compile(r"^[\w.]+\(\) ")


def attempt(call: ast.Call, made: Callable[[], T]) -> T:
    try:
        return made()
    except (ValueError, TypeError, argparse.ArgumentError) as e:
        raise fail(call, f"argparse rejects this call: {CALLED.sub('it is ', str(e))}") from None


def holder(base: "Node") -> argparse.ArgumentParser | argparse._ArgumentGroup:
    real = base.real
    assert isinstance(real, argparse.ArgumentParser | argparse._ArgumentGroup)
    return real


def dummy_type(name: str) -> object:
    def convert(text: str) -> str:
        return text

    convert.__name__ = name
    return convert


def real_type(spec: TypeSpec) -> object:
    if spec.conv in (CONV_PATH, CONV_FUNC):
        return dummy_type(spec.name)
    return {CONV_STR: str, CONV_INT: int, CONV_FLOAT: float}[spec.conv]


def sets_up(nodes: Sequence[ast.AST]) -> bool:
    return any(isinstance(n, ast.Attribute) and n.attr in SETS_UP for node in nodes for n in walk(node))


def is_silent(stmt: ast.stmt) -> bool:
    return isinstance(stmt, ast.Import | ast.ImportFrom | ast.Pass)


class Collector:
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        own = own_parsers(tree, errors)
        self.tree = tree
        self.errors = errors
        self.maker: ast.stmt = ast.Pass()
        self.functions = functions_by_name(tree.body)
        self.values = Values(tree, self.functions)
        self.found = Collected(functions=self.functions, own=own)
        self.env: dict[str, Node] = {}
        self.returned: Node | None = None
        self.helpers: dict[str, Function] = {}
        self.active: list[str] = []
        self.wrong: set[int] = set()

    def value_of(self, key: str, node: ast.expr) -> object:
        if key == "type":
            return real_type(self.values.type_spec(node))
        read = {
            "formatter_class": self.values.formatter,
            "parents": self.copied_parents,
            "parser_class": self.children_class,
        }.get(key)
        if read is not None:
            return read(node)
        if key == "action" and is_argparse(node, "BooleanOptionalAction"):
            return argparse.BooleanOptionalAction
        if key in ("default", "const") and named(node, self.functions):
            return FuncRef(node.id, given_mode(self.functions[node.id]))
        found = self.values.default(node) if key == "default" else self.values.literal(node)
        if key != "default" and isinstance(found, Written):
            raise self.values.unwritten(node)
        return found

    def copied_parents(self, node: ast.expr) -> list[argparse.ArgumentParser]:
        given = [self.receiver(item) for item in node.elts] if isinstance(node, ast.List | ast.Tuple) else [None]
        reals = [n.real for n in given if n is not None and isinstance(n.real, argparse.ArgumentParser)]
        if len(reals) != len(given):
            raise fail(node, "`parents=` is a list of parsers, written out")
        return [self.parent_copy(real) for real in reals]

    def parent_copy(self, real: argparse.ArgumentParser) -> argparse.ArgumentParser:
        found, made = self.found, copy.deepcopy(real)
        found.parents.add(id(real))
        found.kept.append(made)
        for old, new in zip(real._actions, made._actions, strict=True):
            found.types[id(new)] = found.types.get(id(old), PLAIN_SPEC)
            found.sites[id(new)] = found.sites.get(id(old), found.sites[id(real)])
        return made

    def keywords(self, call: ast.Call, allowed: tuple[str, ...], label: str) -> dict[str, object]:
        found: dict[str, object] = {}
        for kw in call.keywords:
            if kw.arg is None:
                raise fail(kw.value, f"`{label}` takes its options written out, not `**`")
            if kw.arg not in allowed:
                raise fail(
                    kw.value, f"`{kw.arg}` of `{label}` is not supported", f"`{label}` takes {', '.join(allowed)}"
                )
            found[kw.arg] = self.value_of(kw.arg, kw.value)
        return found

    def names(self, call: ast.Call, label: str, wanted: int | None = None) -> list[str]:
        given = [self.values.literal(a) for a in call.args]
        texts = [g for g in given if isinstance(g, str)]
        if len(texts) != len(given) or (wanted is not None and len(given) != wanted):
            raise fail(call, f"`{label}` is given its names as text written out")
        return texts

    def new_parser(self, call: ast.Call, made: type[argparse.ArgumentParser]) -> Node:
        kwargs = self.keywords(call, PARSER_KEYS, "ArgumentParser")
        if call.args:
            raise fail(call, '`ArgumentParser` takes its options as keywords, as `prog="name"`')
        kwargs.setdefault("prog", "@@PROG@@")
        kwargs.update(PLAIN)
        real = attempt(call, lambda: made(**kwargs))  # type: ignore
        self.found.roots.append(real)
        self.found.makers[id(real)] = self.maker
        self.found.sites[id(real)] = call
        return Node("parser", real, real)

    def add_argument(self, base: Node, call: ast.Call) -> None:
        names = self.names(call, "add_argument")
        kwargs = self.keywords(call, ARGUMENT_KEYS, "add_argument")
        spec = PLAIN_SPEC
        for kw in call.keywords:
            if kw.arg == "type":
                spec = self.values.type_spec(kw.value)
        if kwargs.get("action") not in (*ACTIONS, argparse.BooleanOptionalAction, None):
            raise fail(call, f"`action` is one of {', '.join(f'`{a}`' for a in ACTIONS)} or `BooleanOptionalAction`")
        if spec.conv in (CONV_PATH, CONV_FUNC) and kwargs.get("choices") is not None:
            raise fail(call, "`choices` with a `type=` function is not supported: give `int`, `float` or `str` choices")
        real = holder(base)
        action = attempt(call, lambda: real.add_argument(*names, **kwargs))  # type: ignore
        self.found.types[id(action)] = spec
        self.found.sites[id(action)] = call

    def set_defaults(self, base: Node, call: ast.Call) -> None:
        if call.args:
            raise fail(call, "`set_defaults` takes its defaults as keywords")
        values = {kw.arg: self.kept_default(kw.value) for kw in call.keywords if kw.arg is not None}
        if len(values) != len(call.keywords):
            raise fail(call, "`set_defaults` takes its defaults written out, not `**`")
        holder(base).set_defaults(**values)

    def kept_default(self, e: ast.expr) -> object:
        if not isinstance(e, ast.Lambda):
            return self.value_of("default", e)
        if loaded_names(e.body) & self.values.local or len(fixed_parameters(e.args)) != 1:
            raise fail(e, "a lambda of `set_defaults` takes the namespace and reads nothing of the function around it")
        name, args = f"$handler{len(self.found.handlers)}", copied(e.args)
        fixed_parameters(args)[0].annotation = placed(argparse_name("Namespace"), e)
        made = ast.FunctionDef(name, args, [placed(ast.Return(e.body), e)], [], None, None, type_params=[])
        self.functions[name] = placed(made, e)
        self.found.handlers.append(self.functions[name])
        return FuncRef(name, None)

    def group(self, base: Node, call: ast.Call, mutex: bool) -> Node:
        real = holder(base)
        if mutex:
            options = self.keywords(call, ("required",), "add_mutually_exclusive_group")
            return Node("mutex", attempt(call, lambda: real.add_mutually_exclusive_group(**options)), base.root)  # type: ignore
        options = self.keywords(call, ("title", "description"), "add_argument_group")
        texts = self.names(call, "add_argument_group")
        options.update(zip(("title", "description"), texts[:2], strict=False))
        return Node("group", attempt(call, lambda: real.add_argument_group(**options)), base.root)  # type: ignore

    def subparsers(self, base: Node, call: ast.Call) -> Node:
        real = base.real
        assert isinstance(real, argparse.ArgumentParser)
        options = self.keywords(call, SUBPARSER_KEYS, "add_subparsers")
        return Node("subs", attempt(call, lambda: real.add_subparsers(**options)), base.root)  # type: ignore

    def children_class(self, given: ast.expr) -> type:
        read = class_read(given)
        base = None if read is None or read is given else self.receiver(read)
        made = self.found.own.made(given) if base is None else type(base.real)
        if made is None:
            raise fail(given, "`parser_class` is `argparse.ArgumentParser` or a class of the program that extends it")
        return made

    def child(self, base: Node, call: ast.Call) -> Node:
        real = base.real
        assert isinstance(real, argparse._SubParsersAction)
        name = self.names(call, "add_parser", 1)[0]
        options = self.keywords(call, CHILD_KEYS, "add_parser")
        if "aliases" in options:
            aliases = options["aliases"]
            if not isinstance(aliases, list | tuple) or not all(isinstance(a, str) for a in aliases):
                raise fail(call, "`aliases` is a list of text written out")
        options.update(PLAIN)
        made = attempt(call, lambda: real.add_parser(name, **options))  # type: ignore
        self.found.sites[id(made)] = call
        return Node("parser", made, base.root)

    def method(self, base: Node, name: str, call: ast.Call) -> Node | object | None:
        if base.kind == "subs":
            return self.child(base, call) if name == "add_parser" else None
        if name == "add_argument":
            self.add_argument(base, call)
            return DONE
        if name == "set_defaults":
            self.set_defaults(base, call)
            return DONE
        if name in ("add_argument_group", "add_mutually_exclusive_group") and base.kind != "mutex":
            return self.group(base, call, name == "add_mutually_exclusive_group")
        if name == "add_subparsers" and base.kind == "parser":
            return self.subparsers(base, call)
        if name in PARSER_METHODS:
            raise fail(call, f"`{name}` does not fit a `{base.kind}` object of argparse")
        return None

    def receiver(self, e: ast.expr) -> Node | None:
        if isinstance(e, ast.Name):
            return self.env.get(e.id)
        found = self.evaluate(e)
        return found if isinstance(found, Node) else None

    def evaluate(self, e: ast.expr) -> Node | object | None:
        if isinstance(e, ast.Name):
            return self.env.get(e.id)
        if not isinstance(e, ast.Call):
            return None
        made = self.found.own.made(e.func)
        if made is not None:
            return self.new_parser(e, made)
        name, method = called_name(e), method_call(e)
        if name is not None:
            return self.found.factories.get(name) or self.helped(name, e)
        base = None if method is None else self.receiver(method[1].value)
        return None if base is None or method is None else self.method(base, method[1].attr, e)

    def helped(self, name: str, call: ast.Call) -> Node | object | None:
        function = self.functions.get(name)
        if function is None or name in self.active or function.args.vararg or not self.helps(function):
            return None
        defaults = {p.arg: d for p, d in [*positional_defaults(function.args), *keyword_defaults(function.args)]}
        required = [name for name, default in defaults.items() if default is None]
        found = bind(call, Parameters(list(defaults), len(positional_defaults(function.args)), required))
        if not isinstance(found, Bound) or found.extra or found.keywords:
            return None
        nodes = {p: node for p, a in found.given.items() if (node := self.receiver(a)) is not None}
        if not nodes:
            return None
        given = {**defaults, **found.given}
        values = {p: self.passed(a) for p, a in given.items() if p not in nodes and a is not None}
        self.helpers[name] = function
        return self.inlined(function, nodes, values)

    def helps(self, function: Function) -> bool:
        called = [n for n in map(called_name, walk(function)) if n is not None and n != function.name]
        return sets_up(function.body) or any(n in self.helpers for n in called)

    def passed(self, e: ast.expr) -> object:
        try:
            return self.value_of("default", e)
        except CompileError as error:
            return error

    def inlined(self, function: Function, nodes: dict[str, Node], values: dict[str, object]) -> Node | object:
        before, self.env = self.env, nodes
        returned, self.returned = self.returned, None
        self.active.append(function.name)
        try:
            with self.values.inside(function), self.values.binding(values):
                self.only_setup(own_statements(function), f"`{function.name}`")
            return DONE if self.returned is None else self.returned
        finally:
            self.active.pop()
            self.env, self.returned = before, returned

    def only_setup(self, body: list[ast.stmt], label: str) -> None:
        kept = [stmt for stmt in self.scan(body) if self.values.assigned(stmt) is None and not is_silent(stmt)]
        if kept:
            raise fail(kept[0], f"{label} builds a parser, so it holds only the parser's setup")

    def setup(self, stmt: ast.stmt) -> bool:
        if isinstance(stmt, ast.Assign | ast.AnnAssign):
            if self.changed(stmt):
                return True
            name = assigned_name(stmt)
            made = None if name is None or stmt.value is None else self.evaluate(stmt.value)
            if name is not None and isinstance(made, Node):
                self.env[name] = made
            return isinstance(made, Node)
        if isinstance(stmt, ast.Expr):
            return self.evaluate(stmt.value) is not None
        if isinstance(stmt, ast.Return):
            return self.gives(stmt)
        if isinstance(stmt, ast.For) and sets_up(stmt.body):
            return self.repeated(stmt)
        return isinstance(stmt, ast.If) and sets_up([*stmt.body, *stmt.orelse]) and self.chosen(stmt)

    def changed(self, stmt: ast.Assign | ast.AnnAssign) -> bool:
        target = assigned_target(stmt)
        owner = self.receiver(target.value) if isinstance(target, ast.Attribute) else None
        if owner is None or not isinstance(target, ast.Attribute) or stmt.value is None:
            return False
        if target.attr not in SETTINGS.get(owner.kind, ()):
            raise fail(stmt, f"`{target.attr}` of a parser cannot be set", "give it to the call that makes the parser")
        setattr(owner.real, target.attr, self.value_of(target.attr, stmt.value))
        return True

    def gives(self, stmt: ast.Return) -> bool:
        if stmt.value is None or is_none(stmt.value):
            return bool(self.active)
        found = self.evaluate(stmt.value)
        self.returned = found if isinstance(found, Node) else self.returned
        return isinstance(found, Node)

    def chosen(self, stmt: ast.If) -> bool:
        self.only_setup(stmt.body if self.values.literal(stmt.test) else stmt.orelse, "this `if`")
        return True

    def repeated(self, stmt: ast.For) -> bool:
        for item in self.values.items(stmt.iter):
            nodes, values = dict[str, Node](), dict[str, object]()
            for name, part in self.values.unpacked(stmt.target, item).items():
                node = self.receiver(part) if isinstance(part, ast.expr) else None
                if node is not None:
                    nodes[name] = node
                else:
                    values[name] = self.passed(part) if isinstance(part, ast.expr) else part
            self.env.update(nodes)
            with self.values.binding(values):
                self.only_setup(stmt.body, "this loop")
        return True

    def failed(self, stmt: ast.stmt) -> None:
        self.wrong.add(id(self.maker))
        name = assigned_name(stmt)
        value = stmt.value if isinstance(stmt, ast.Assign | ast.AnnAssign) else None
        method = None if value is None else method_call(value)
        real = argparse.ArgumentParser()
        self.found.dropped.append(real)
        subs = method is not None and method[1].attr == "add_subparsers"
        if name is not None:
            self.env[name] = Node("subs", real.add_subparsers(), real) if subs else Node("parser", real, real)

    def scan(self, body: list[ast.stmt]) -> list[ast.stmt]:
        kept: list[ast.stmt] = []
        for stmt in body:
            taken = False
            with self.errors.within():
                taken = self.setup(stmt)
                if not taken:
                    self.values.keep(stmt)
                    kept.append(stmt)
                    taken = True
            if not taken:
                self.failed(stmt)
        return kept

    def function(self, function: Function) -> None:
        self.maker, self.env, self.returned = function, {}, None
        body = own_statements(function)
        with self.values.inside(function):
            kept = self.scan(body)
            self.found.envs[id(function)] = self.env
            if self.returned is not None:
                self.found.factories[function.name] = self.returned
                self.replace(function, [s for s in body if isinstance(s, ast.Import | ast.ImportFrom)])
                self.only_setup(kept, f"`{function.name}`")
            elif len(kept) != len(body):
                function.body = kept or [placed(ast.Pass(), function)]

    def replace(self, function: Function, imports: list[ast.stmt]) -> None:
        if not imports:
            self.found.removed.append(function)
            return
        function.args = ast.arguments([], [], None, [], [], None, [])
        function.returns, function.body = placed(ast.Constant(None), function), imports

    def builds(self, function: Function) -> bool:
        return any(isinstance(n, ast.Call) and self.found.own.made(n.func) is not None for n in walk(function))

    def functions_in(self, functions: list[Function]) -> None:
        for function in functions:
            if function.name not in self.helpers:
                with self.errors.within():
                    self.function(function)

    def module(self, functions: list[Function]) -> None:
        self.env = {}
        body: list[ast.stmt] = []
        for stmt in self.tree.body:
            self.maker, taken = stmt, False
            known = len(self.errors.found)
            with self.errors.within():
                taken = stmt not in functions and self.setup(stmt)
            if len(self.errors.found) > known:
                self.failed(stmt)
            body += [] if taken else [stmt]
        self.tree.body = body
        self.found.envs[id(self.tree)] = self.env

    def collect(self) -> Collected:
        functions = list(self.functions.values())
        building = [f for f in functions if self.builds(f)]
        self.functions_in(building)
        self.module(functions)
        rest = [f for f in functions if f not in building]
        self.functions_in([f for f in rest if f.name not in self.helpers])
        methods = [m for node in self.tree.body if isinstance(node, ast.ClassDef) for m in node.body]
        self.functions_in([m for m in methods if isinstance(m, Function) and self.builds(m)])
        formatters = [n for n in self.values.classes.values() if joins_formatters(n)]
        removed = {id(node) for node in (*self.found.removed, *self.helpers.values(), *formatters)}
        self.tree.body = [s for s in self.tree.body if id(s) not in removed]
        at = after_imports(self.tree.body)
        self.tree.body[at:at] = self.found.handlers
        self.found.kept += self.found.roots
        self.found.roots = [r for r in self.found.roots if id(r) not in self.found.parents]
        self.found.drop([r for r in self.found.roots if id(self.found.makers[id(r)]) in self.wrong])
        return self.found
