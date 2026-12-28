import argparse
import ast
import copy
import re
import sys
from collections.abc import Callable, Container, Sequence
from dataclasses import dataclass, field
from typing import TypeVar

from typethon.diagnostics.errors import CompileError, Diagnostics
from typethon.libraries.argparse.run import TOKEN
from typethon.libraries.argparse.subclasses import OwnParsers, class_read, own_parsers
from typethon.libraries.argparse.texts import plain_terminal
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
from typethon.syntax.arguments import Bound, Parameters, bind, defaults_by_name, fixed_parameters, positional_defaults
from typethon.syntax.astutil import placed
from typethon.syntax.calls import call_args, called_name, calls_within, method_call
from typethon.syntax.declarations import functions_by_name
from typethon.syntax.expressions import is_constant, is_none, named
from typethon.syntax.names import loaded_names, names_within
from typethon.syntax.new_nodes import called, indexed
from typethon.syntax.scopes import bound_in, parameter_names
from typethon.syntax.statements import after_imports, assigned_name, assigned_target, is_block, own_statements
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
TEXTS = {
    "ArgumentParser": ("description", "epilog"),
    "add_parser": ("help", "description", "epilog"),
    "add_argument": ("help", "version"),
    "add_subparsers": ("help",),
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
    written: list[Written] = field(default_factory=list)
    progs: dict[int, Written] = field(default_factory=dict)
    notes: int = 0
    taking: set[str] = field(default_factory=set)
    calls: dict[int, Node] = field(default_factory=dict)
    handed: set[tuple[int, str]] = field(default_factory=set)
    constants: dict[str, ast.expr] = field(default_factory=dict)
    converters: set[str] = field(default_factory=set)
    asked: dict[tuple[int, str], list[set[object]]] = field(default_factory=dict)

    def made_by(self, call: ast.expr) -> Node | None:
        return self.calls.get(id(call)) or self.factories.get(called_name(call) or "")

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


def hands_on(call: ast.Call, names: Container[str]) -> bool:
    return any(named(a, names) for a in call_args(call))


def builder_names(functions: list[Function]) -> set[str]:
    found = {f.name for f in functions if sets_up(f.body)}
    calls = {f.name: calls_within(f) for f in functions}
    params = {f.name: parameter_names(f.args) for f in functions}
    grown = True
    while grown:
        more = {f for f, made in calls.items() if any(called_name(c) in found and hands_on(c, params[f]) for c in made)}
        grown = not more <= found
        found |= more
    return found


def set_member(node: ast.AST, names: Container[str]) -> bool:
    return isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) and named(node.value, names)


def stored_in(nodes: Sequence[ast.AST]) -> set[str]:
    return set[str]().union(*(bound_in(node)[0] for node in nodes))


