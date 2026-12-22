import ast
import copy
from typing import TypeVar

from typethon.astutil import (
    field_name,
    in_order,
    loaded,
    named,
    placed,
    side_by_side,
    subscripts,
    unquoted,
)
from typethon.class_shape import base_name, initializer, is_field, members, method_decorator, validate_class_body
from typethon.codes import Code
from typethon.dataclass_init import POST_INIT
from typethon.dataclass_shape import class_options
from typethon.errors import Diagnostics, Note, error_at, help_only, span_of
from typethon.program import inherited
from typethon.special import GENERATED, SPECIAL
from typethon.syntax import Module

Copies = dict[ast.FunctionDef, Note]
N = TypeVar("N", bound=ast.AST)
TypeArgs = dict[str, ast.expr]


class TypeArguments(ast.NodeTransformer):
    def __init__(self, types: TypeArgs) -> None:
        self.types = types

    def visit_Name(self, node: ast.Name) -> ast.expr:
        found = self.types.get(node.id)
        return node if found is None else placed(copy.deepcopy(found), node)

    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.annotation = node.annotation and unquoted(node.annotation)
        self.generic_visit(node)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        node.returns = node.returns and unquoted(node.returns)
        self.generic_visit(node)
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AnnAssign:
        node.annotation = unquoted(node.annotation)
        self.generic_visit(node)
        return node


def type_arguments(cls: ast.ClassDef, base: ast.ClassDef, generic_classes: dict[str, tuple[str, ...]]) -> TypeArgs:
    given = cls.bases[0]
    if not isinstance(given, ast.Subscript):
        return {}
    return dict(zip(generic_classes[base.name], subscripts(given), strict=True))


def declared_fields(cls: ast.ClassDef) -> list[str]:
    return [field_name(item) for item in cls.body if is_field(item)]


def built_fields(cls: ast.ClassDef) -> list[str]:
    if cls.decorator_list:
        return declared_fields(cls)
    init = initializer(cls)
    assert init is not None
    receiver = init.args.args[0].arg
    stores = [
        n
        for n in ast.walk(init)
        if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and named(n.value, (receiver,))
    ]
    ordered = in_order(stores)
    return list(dict.fromkeys(n.attr for n in ordered))


def duplicate(node: N, unpacked: set[ast.Assign]) -> N:
    copied = copy.deepcopy(node)
    unpacked |= {b for a, b in side_by_side(node, copied) if a in unpacked and isinstance(b, ast.Assign)}
    return copied


def super_call(e: ast.AST) -> bool:
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "super"


class SuperCalls(ast.NodeTransformer):
    def __init__(
        self, base: ast.ClassDef, called: ast.expr, method: ast.FunctionDef, unpacked: set[ast.Assign]
    ) -> None:
        self.base = base
        self.called = called
        self.method = method
        self.unpacked = unpacked
        self.needed: dict[str, ast.FunctionDef] = {}

    def receiver(self, node: ast.AST) -> str:
        if method_decorator(self.method) == "staticmethod" or not self.method.args.args:
            raise error_at(node, Code.INVALID_CALL, "a static method has no object for `super()` to start from")
        return self.method.args.args[0].arg

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        call = node.value
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and super_call(call.func.value)):
            self.generic_visit(node)
            return node
        if call.func.attr != "__init__":
            self.generic_visit(node)
            return node
        if self.method.name != "__init__":
            raise error_at(
                call,
                Code.INVALID_CALL,
                f"`super().__init__()` builds the fields of `{self.base.name}` only inside `__init__`",
                help_only("assign the fields this method changes"),
            )
        receiver = self.receiver(node)
        if initializer(self.base) is None and not self.base.decorator_list:
            return self.bare_base(node, call)
        fields = [ast.Attribute(loaded(receiver, call), f, ast.Store()) for f in built_fields(self.base)]
        target = ast.Tuple([placed(f, call) for f in fields], ast.Store())
        built = ast.Call(placed(copy.deepcopy(self.called), call.func), call.args, call.keywords)
        assign = ast.Assign([placed(target, call)], placed(built, call))
        self.unpacked.add(assign)
        return placed(assign, node)

    def bare_base(self, node: ast.Expr, call: ast.Call) -> ast.stmt:
        if call.args or call.keywords:
            raise error_at(
                call,
                Code.INVALID_ARGUMENTS,
                f"`{self.base.name}` has no `__init__` and no fields, so `super().__init__()` takes no arguments",
            )
        return placed(ast.Pass(), node)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if super_call(node):
            raise error_at(node, Code.INVALID_CALL, "`super()` is used only as `super().name`")
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not super_call(node.value):
            self.generic_visit(node)
            return node
        assert isinstance(node.value, ast.Call)
        if node.value.args or node.value.keywords:
            raise error_at(node.value, Code.INVALID_CALL, "`super()` takes no arguments here")
        if node.attr == "__init__":
            raise error_at(node, Code.INVALID_CALL, "`super().__init__(...)` is a statement of its own")
        found = members(self.base).get(node.attr)
        if found is None or (node.attr.startswith("__") and node.attr not in (*SPECIAL, POST_INIT)):
            raise error_at(node, Code.UNRESOLVED_ATTRIBUTE, f"`{self.base.name}` has no method `{node.attr}`")
        name = inherited(node.attr, self.base.name)
        self.needed[name] = found
        attribute = ast.Attribute(loaded(self.receiver(node), node.value), name, node.ctx)
        return placed(attribute, node)


