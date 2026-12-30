import ast
from collections.abc import Container

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.function_names import LAMBDA, SUPER, nested
from typethon.syntax.annotation_parts import generic_name, type_names, unquoted
from typethon.syntax.arguments import keyword_defaults, positional_defaults
from typethon.syntax.astutil import in_library, placed, source_text
from typethon.syntax.calls import called_name, empty_table, gives_stream
from typethon.syntax.contracts import written_contract
from typethon.syntax.declarations import definition_names
from typethon.syntax.expressions import access_path, display_items, dotted_name, named
from typethon.syntax.imports import imports_in
from typethon.syntax.names import read_names, untaken
from typethon.syntax.new_nodes import declaring, loaded
from typethon.syntax.statements import assigned_value
from typethon.syntax.walk import children, copied, walk
from typethon.validate.class_shape import based_on, is_field
from typethon.validate.constant_shape import is_frozen_call
from typethon.validate.dataclass_shape import bound_in, is_field_call, unfit_part
from typethon.validate.module_values import built_names
from typethon.validate.type_names import ABSTRACT

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
INOUT, PROTOCOL, DATACLASS, DEFAULT, FACTORY = "inout", "Protocol", "dataclass", "default", "default_factory"
WORKED_OUT = (
    ast.Call,
    ast.Lambda,
    ast.List,
    ast.Dict,
    ast.Set,
    ast.ListComp,
    ast.DictComp,
    ast.SetComp,
    ast.Subscript,
    ast.JoinedStr,
    ast.IfExp,
    ast.BoolOp,
    ast.Compare,
)


def is_dataclass(node: ast.ClassDef) -> bool:
    return any(named(d, (DATACLASS,)) or called_name(d) == DATACLASS for d in node.decorator_list)


def field_keyword(value: ast.expr | None, name: str) -> ast.keyword | None:
    return next((kw for kw in value.keywords if kw.arg == name), None) if is_field_call(value) else None


def factory_function(name: str, written: ast.expr, annotation: ast.expr) -> ast.FunctionDef | None:
    if not isinstance(written, ast.Lambda) or bound_in(written) or unfit_part(written) is None:
        return None
    given = ast.arguments([], [], None, [], [], None, [])
    body: list[ast.stmt] = [ast.Return(written.body)]
    return placed(ast.FunctionDef(name, given, body, [], copied(annotation)), written)


def of_member(e: ast.AST, classes: set[str]) -> bool:
    return isinstance(e, ast.Attribute) and isinstance(e.value, ast.Attribute) and named(access_path(e)[0], classes)


def named_by(maker: str, tree: ast.Module) -> set[str]:
    made = [node for node in tree.body if called_name(assigned_value(node) or node) == maker]
    return {name for node in made for name in built_names(node)}


