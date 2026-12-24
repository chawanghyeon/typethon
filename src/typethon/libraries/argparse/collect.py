import argparse
import ast
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.syntax.astutil import placed
from typethon.syntax.contracts import mode_of
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.expressions import dotted_name, is_number, named, string_literal
from typethon.syntax.import_forms import reads_member
from typethon.syntax.statements import assigned_name, own_statements
from typethon.syntax.walk import walk
from typethon.validate.class_shape import constant, members

CONV_STR, CONV_INT, CONV_FLOAT, CONV_PATH, CONV_FUNC = range(5)
NAMED_CONVS = {"str": CONV_STR, "int": CONV_INT, "float": CONV_FLOAT}
RETURNS = ("int", "float", "str", "bool")
PARSER_KEYS = ("prog", "usage", "description", "epilog", "formatter_class", "add_help", "allow_abbrev")
PARSER_KEYS += ("argument_default",)
SUBPARSER_KEYS = ("title", "description", "prog", "dest", "required", "help", "metavar")
CHILD_KEYS = ("help", "aliases", "usage", "description", "epilog", "formatter_class", "add_help", "allow_abbrev")
ARGUMENT_KEYS = ("action", "nargs", "const", "default", "type", "choices", "required", "help", "metavar", "dest")
ARGUMENT_KEYS += ("version",)
FORMATTERS = (
    "HelpFormatter",
    "RawDescriptionHelpFormatter",
    "RawTextHelpFormatter",
    "ArgumentDefaultsHelpFormatter",
    "MetavarTypeHelpFormatter",
)
ACTIONS = ("store", "store_const", "store_true", "store_false", "append", "count", "help", "version")
CONSTANTS = ("SUPPRESS", "OPTIONAL", "ZERO_OR_MORE", "ONE_OR_MORE")
CONSUMERS = ("parse_args", "parse_known_args", "error", "exit")
CONSUMERS += ("print_help", "print_usage", "format_help", "format_usage")
PARSER_METHODS = ("add_argument", "add_argument_group", "add_mutually_exclusive_group", "add_subparsers")
PARSER_METHODS += ("set_defaults",)
DONE = object()
Function = ast.FunctionDef | ast.AsyncFunctionDef
PLAIN: dict[str, object] = {"color": False} if sys.version_info >= (3, 14) else {}


@dataclass(frozen=True)
class TypeSpec:
    conv: int
    name: str
    ann: str
    expr: str


@dataclass(frozen=True)
class FuncRef:
    name: str
    mode: str | None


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
    sites: dict[int, ast.Call] = field(default_factory=dict)


PLAIN_SPEC = TypeSpec(CONV_STR, "str", "str", "str")


def given_mode(function: ast.FunctionDef) -> str | None:
    first = function.args.args[0].annotation if function.args.args else None
    return None if first is None else mode_of(first)


def fail(node: ast.AST, message: str, advice: str | None = None) -> CompileError:
    return error_at(node, Code.UNSUPPORTED_SYNTAX, message, None if advice is None else help_only(advice))


def is_argparse(e: ast.expr, name: str) -> bool:
    return reads_member(e, "argparse", name)


def module_constants(tree: ast.Module) -> dict[str, ast.expr]:
    return {found[0]: found[1].value for stmt in tree.body if (found := constant(stmt)) is not None}


T = TypeVar("T")


def attempt(call: ast.Call, made: Callable[[], T]) -> T:
    try:
        return made()
    except (ValueError, TypeError, argparse.ArgumentError) as e:
        raise fail(call, f"argparse rejects this call: {e}") from None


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