def merged_fields(cls: ast.ClassDef, base: ast.ClassDef, types: TypeArgs) -> list[ast.stmt]:
    fields = {field_name(item): TypeArguments(types).visit(copy.deepcopy(item)) for item in base.body if is_field(item)}
    own = [item for item in cls.body if is_field(item)]
    fields |= {field_name(item): item for item in own}
    return [*fields.values(), *(item for item in cls.body if not is_field(item))]


def require_same_frozen(cls: ast.ClassDef, base: ast.ClassDef) -> None:
    mine, theirs = class_options(cls), class_options(base)
    if mine is None or theirs is None or mine.frozen == theirs.frozen:
        return
    kind = "a frozen dataclass from a non-frozen one" if mine.frozen else "a non-frozen dataclass from a frozen one"
    raise error_at(
        cls.decorator_list[0],
        Code.INVALID_CLASS_DEFINITION,
        f"cannot inherit {kind}, as CPython refuses",
        help_only(f"give `{cls.name}` and `{base.name}` the same `frozen=`"),
    )


def inherit_fields(cls: ast.ClassDef, base: ast.ClassDef, types: TypeArgs) -> None:
    init = initializer(cls)
    built = initializer(base) is not None
    if cls.decorator_list and not base.decorator_list and built and init is None:
        raise error_at(
            cls.decorator_list[0],
            Code.INVALID_CLASS_DEFINITION,
            f"`@dataclass` builds `{cls.name}` from its annotated fields and those of dataclass bases, "
            f"so `{base.name}.__init__` never runs",
            help_only(f"write `{cls.name}.__init__` and call `super().__init__()` in it"),
        )
    if (not base.decorator_list and built) or (init is not None and not cls.decorator_list):
        return
    if not cls.decorator_list:
        own = next((item for item in cls.body if is_field(item)), None)
        if own is not None:
            raise error_at(
                own,
                Code.INVALID_CLASS_DEFINITION,
                f"`{field_name(own)}` is a field of `{cls.name}` only with `@dataclass`",
                help_only(f"add `@dataclass` to `{cls.name}`"),
            )
        cls.decorator_list = [copy.deepcopy(d) for d in base.decorator_list]
    require_same_frozen(cls, base)
    cls.body = merged_fields(cls, base, types)


def inherit_class(
    cls: ast.ClassDef, base: ast.ClassDef, unpacked: set[ast.Assign], copies: Copies, types: TypeArgs
) -> None:
    decorated = bool(cls.decorator_list)
    inherit_fields(cls, base, types)
    needed: dict[str, ast.FunctionDef] = {}
    for method in members(cls).values():
        calls = SuperCalls(base, cls.bases[0], method, unpacked)
        calls.visit(method)
        needed |= calls.needed
    own = members(cls)
    skipped = {*own, *(["__init__", *GENERATED] if decorated else [])}
    note = Note(span_of(cls.bases[0]), f"`{cls.name}` inherits this method from `{base.name}`")
    for name, method in {**members(base), **needed}.items():
        if name in skipped:
            continue
        copied = duplicate(method, unpacked)
        TypeArguments(types).visit(copied)
        copied.name = name
        cls.body.append(copied)
        if name != "__init__":
            copies[copied] = note
    validate_class_body(cls, initializer(cls))


def inherit_classes(module: Module, unpacked: set[ast.Assign], copies: Copies, errors: Diagnostics) -> None:
    classes: dict[str, ast.ClassDef] = {}
    for cls in module.classes:
        if cls.bases:
            base = classes[base_name(cls)]
            with errors.within():
                inherit_class(cls, base, unpacked, copies, type_arguments(cls, base, module.generic_classes))
        classes[cls.name] = cls
    errors.abort_if_errors()