class Collector:
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        own = own_parsers(tree, errors)
        self.tree = tree
        self.errors = errors
        self.maker: ast.stmt = ast.Pass()
        self.functions = functions_by_name(tree.body)
        self.values = Values(tree, self.functions)
        self.found = Collected(functions=self.functions, own=own, written=self.values.kept)
        self.found.constants = self.values.constants
        self.env: dict[str, Node] = {}
        self.nested: dict[str, Function] = {}
        self.returned: Node | None = None
        self.helpers: dict[str, Function] = {}
        self.active: list[str] = []
        self.wrong: set[int] = set()
        self.builders = builder_names([*self.functions.values()])
        self.left = ""
        self.looping = False
        self.shown = 0

    def option(self, key: str, node: ast.expr, label: str) -> object:
        if key == "prog" and label == "ArgumentParser":
            return self.values.text(node)
        if key not in TEXTS.get(label, ()):
            return self.value_of(key, node)
        found = self.values.text(node)
        return found.shown() if isinstance(found, Written) else found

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
        found = self.values.default(node) if key == "default" else self.values.ordered(node)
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
        for name, value in self.options(call, label).items():
            if name not in allowed:
                raise fail(value, f"`{name}` of `{label}` is not supported", f"`{label}` takes {', '.join(allowed)}")
            found[name] = self.option(name, value, label)
        return found

    def options(self, call: ast.Call, label: str) -> dict[str, ast.expr]:
        found: dict[str, ast.expr] = {}
        for kw in call.keywords:
            given = {kw.arg: kw.value} if kw.arg is not None else self.entries(kw.value, label)
            twice = found.keys() & given.keys()
            if twice:
                raise fail(kw.value, f"`{label}` is given `{min(twice)}` twice")
            found |= given
        return found

    def entries(self, table: ast.expr, label: str) -> dict[str, ast.expr]:
        held: object = None
        if isinstance(table, ast.Dict) and None not in table.keys:
            held = {self.values.literal(k): v for k, v in zip(table.keys, table.values, strict=True) if k is not None}
        else:
            held = self.values.literal(table)
        keys = list(held) if isinstance(held, dict) else [None]
        texts: dict[str, ast.expr] = {
            k: indexed(table, placed(ast.Constant(k), table), table) for k in keys if isinstance(k, str)
        }
        if isinstance(table, ast.Dict) and isinstance(held, dict):
            texts = {k: held[k] for k in texts}
        if len(texts) != len(keys):
            raise fail(
                table,
                f"the options that `**` gives to `{label}` must be a dict known when the program is compiled",
                "write them as keywords, or in a dict of the module whose keys are texts",
            )
        return texts

    def names(self, call: ast.Call, label: str, wanted: int | None = None) -> list[str]:
        given: list[object] = []
        for a in call.args:
            found = self.values.literal(a.value if isinstance(a, ast.Starred) else a)
            given += found if isinstance(a, ast.Starred) and isinstance(found, list | tuple) else [found]
        texts = [g for g in given if isinstance(g, str)]
        if len(texts) != len(given) or (wanted is not None and len(given) != wanted):
            raise fail(call, f"`{label}` is given its names as text written out")
        return texts

    def new_parser(self, call: ast.Call, made: type[argparse.ArgumentParser]) -> Node:
        kwargs = self.keywords(call, PARSER_KEYS, "ArgumentParser")
        if call.args:
            raise fail(call, '`ArgumentParser` takes its options as keywords, as `prog="name"`')
        prog = kwargs.get("prog")
        kwargs["prog"] = TOKEN if prog is None or isinstance(prog, Written) else prog
        kwargs.update(PLAIN)
        real = attempt(call, lambda: made(**kwargs))  # type: ignore
        if isinstance(prog, Written):
            self.found.progs[id(real)] = prog
        self.found.roots.append(real)
        self.found.makers[id(real)] = self.maker
        self.found.sites[id(real)] = call
        return Node("parser", real, real)

    def add_argument(self, base: Node, call: ast.Call) -> None:
        names = self.names(call, "add_argument")
        kwargs = self.keywords(call, ARGUMENT_KEYS, "add_argument")
        given = self.options(call, "add_argument").get("type")
        spec = PLAIN_SPEC if given is None else self.values.type_spec(given)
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
        given = self.options(call, "set_defaults")
        holder(base).set_defaults(**{name: self.kept_default(value) for name, value in given.items()})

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
        if isinstance(e, ast.Subscript):
            held = self.commands_of(e.value)
            return None if held is None else held.get(str(self.values.literal(e.slice)))
        return self.evaluated_call(e) if isinstance(e, ast.Call) else None

    def evaluated_call(self, e: ast.Call) -> Node | object | None:
        made = self.found.own.made(e.func)
        if made is not None:
            return self.new_parser(e, made)
        name, method = called_name(e), method_call(e)
        if isinstance(e.func, ast.Subscript) and hands_on(e, self.env):
            found = self.values.literal(e.func)
            name = found.name if isinstance(found, FuncRef) else None
        if name is not None:
            return self.found.factories.get(name) or self.by_name(name, e)
        base = None if method is None else self.receiver(method[1].value)
        return None if base is None or method is None else self.method(base, method[1].attr, e)

    def by_name(self, name: str, call: ast.Call) -> Node | object | None:
        if name != "setattr" or len(call.args) != 3 or call.keywords:
            return self.helped(name, call)
        owner = self.receiver(call.args[0])
        attr = None if owner is None else self.values.literal(call.args[1])
        if owner is None or not isinstance(attr, str):
            return None
        self.configure(owner, attr, call.args[2], call)
        return DONE

    def commands_of(self, e: ast.expr) -> dict[str, Node] | None:
        base = self.receiver(e.value) if isinstance(e, ast.Attribute) and e.attr == "choices" else None
        real = None if base is None else base.real
        if base is None or not isinstance(real, argparse._SubParsersAction):
            return None
        return {name: Node("parser", child, base.root) for name, child in real._name_parser_map.items()}

    def looped(self, e: ast.expr) -> list[object] | None:
        if isinstance(e, ast.Call) and called_name(e) in ("list", "tuple") and len(e.args) == 1:
            return self.looped(e.args[0])
        method = method_call(e)
        held = self.commands_of(e if method is None else method[1].value)
        if held is None:
            return None
        kinds: dict[str, list[object]] = {"keys": [*held], "values": [*held.values()], "items": [*held.items()]}
        return kinds.get("keys" if method is None else method[1].attr)

    def adds(self, nodes: Sequence[ast.AST], names: set[str]) -> bool:
        parts = [n for node in nodes for n in walk(node)]
        calls = [n for n in parts if isinstance(n, ast.Call)]
        return any(set_member(n, names) for n in parts) or any(self.adds_to(call, names) for call in calls)

    def adds_to(self, call: ast.Call, names: set[str]) -> bool:
        name, method = called_name(call), method_call(call)
        if method is not None and method[1].attr in SETS_UP and loaded_names(method[1].value) & names:
            return True
        helper = name in self.builders or name == "setattr" or isinstance(call.func, ast.Subscript)
        return name in self.nested or (helper and hands_on(call, names))

    def makes(self, nodes: Sequence[ast.AST]) -> bool:
        calls = [call for node in nodes for call in calls_within(node)]
        given = (*self.found.factories, *self.found.taking)
        return any(self.found.own.made(call.func) is not None or called_name(call) in given for call in calls)

    def loops_setup(self, stmt: ast.For) -> bool:
        shown = self.values.shown(stmt.iter)
        parts = shown.elts if isinstance(shown, ast.List | ast.Tuple) else []
        given = self.looped(stmt.iter) is not None or any(loaded_names(part) & self.env.keys() for part in parts)
        targets = {n.id for n in names_within(stmt.target)} if given else set[str]()
        makes = sets_up(stmt.body) and self.makes(stmt.body)
        return makes or self.adds([*stmt.body, *stmt.orelse], {*self.env, *targets})

    def helped(self, name: str, call: ast.Call) -> Node | object | None:
        nested, taking = name in self.nested, name in self.found.taking
        function = self.nested[name] if nested else self.functions.get(name)
        if function is None or name in self.active or function.args.vararg:
            return None
        if not taking and not (self.helps(function) if nested else name in self.builders):
            return None
        defaults = defaults_by_name(function.args)
        required = [name for name, default in defaults.items() if default is None]
        found = bind(call, Parameters(list(defaults), len(positional_defaults(function.args)), required))
        if not isinstance(found, Bound) or found.extra or found.keywords:
            return None
        nodes = {p: node for p, a in found.given.items() if (node := self.receiver(a)) is not None}
        if not nodes and not nested and not taking:
            return None
        given = {**defaults, **found.given}
        values = {p: self.passed(a) for p, a in given.items() if p not in nodes and a is not None}
        if not nested:
            self.helpers[name] = function
        made = self.inlined(function, nodes, values, nested)
        if taking and isinstance(made, Node):
            self.found.calls[id(call)] = made
            self.found.kept.append(call)
        return made

    def helps(self, function: Function) -> bool:
        own = parameter_names(function.args)
        around = set(self.env) - own - bound_in(function)[0]
        calls = [call for call in calls_within(function) if called_name(call) != function.name]
        handed = any(called_name(call) in self.builders and hands_on(call, own) for call in calls)
        return sets_up(function.body) or handed or any(self.adds_to(call, around) for call in calls)

    def passed(self, e: ast.expr) -> object:
        found = self.values.entry(e)
        try:
            return self.value_of("default", e) if isinstance(found, CompileError) else found
        except CompileError as error:
            return error

    def inlined(
        self, function: Function, nodes: dict[str, Node], values: dict[str, object], nested: bool
    ) -> Node | object:
        before, returned = (self.env, self.nested, self.left), self.returned
        own = set().union(*bound_in(function))
        around = {name: node for name, node in self.env.items() if nested and name not in own}
        self.env, self.nested, self.returned = {**around, **nodes}, dict(self.nested) if nested else {}, None
        self.active.append(function.name)
        try:
            with self.values.inside(function, nested), self.values.binding(values):
                self.only_setup(own_statements(function), f"`{function.name}`")
            return DONE if self.returned is None else self.returned
        finally:
            self.active.pop()
            (self.env, self.nested, self.left), self.returned = before, returned

    def only_setup(self, body: list[ast.stmt], label: str) -> None:
        noting, self.values.noting = self.values.noting, False
        try:
            scanned = self.scan(body)
        finally:
            self.values.noting = noting
        kept = [stmt for stmt in scanned if self.values.assigned(stmt) is None and not is_silent(stmt)]
        if kept:
            raise fail(kept[0], f"{label} builds a parser, so it holds only the parser's setup")

    def setup(self, stmt: ast.stmt) -> bool:
        if isinstance(stmt, ast.FunctionDef):
            if stmt.decorator_list or not self.helps(stmt):
                return False
            self.nested[stmt.name] = stmt
            return True
        if isinstance(stmt, ast.For):
            return self.loops_setup(stmt) and self.repeated(stmt)
        if isinstance(stmt, ast.If):
            return self.branched(stmt)
        if isinstance(stmt, ast.Break | ast.Continue) and self.looping:
            self.left = "break" if isinstance(stmt, ast.Break) else "continue"
            return True
        return self.sets(stmt)

    def sets(self, stmt: ast.stmt) -> bool:
        if isinstance(stmt, ast.Assign | ast.AnnAssign):
            return self.changed(stmt) or self.assigns(stmt)
        if isinstance(stmt, ast.Expr):
            return self.evaluate(stmt.value) is not None
        if isinstance(stmt, ast.Return):
            return self.gives(stmt)
        if isinstance(stmt, ast.Try | ast.With) and self.makes([stmt]):
            self.scan_blocks(stmt)
        return False

    def assigns(self, stmt: ast.Assign | ast.AnnAssign) -> bool:
        name = assigned_name(stmt)
        made = None if name is None or stmt.value is None else self.evaluate(stmt.value)
        if name is None or not isinstance(made, Node):
            return False
        before = self.env.get(name)
        if before is not None and before.root is not made.root and before.root not in self.found.dropped:
            raise fail(stmt, f"`{name}` already holds another parser", "give each parser a name of its own")
        self.env[name] = made
        return True

    def branched(self, stmt: ast.If) -> bool:
        body = [*stmt.body, *stmt.orelse]
        if self.looping or self.active or self.adds(body, set(self.env) - stored_in(body)):
            return self.chosen(stmt)
        if self.makes(body):
            self.scan_blocks(stmt)
        return False

    def scan_blocks(self, stmt: ast.stmt | ast.ExceptHandler) -> None:
        for _, block in ast.iter_fields(stmt):
            if is_block(block):
                block[:] = self.scan(block) or [placed(ast.Pass(), stmt)]
        for handler in stmt.handlers if isinstance(stmt, ast.Try) else []:
            self.scan_blocks(handler)

    def changed(self, stmt: ast.Assign | ast.AnnAssign) -> bool:
        target = assigned_target(stmt)
        owner = self.receiver(target.value) if isinstance(target, ast.Attribute) else None
        if owner is None or not isinstance(target, ast.Attribute) or stmt.value is None:
            return False
        self.configure(owner, target.attr, stmt.value, stmt)
        return True

    def configure(self, owner: Node, attr: str, value: ast.expr, at: ast.stmt | ast.expr) -> None:
        if attr == "color" and owner.kind == "parser" and is_constant(value, False):
            return
        if attr not in SETTINGS.get(owner.kind, ()):
            raise fail(at, f"`{attr}` of a parser cannot be set", "give it to the call that makes the parser")
        label = "ArgumentParser" if owner.kind == "parser" and attr != "prog" else "add_subparsers"
        setattr(owner.real, attr, self.option(attr, value, label))

    def gives(self, stmt: ast.Return) -> bool:
        if stmt.value is None or is_none(stmt.value):
            self.left = "return" if self.active else self.left
            return bool(self.active)
        found = self.evaluate(stmt.value)
        self.returned = found if isinstance(found, Node) else self.returned
        self.left = "return" if isinstance(found, Node) and not self.values.noting else self.left
        return isinstance(found, Node)

    def chosen(self, stmt: ast.If) -> bool:
        self.only_setup(stmt.body if self.values.condition(stmt.test) else stmt.orelse, "this `if`")
        return True

    def repeated(self, stmt: ast.For) -> bool:
        looping, self.looping = self.looping, True
        try:
            self.rounds(stmt)
        finally:
            self.looping = looping
        broke, self.left = self.left == "break", self.left if self.left == "return" else ""
        if not broke and not self.left:
            self.only_setup(stmt.orelse, "this loop")
        return True

    def rounds(self, stmt: ast.For) -> None:
        given = self.looped(stmt.iter)
        for item in self.values.items(stmt.iter) if given is None else given:
            nodes, values = dict[str, Node](), dict[str, object]()
            for name, part in self.values.unpacked(stmt.target, item).items():
                node = self.receiver(part) if isinstance(part, ast.expr) else part
                if isinstance(node, Node):
                    nodes[name] = node
                else:
                    values[name] = self.passed(part) if isinstance(part, ast.expr) else part
            self.env.update(nodes)
            with self.values.binding(values):
                self.only_setup(stmt.body, "this loop")
            if self.left not in ("", "continue"):
                return
            self.left = ""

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
            if self.left:
                break
            taken, self.shown = False, len(self.values.notes)
            with self.errors.within():
                taken = self.setup(stmt)
                kept += [self.note(k) for k in range(self.shown, len(self.values.notes))]
                self.shown = len(self.values.notes)
                if not taken:
                    self.take_calls(stmt)
                    self.values.keep(stmt)
                    kept.append(stmt)
                    taken = True
            if not taken:
                self.failed(stmt)
        return kept

    def take_calls(self, stmt: ast.stmt) -> None:
        for call in calls_within(stmt):
            if called_name(call) in self.found.taking and id(call) not in self.found.calls:
                self.evaluate(call)

    def note(self, k: int) -> ast.stmt:
        given = self.values.notes[k]
        return placed(ast.Expr(called("_argp_note", [placed(ast.Constant(k), given), given], given)), given)

    def function(self, function: Function) -> None:
        self.maker, self.env, self.nested, self.returned = function, {}, {}, None
        self.left = ""
        body, first = own_statements(function), len(self.values.notes)
        with self.values.inside(function):
            self.values.noting = True
            try:
                kept = self.scan(body)
            finally:
                self.values.noting = False
            self.found.envs[id(function)] = self.env
            if self.returned is not None:
                self.found.factories[function.name] = self.returned
                self.replace(function, [s for s in body if isinstance(s, ast.Import | ast.ImportFrom)])
                if len(self.values.notes) > first:
                    raise self.values.local_text(self.values.notes[first])
                self.left = ""
                self.only_setup(kept, f"`{function.name}`")
            elif kept != body:
                function.body = kept or [placed(ast.Pass(), function)]

    def replace(self, function: Function, imports: list[ast.stmt]) -> None:
        if not imports:
            self.found.removed.append(function)
            return
        function.args = ast.arguments([], [], None, [], [], None, [])
        function.returns, function.body = placed(ast.Constant(None), function), imports

    def builds(self, function: Function) -> bool:
        return any(isinstance(n, ast.Call) and self.found.own.made(n.func) is not None for n in walk(function))

    def takes_options(self, function: Function) -> bool:
        given = function.args
        made = [n for n in walk(function) if isinstance(n, ast.Assign | ast.AnnAssign) and self.is_made(n.value)]
        names = {assigned_name(n) for n in made}
        returned = [n.value for n in walk(function) if isinstance(n, ast.Return)]
        gives = any(self.is_made(e) or (isinstance(e, ast.Name) and e.id in names) for e in returned)
        reads = any(loaded_names(stmt) & parameter_names(given) for stmt in function.body)
        return gives and reads and given.vararg is None and given.kwarg is None

    def is_made(self, e: ast.expr | None) -> bool:
        return isinstance(e, ast.Call) and self.found.own.made(e.func) is not None

    def functions_in(self, functions: list[Function]) -> None:
        for function in functions:
            if function.name not in self.helpers:
                with self.errors.within():
                    self.function(function)

    def module(self, functions: list[Function]) -> None:
        self.env, self.nested, self.left = {}, {}, ""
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
        with plain_terminal():
            return self.collected()

    def collected(self) -> Collected:
        functions = list(self.functions.values())
        building = [f for f in functions if self.builds(f)]
        taking = [f for f in building if self.takes_options(f)]
        self.found.taking = {f.name for f in taking}
        self.functions_in([f for f in building if f not in taking])
        self.module(functions)
        rest = [f for f in functions if f not in building]
        self.functions_in([f for f in rest if f.name not in self.helpers])
        methods = [m for node in self.tree.body if isinstance(node, ast.ClassDef) for m in node.body]
        self.functions_in([m for m in methods if isinstance(m, Function) and self.makes([m])])
        self.found.taking &= self.helpers.keys()
        self.functions_in(taking)
        formatters = [n for n in self.values.classes.values() if joins_formatters(n)]
        removed = {id(node) for node in (*self.found.removed, *self.helpers.values(), *formatters)}
        self.tree.body = [s for s in self.tree.body if id(s) not in removed]
        at = after_imports(self.tree.body)
        self.tree.body[at:at] = self.found.handlers
        unused = self.values.only_for_parsers(self.tree)
        self.tree.body = [s for s in self.tree.body if assigned_name(s) not in unused]
        self.found.notes = len(self.values.notes)
        self.found.kept += self.found.roots
        self.found.roots = [r for r in self.found.roots if id(r) not in self.found.parents]
        self.found.drop([r for r in self.found.roots if id(self.found.makers[id(r)]) in self.wrong])
        return self.found
