import ast
from dataclasses import dataclass
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, Note, error_at, help_only, span_of
from typethon.lowering.dataclass_init import NOT_STARTED, POST_INIT, post_init
from typethon.middle.function_names import WRITTEN_IN, inherited
from typethon.middle.special import GENERATED, SPECIAL
from typethon.syntax.annotation_parts import GIVEN, subscripts, type_names, unquoted
from typethon.syntax.astutil import in_order, placed, side_by_side, tree_text
from typethon.syntax.contracts import written_contract
from typethon.syntax.declarations import decorated_by, field_name
from typethon.syntax.new_nodes import loaded
from typethon.syntax.walk import Transformer, copied
from typethon.validate.class_shape import (
    base_name,
    class_bases,
    field_names,
    initializer,
    is_field,
    linear_order,
    members,
    method_decorator,
    stores_through,
    validate_class_body,
)
from typethon.validate.dataclass_shape import class_options
from typethon.validate.module import Module

Copies = dict[ast.FunctionDef, Note]
N = TypeVar("N", bound=ast.AST)
TypeArgs = dict[str, ast.expr]


class TypeArguments(Transformer):
    def __init__(self, types: TypeArgs) -> None:
        self.types = types

    def visit_Name(self, node: ast.Name) -> ast.expr:
        found = self.types.get(node.id)
        if found is None:
            return node
        made = placed(copied(found), node)
        vars(made)[GIVEN] = True
        return made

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


def apart_variables(
    cls: ast.ClassDef, base: ast.ClassDef, types: TypeArgs, module: Module, errors: Diagnostics
) -> TypeArgs:
    named = {name for given in types.values() for name in type_names(given) if name in module.type_vars}
    made: TypeArgs = {}
    for name in sorted(named - set(module.generic_classes.get(base.name, ()))):
        fresh = f"{name}${cls.name}"
        module.type_vars[fresh] = module.type_vars[name]
        errors.shown[fresh] = name
        made[name] = loaded(fresh, cls)
    return made


def declared_fields(cls: ast.ClassDef) -> list[str]:
    return [field_name(item) for item in cls.body if is_field(item)]


def built_fields(cls: ast.ClassDef) -> list[str]:
    if cls.decorator_list:
        return declared_fields(cls)
    init = initializer(cls)
    assert init is not None
    ordered = in_order(stores_through(init))
    return list(dict.fromkeys(n.attr for n in ordered))


def duplicate(node: N, unpacked: set[ast.Assign]) -> N:
    made = copied(node)
    unpacked |= {b for a, b in side_by_side(node, made) if a in unpacked and isinstance(b, ast.Assign)}
    return made


def super_call(e: ast.AST) -> bool:
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "super"


class SuperCalls(Transformer):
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
        built = ast.Call(placed(copied(self.called), call.func), call.args, call.keywords)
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

    def lacking(self, node: ast.Attribute) -> CompileError:
        if node.attr not in written_by_decorator(self.base):
            return error_at(node, Code.UNRESOLVED_ATTRIBUTE, f"`{self.base.name}` has no method `{node.attr}`")
        return error_at(
            node,
            Code.INVALID_CALL,
            f"`{node.attr}` of `{self.base.name}` is the one `@dataclass` writes, which `super()` cannot call",
            help_only(f"write `{node.attr}` in `{self.base.name}`, or read the fields here"),
        )

    def lookup(self, node: ast.Attribute) -> tuple[str, ast.FunctionDef] | None:
        found = members(self.base).get(node.attr)
        return None if found is None else (self.base.name, found)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not super_call(node.value):
            self.generic_visit(node)
            return node
        assert isinstance(node.value, ast.Call)
        if node.value.args or node.value.keywords:
            raise error_at(node.value, Code.INVALID_CALL, "`super()` takes no arguments here")
        if node.attr == "__init__":
            raise error_at(node, Code.INVALID_CALL, "`super().__init__(...)` is a statement of its own")
        found = self.lookup(node)
        if found is None or (node.attr.startswith("__") and node.attr not in (*SPECIAL, POST_INIT)):
            raise self.lacking(node)
        owner, method = found
        name = inherited(node.attr, owner)
        self.needed[name] = method
        attribute = ast.Attribute(loaded(self.receiver(node), node.value), name, node.ctx)
        return placed(attribute, node)


class TailCalls(SuperCalls):
    def __init__(
        self, base: ast.ClassDef, called: ast.expr, method: ast.FunctionDef, unpacked: set[ast.Assign]
    ) -> None:
        super().__init__(base, called, method, unpacked)
        self.tail: list[ast.ClassDef] = []
        self.later: dict[str, tuple[str, list[ast.ClassDef]]] = {}

    def lookup(self, node: ast.Attribute) -> tuple[str, ast.FunctionDef] | None:
        for i, cls in enumerate(self.tail):
            found = members(cls).get(node.attr)
            if found is not None:
                self.later[inherited(node.attr, cls.name)] = (cls.name, self.tail[i + 1 :])
                return cls.name, found
            if node.attr in written_by_decorator(cls):
                return None
        return None