class Collector:
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        self.tree = tree
        self.errors = errors
        self.maker: ast.stmt = ast.Pass()
        self.functions = members(tree)
        self.constants = module_constants(tree)
        self.found = Collected()
        self.depth = 0

    def literal(self, e: ast.expr) -> object:
        if isinstance(e, ast.Constant):
            return e.value
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub | ast.UAdd):
            value = self.literal(e.operand)
            if is_number(value):
                return -value if isinstance(e.op, ast.USub) else value
        if isinstance(e, ast.List | ast.Tuple):
            items = [self.literal(item) for item in e.elts]
            return items if isinstance(e, ast.List) else tuple(items)
        if isinstance(e, ast.Name) and e.id in self.constants and self.depth < len(self.constants):
            self.depth += 1
            try:
                return self.literal(self.constants[e.id])
            finally:
                self.depth -= 1
        return self.special(e)

    def special(self, e: ast.expr) -> object:
        for name in CONSTANTS:
            if is_argparse(e, name):
                return getattr(argparse, name)
        if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "range" and not e.keywords:
            numbers = [n for n in map(self.literal, e.args) if isinstance(n, int) and not isinstance(n, bool)]
            if 1 <= len(numbers) <= 3 and len(numbers) == len(e.args):
                return list(range(*numbers))
        raise fail(
            e,
            "argparse reads its options when the program is compiled, so this value must be written out",
            'use a literal such as `"text"`, `3` or `["a", "b"]`, or the name of a module constant',
        )

    def type_spec(self, node: ast.expr) -> TypeSpec:
        if isinstance(node, ast.Name) and node.id in NAMED_CONVS:
            return TypeSpec(NAMED_CONVS[node.id], node.id, node.id, node.id)
        path = dotted_name(node)
        if path in ("Path", "pathlib.Path"):
            return TypeSpec(CONV_PATH, "Path", path, path)
        if named(node, self.functions):
            return self.function_type(self.functions[node.id], node)
        raise fail(
            node,
            "`type=` takes `int`, `float`, `str`, `Path` or a function of the program, "
            "which is checked at compile time",
        )

    def function_type(self, function: ast.FunctionDef, at: ast.expr) -> TypeSpec:
        given = function.args
        result = function.returns.id if isinstance(function.returns, ast.Name) else None
        if len(given.args) != 1 or given.defaults or given.vararg or given.kwarg or given.kwonlyargs:
            raise fail(at, f"`{function.name}` takes one `str` parameter, as a `type=` function does")
        if result not in RETURNS:
            raise fail(
                at,
                f"`{function.name}` is a `type=` function, so its return annotation is `int`, `float`, `str` or `bool`",
            )
        return TypeSpec(CONV_FUNC, function.name, str(result), function.name)

    def value_of(self, key: str, node: ast.expr) -> object:
        if key == "type":
            return real_type(self.type_spec(node))
        if key == "formatter_class":
            if isinstance(node, ast.Attribute) and is_argparse(node, node.attr) and node.attr in FORMATTERS:
                return getattr(argparse, node.attr)
            raise fail(node, f"`formatter_class` is one of {', '.join(f'`argparse.{n}`' for n in FORMATTERS)}")
        if key == "action" and is_argparse(node, "BooleanOptionalAction"):
            return argparse.BooleanOptionalAction
        if key in ("default", "const") and isinstance(node, ast.Name) and node.id in self.functions:
            return FuncRef(node.id, given_mode(self.functions[node.id]))
        return self.literal(node)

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
        given = [string_literal(a) for a in call.args]
        if any(g is None for g in given) or (wanted is not None and len(given) != wanted):
            raise fail(call, f"`{label}` is given its names as text written out")
        return [g for g in given if g is not None]

    def new_parser(self, call: ast.Call) -> Node:
        kwargs = self.keywords(call, PARSER_KEYS, "ArgumentParser")
        if call.args:
            raise fail(call, '`ArgumentParser` takes its options as keywords, as `prog="name"`')
        kwargs.setdefault("prog", "@@PROG@@")
        kwargs.update(PLAIN)
        real = attempt(call, lambda: argparse.ArgumentParser(**kwargs))  # type: ignore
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
                spec = self.type_spec(kw.value)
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
        values = {kw.arg: self.value_of("default", kw.value) for kw in call.keywords if kw.arg is not None}
        if len(values) != len(call.keywords):
            raise fail(call, "`set_defaults` takes its defaults written out, not `**`")
        holder(base).set_defaults(**values)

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

    def receiver(self, e: ast.expr, env: dict[str, Node]) -> Node | None:
        if isinstance(e, ast.Name):
            return env.get(e.id)
        found = self.evaluate(e, env)
        return found if isinstance(found, Node) else None

    def evaluate(self, e: ast.expr, env: dict[str, Node]) -> Node | object | None:
        if not isinstance(e, ast.Call):
            return None
        func = e.func
        if is_argparse(func, "ArgumentParser"):
            return self.new_parser(e)
        if isinstance(func, ast.Name) and func.id in self.found.factories:
            return self.found.factories[func.id]
        if isinstance(func, ast.Attribute):
            base = self.receiver(func.value, env)
            return None if base is None else self.method(base, func.attr, e)
        return None

    def setup(self, stmt: ast.stmt, env: dict[str, Node], factory: Function | None) -> bool:
        if isinstance(stmt, ast.Assign | ast.AnnAssign):
            name = assigned_name(stmt)
            made = None if name is None or stmt.value is None else self.evaluate(stmt.value, env)
            if name is not None and isinstance(made, Node):
                env[name] = made
            return isinstance(made, Node)
        if isinstance(stmt, ast.Expr):
            return self.evaluate(stmt.value, env) is not None
        if isinstance(stmt, ast.Return) and factory is not None and isinstance(stmt.value, ast.Name):
            node = env.get(stmt.value.id)
            if node is not None:
                self.found.factories[factory.name] = node
            return node is not None
        return False

    def scan(self, body: list[ast.stmt], env: dict[str, Node], factory: Function | None) -> list[ast.stmt]:
        return [stmt for stmt in body if not self.setup(stmt, env, factory)]

    def function(self, function: Function) -> None:
        self.maker = function
        env: dict[str, Node] = {}
        body = own_statements(function)
        kept = self.scan(body, env, function)
        self.found.envs[id(function)] = env
        if function.name in self.found.factories:
            if kept:
                raise fail(function, f"`{function.name}` builds a parser, so it holds only the parser's setup")
            self.found.removed.append(function)
        elif len(kept) != len(body):
            function.body = kept or [placed(ast.Pass(), function)]

    def builds(self, function: Function) -> bool:
        return any(isinstance(n, ast.Call) and is_argparse(n.func, "ArgumentParser") for n in walk(function))

    def functions_in(self, functions: list[Function]) -> None:
        for function in functions:
            with self.errors.within():
                self.function(function)

    def module(self, functions: list[Function]) -> None:
        env: dict[str, Node] = {}
        body: list[ast.stmt] = []
        for stmt in self.tree.body:
            self.maker, taken = stmt, False
            with self.errors.within():
                taken = stmt not in functions and self.setup(stmt, env, None)
            body += [] if taken else [stmt]
        self.tree.body = body
        self.found.envs[id(self.tree)] = env

    def collect(self) -> Collected:
        functions = list(functions_by_name(self.tree.body).values())
        building = [f for f in functions if self.builds(f)]
        self.functions_in(building)
        self.module(functions)
        self.functions_in([f for f in functions if f not in building])
        removed = {id(f) for f in self.found.removed}
        self.tree.body = [s for s in self.tree.body if id(s) not in removed]
        return self.found