class Defaults:
    def __init__(self, tree: ast.Module, errors: Diagnostics, opaque: Container[str]) -> None:
        self.opaque = opaque
        self.modules = {i.local for i in imports_in(tree) if i.whole}
        self.taken = read_names(tree) | definition_names(walk(tree))
        self.errors = errors
        self.made: list[ast.stmt] = []
        self.factories: list[ast.stmt] = []
        self.values = set[str]()
        self.scoped = set[str]()
        classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
        self.classes = {node.name for node in classes}
        self.protocols = {node.name for node in classes if based_on(node, PROTOCOL)}
        self.new_types = named_by("NewType", tree)
        self.type_vars = named_by("TypeVar", tree)
        self.rebound = {name for n in walk(tree) if isinstance(n, ast.Global) for name in n.names}

    def note(self, node: ast.stmt) -> None:
        value = assigned_value(node)
        if value is not None and self.works_out(value):
            self.values.update(built_names(node))

    def of_opaque(self, e: ast.AST) -> bool:
        owner = dotted_name(e.value) if isinstance(e, ast.Attribute) else None
        if owner is None or owner.rpartition(".")[2] not in self.opaque:
            return False
        return owner not in self.modules or (isinstance(e, ast.Attribute) and e.attr.isupper())

    def works_out(self, e: ast.AST) -> bool:
        if isinstance(e, ast.Call) and (is_frozen_call(e) or named(e.func, self.new_types)):
            return any(self.works_out(item) for arg in e.args for item in display_items(arg) or [arg])
        if of_member(e, self.classes) or self.of_opaque(e):
            return True
        return isinstance(e, WORKED_OUT) or named(e, self.values) or any(map(self.works_out, children(e)))

    def stays(self, default: ast.expr, annotation: ast.expr | None) -> bool:
        if not self.rebound.isdisjoint(read_names(default)):
            return False
        untyped = isinstance(default, ast.Lambda) and annotation is None
        as_written = isinstance(default, ast.Name) or empty_table(default) or gives_stream(default) or untyped
        return as_written or not self.works_out(default) or not self.scoped.isdisjoint(read_names(default))

    def held_type(self, annotation: ast.expr | None) -> ast.expr | None:
        if annotation is None or named(unquoted(annotation), self.protocols):
            return None
        return None if generic_name(unquoted(annotation)) in ABSTRACT else copied(annotation)

    def held(self, owner: str, name: str, annotation: ast.expr | None, default: ast.expr) -> ast.expr:
        contract, written = (None, None) if annotation is None else written_contract(annotation)
        generic = not self.type_vars.isdisjoint(type_names(written))
        if contract == INOUT or generic or self.stays(default, written):
            return default
        name = untaken(f"{owner}__{name}", self.taken)
        self.errors.shown[name] = source_text(default)
        self.made.append(declaring(name, self.held_type(written), default, default))
        return loaded(name, default)

    def of(self, func: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        a = func.args
        a.defaults = [
            self.held(func.name, arg.arg, arg.annotation, value)
            for arg, value in positional_defaults(a)
            if value is not None
        ]
        a.kw_defaults = [
            None if d is None else self.held(func.name, arg.arg, arg.annotation, d) for arg, d in keyword_defaults(a)
        ]

    def of_factory(self, owner: str, item: ast.AnnAssign) -> None:
        keyword = field_keyword(item.value, FACTORY)
        if keyword is None:
            return
        name = nested(owner, f"{LAMBDA}{SUPER}{source_text(item.target)}")
        function = factory_function(name, keyword.value, item.annotation)
        if function is not None:
            self.factories.append(function)
            keyword.value = loaded(name, keyword.value)

    def of_field(self, owner: str, item: ast.AnnAssign) -> None:
        keyword = field_keyword(item.value, DEFAULT)
        value = item.value if keyword is None else keyword.value
        displayed = isinstance(value, ast.List | ast.Dict | ast.Set)
        if value is None or displayed or (keyword is None and is_field_call(value)):
            return
        assert isinstance(item.target, ast.Name)
        kept = self.held(owner, item.target.id, item.annotation, value)
        if keyword is None:
            item.value = kept
        else:
            keyword.value = kept

    def of_class(self, node: ast.ClassDef) -> None:
        self.scoped = {name for item in node.body for name in built_names(item)}
        self.scoped |= {item.name for item in node.body if isinstance(item, FUNCTIONS)}
        for item in node.body:
            if isinstance(item, FUNCTIONS):
                self.of(item)
            elif is_field(item) and is_dataclass(node):
                self.of_factory(node.name, item)
                self.of_field(node.name, item)
        self.scoped = set()


def keep_default_values(tree: ast.Module, errors: Diagnostics, opaque: Container[str]) -> None:
    defaults, body = Defaults(tree, errors, opaque), list[ast.stmt]()
    for node in tree.body:
        if isinstance(node, FUNCTIONS) and not in_library(node):
            defaults.of(node)
        elif isinstance(node, ast.ClassDef) and not in_library(node):
            defaults.of_class(node)
        defaults.note(node)
        body += [*defaults.made, node, *defaults.factories]
        defaults.made, defaults.factories = [], []
    tree.body = body