def with_fields(cls: ast.ClassDef, fields: dict[str, ast.stmt]) -> list[ast.stmt]:
    return [*fields.values(), *(item for item in cls.body if not is_field(item))]


def merged_fields(cls: ast.ClassDef, base: ast.ClassDef, types: TypeArgs) -> list[ast.stmt]:
    fields = {field_name(item): TypeArguments(types).visit(copied(item)) for item in base.body if is_field(item)}
    own = [item for item in cls.body if is_field(item)]
    fields |= {field_name(item): item for item in own}
    return with_fields(cls, fields)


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
        if init is None and any(map(is_field, base.body)):
            cls.body = merged_fields(cls, base, types)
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
        cls.decorator_list = [copied(d) for d in base.decorator_list]
        if post_init(base) is None:
            vars(cls)[NOT_STARTED] = True
        if base.decorator_list and base.lineno > 0:
            vars(cls)[WRITTEN_IN] = vars(base).get(WRITTEN_IN, base.name)
    require_same_frozen(cls, base)
    cls.body = merged_fields(cls, base, types)


def handed_down(method: ast.FunctionDef, owner: str, unpacked: set[ast.Assign]) -> ast.FunctionDef:
    made = duplicate(method, unpacked)
    vars(made).setdefault(WRITTEN_IN, owner)
    return made


def inherited_note(cls: ast.ClassDef, owner: str) -> Note:
    return Note(span_of(cls.bases[0]), f"`{cls.name}` inherits this method from `{owner}`", inherited=True)


def written_by_decorator(cls: ast.ClassDef) -> set[str]:
    options = class_options(cls)
    if options is None:
        return set()
    return {"__init__", *(name for name in GENERATED if options.eq or name != "__eq__")}


def inherit_class(
    cls: ast.ClassDef, base: ast.ClassDef, unpacked: set[ast.Assign], copies: Copies, types: TypeArgs
) -> None:
    written = written_by_decorator(cls)
    inherit_fields(cls, base, types)
    needed: dict[str, ast.FunctionDef] = {}
    for method in members(cls).values():
        calls = SuperCalls(base, cls.bases[0], method, unpacked)
        calls.visit(method)
        needed |= calls.needed
    own = members(cls)
    skipped = own.keys() | written
    note = inherited_note(cls, base.name)
    for name, method in {**members(base), **needed}.items():
        if name in skipped:
            continue
        copied = handed_down(method, base.name, unpacked)
        TypeArguments(types).visit(copied)
        copied.name = name
        cls.body.append(copied)
        if name != "__init__":
            copies[copied] = note
    validate_class_body(cls, initializer(cls))


def several_fields(cls: ast.ClassDef, order: list[ast.ClassDef], originals: dict[str, ast.ClassDef]) -> list[ast.stmt]:
    fields: dict[str, ast.stmt] = {}
    for parent in reversed(order):
        if parent.decorator_list:
            fields |= {field_name(i): copied(i) for i in parent.body if is_field(i)}
    own = field_names(originals[cls.name])
    fields |= {field_name(i): i for i in cls.body if is_field(i) and field_name(i) in own}
    return with_fields(cls, fields)


@dataclass
class Pristine:
    module: Module
    classes: dict[str, ast.ClassDef]


def reject_generic(cls: ast.ClassDef, base: ast.ClassDef, order: list[ast.ClassDef], module: Module) -> None:
    for parent in [base, *order]:
        if parent.name in module.generic_classes:
            raise error_at(
                cls.bases[0],
                Code.INVALID_CLASS_DEFINITION,
                f"`{cls.name}` has several bases, one of which is the generic class `{parent.name}`",
                help_only("extend a generic class alone"),
            )


def require_mixable(cls: ast.ClassDef, base: ast.ClassDef, order: list[ast.ClassDef], pristine: Pristine) -> None:
    chain = {base.name, *(k.name for k in linear_order(pristine.classes[base.name], pristine.classes))}
    for parent in [k for k in order if k.name not in chain]:
        if initializer(parent) is not None:
            raise error_at(
                cls.bases[1],
                Code.INVALID_CLASS_DEFINITION,
                f"`{parent.name}` has an `__init__`, which `{cls.name}` would have to run besides the one of "
                f"`{base.name}`",
                help_only(f"keep a `{parent.name}` in a field of `{cls.name}`, or make each of them a `@dataclass`"),
            )
        if not pristine.classes[cls.name].decorator_list and any(is_field(i) for i in parent.body):
            raise error_at(
                cls.bases[1],
                Code.INVALID_CLASS_DEFINITION,
                f"`{parent.name}` has fields, which `{cls.name}` takes only as a `@dataclass`",
                help_only(f"add `@dataclass` to `{cls.name}`"),
            )
    for parent in order:
        require_same_frozen(cls, parent)


Queued = tuple[str, ast.FunctionDef, str, list[ast.ClassDef]]


class Flattening:
    def __init__(self, cls: ast.ClassDef, base: ast.ClassDef, unpacked: set[ast.Assign], copies: Copies) -> None:
        self.cls = cls
        self.base = base
        self.unpacked = unpacked
        self.copies = copies
        self.taken: set[str] = set()
        self.queue: list[Queued] = []

    def calls_in(self, method: ast.FunctionDef, tail: list[ast.ClassDef]) -> None:
        calls = TailCalls(self.base, self.cls.bases[0], method, self.unpacked)
        calls.tail = tail
        calls.visit(method)
        for name, found in calls.needed.items():
            if name not in self.taken:
                self.taken.add(name)
                self.queue.append((name, found, *calls.later[name]))

    def own(self, order: list[ast.ClassDef]) -> None:
        for method in members(self.cls).values():
            self.calls_in(method, order)

    def lined(self, order: list[ast.ClassDef]) -> None:
        for i, parent in enumerate(order):
            for name, method in members(parent).items():
                if name not in self.taken and name != "__init__":
                    self.taken.add(name)
                    self.queue.append((name, method, parent.name, order[i + 1 :]))
            self.taken |= written_by_decorator(parent)

    def drain(self) -> None:
        while self.queue:
            name, method, owner, later = self.queue.pop(0)
            copied = handed_down(method, owner, self.unpacked)
            self.calls_in(copied, later)
            copied.name = name
            self.cls.body.append(copied)
            self.copies[copied] = inherited_note(self.cls, owner)


def builds_fields(name: str, classes: dict[str, ast.ClassDef]) -> bool:
    held = [classes[name], *linear_order(classes[name], classes)]
    return any(k.decorator_list or initializer(k) is not None for k in held)


def builder_first(cls: ast.ClassDef, classes: dict[str, ast.ClassDef]) -> None:
    named = class_bases(cls)
    at = next((i for i, name in enumerate(named) if builds_fields(name, classes)), 0)
    if not cls.decorator_list:
        cls.bases = [cls.bases[at], *cls.bases[:at], *cls.bases[at + 1 :]]


def inherit_several(
    cls: ast.ClassDef, base: ast.ClassDef, pristine: Pristine, unpacked: set[ast.Assign], copies: Copies
) -> None:
    written = written_by_decorator(cls)
    order = linear_order(pristine.classes[cls.name], pristine.classes)
    reject_generic(cls, base, order, pristine.module)
    inherit_fields(cls, base, {})
    require_mixable(cls, base, order, pristine)
    if cls.decorator_list:
        cls.body = several_fields(cls, order, pristine.classes)
    skipped = members(cls).keys() | written
    flat = Flattening(cls, base, unpacked, copies)
    flat.taken = set(skipped)
    flat.own(order)
    flat.lined(order)
    flat.drain()
    init = members(base).get("__init__")
    if init is not None and "__init__" not in skipped:
        cls.body.append(handed_down(init, base.name, unpacked))
    pristine.module.markers.mixins |= set(class_bases(cls)[1:])
    cls.bases = cls.bases[:1]
    validate_class_body(cls, initializer(cls))


def name_receivers(cls: ast.ClassDef, params: tuple[str, ...]) -> None:
    owner = f"{cls.name}[{', '.join(params)}]" if params else cls.name
    for method in members(cls).values():
        receiver = method.args.args[0] if method.args.args else None
        if receiver is None or receiver.annotation is None or decorated_by(method, "staticmethod"):
            continue
        written, held = written_contract(receiver.annotation)
        if tree_text(unquoted(held)) == owner:
            whole = loaded("Self", held)
            contract = None if written is None else ast.Subscript(loaded(written, held), whole, ast.Load())
            receiver.annotation = whole if contract is None else placed(contract, receiver.annotation)


def inherit_classes(module: Module, unpacked: set[ast.Assign], copies: Copies, errors: Diagnostics) -> None:
    classes: dict[str, ast.ClassDef] = {}
    for cls in module.classes:
        with errors.within():
            name_receivers(cls, module.generic_classes.get(cls.name, ()))
    several = any(len(cls.bases) > 1 for cls in module.classes)
    pristine = Pristine(module, {cls.name: copied(cls) for cls in module.classes} if several else {})
    for cls in module.classes:
        if len(cls.bases) > 1:
            builder_first(cls, pristine.classes)
        if cls.bases:
            base = classes[base_name(cls)]
            with errors.within():
                if len(cls.bases) > 1:
                    inherit_several(cls, base, pristine, unpacked, copies)
                else:
                    types = type_arguments(cls, base, module.generic_classes)
                    apart = apart_variables(cls, base, types, module, errors)
                    inherit_class(cls, base, unpacked, copies, types | apart)
        classes[cls.name] = cls
    module.settle(errors)
