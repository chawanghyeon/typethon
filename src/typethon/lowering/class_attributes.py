import ast
from collections.abc import Container
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.lowering.inherit import built_fields
from typethon.middle.special import CLASS_CONSTANT
from typethon.resolve.consteval import fold
from typethon.resolve.resolve import defined_before, inline_defaults, inline_value, resolve_constants
from typethon.syntax.astutil import placed
from typethon.syntax.contracts import lend_unwritten
from typethon.syntax.declarations import decorated_by, field_name
from typethon.syntax.expressions import is_none, named
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import loaded, whole, with_return
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import (
    Constant,
    attributes_of,
    class_bases,
    initializer,
    is_field,
    methods_of,
)
from typethon.validate.function_rules import declared_global, functions_of
from typethon.validate.module import Module
from typethon.validate.shared_attributes import computes, holds_none

CONSTANT_ASSIGNED = "`{name}` is a class constant, and no code assigns it"
GETTER = "@property\ndef name(self) -> None:\n    return None"
NEVER_CHANGED = ("str", "int", "float", "bool", "bytes", "Optional")


def annotation_of(value: ast.expr, at: ast.AST) -> ast.expr:
    if isinstance(value, ast.Tuple):
        if not value.elts:
            raise error_at(
                at,
                Code.MISSING_ANNOTATION,
                "an empty tuple has no type to infer",
                help_only("write `NAME: ClassVar[tuple[int, ...]] = ()`"),
            )
        parts = [annotation_of(e, at) for e in value.elts]
        slice_ = whole(parts, at)
        return placed(ast.Subscript(placed(ast.Name("tuple", ast.Load()), at), slice_, ast.Load()), at)
    if isinstance(value, ast.Attribute):
        return placed(copied(value.value), at)
    assert isinstance(value, ast.Constant)
    return placed(ast.Name(type(value.value).__name__, ast.Load()), at)


def getter(name: str, value: ast.expr, annotation: ast.expr, item: ast.stmt) -> ast.FunctionDef:
    parsed = ast.parse(GETTER).body[0]
    for part in walk(parsed):
        placed(part, item)
    node = with_return(parsed, value)
    node.name, node.returns = name, annotation
    placed(node.body[0], value)
    return node


def lending_getter(name: str, shared: str, item: ast.stmt) -> ast.FunctionDef:
    made = getter(name, loaded(shared, item), placed(ast.Constant(None), item), item)
    lend_unwritten(made)
    return made


def lends_value(constant: Constant) -> bool:
    if constant.annotation is None or computes(constant.value):
        return True
    parts = [n for n in walk(constant.annotation) if isinstance(n, ast.Name | ast.Attribute | ast.Constant)]
    return holds_none(constant.value) and not all(is_none(n) or named(n, NEVER_CHANGED) for n in parts)


def written_type(inherited: ast.expr | None) -> ast.expr | None:
    return None if inherited is None or is_none(inherited) else inherited


def promised_types(cls: ast.ClassDef, module: Module) -> dict[str, ast.expr | None]:
    abstract, generic = module.markers.abstract.get(cls.name, ()), cls.name in module.generic_classes
    promised = [m for m in methods_of([cls]) if m.name in abstract and decorated_by(m, "property")]
    return {m.name: None if generic else m.returns for m in promised}


def own_uses(cls: ast.ClassDef, promised: Container[str]) -> dict[str, str]:
    uses = {m.name: f"a method of `{cls.name}`" for m in methods_of([cls]) if m.name not in promised}
    if cls.decorator_list or initializer(cls) is not None:
        uses |= {name: f"a field of `{cls.name}`" for name in built_fields(cls)}
    return uses


def conflict(item: ast.stmt, owner: str, name: str, other: str) -> CompileError:
    return error_at(item, Code.NAME_CONFLICT, f"`{owner}.{name}` is also {other}", help_only("rename one"))


@dataclass
class Attributes:
    uses: dict[str, str] = field(default_factory=dict)
    types: dict[str, ast.expr] = field(default_factory=dict)
    promised: dict[str, ast.expr | None] = field(default_factory=dict)


def inherited_attributes(cls: ast.ClassDef, known: dict[str, Attributes]) -> Attributes:
    merged = Attributes()
    for name in reversed(class_bases(cls)):
        found = known.get(name, Attributes())
        promised = merged.promised | found.promised
        merged = Attributes(merged.uses | found.uses, merged.types | found.types, promised)
    return merged


def lower_class(cls: ast.ClassDef, module: Module, known: dict[str, Attributes], errors: Diagnostics) -> None:
    values = resolve_constants({name: c.value for name, c in module.constants.items()})
    scope = defined_before(values, module.constants, cls)
    base = inherited_attributes(cls, known)
    promised = promised_types(cls, module)
    uses = base.uses | own_uses(cls, promised)
    own = known[cls.name] = Attributes(uses, dict(base.types), base.promised | promised)
    for item in cls.body:
        name = item.name if isinstance(item, ast.FunctionDef) else field_name(item) if is_field(item) else ""
        with errors.within():
            if name in base.types:
                owner = next(b for b in class_bases(cls) if name in known.get(b, Attributes()).types)
                raise conflict(item, cls.name, name, f"a class constant of `{owner}`")
    folded: dict[int, tuple[str, ast.expr]] = {}
    names = {name for _, _, name, _ in attributes_of(cls)}
    for i, item, name, constant in attributes_of(cls):
        with errors.within():
            if name in base.uses:
                raise conflict(item, cls.name, name, base.uses[name])
            shared = module.shared.get((cls.name, name))
            if shared is not None and lends_value(constant):
                cls.body[i] = lending_getter(name, shared, item)
                own.types[name] = placed(copied(constant.annotation or ast.Constant(None)), item)
                continue
            written = inline_value(copied(constant.value), scope)
            if read_names(written) & names:
                continue
            value = fold(written)
            scope[name] = value
            folded[i] = name, value
            above = written_type(own.types.get(name)) or own.promised.get(name)
            declared = constant.annotation or above or annotation_of(value, item)
            own.types[name] = declared
            returned = value if shared is None else loaded(shared, item)
            made = cls.body[i] = getter(name, returned, placed(copied(declared), item), item)
            vars(made)[CLASS_CONSTANT] = value, shared
    for k, item in enumerate(cls.body if folded else []):
        if isinstance(item, ast.FunctionDef) and k not in folded:
            inline_defaults(item, dict(found for i, found in folded.items() if i < k))


def descendants(cls: ast.ClassDef, classes: list[ast.ClassDef]) -> list[ast.ClassDef]:
    found = [c for c in classes if cls.name in class_bases(c)]
    return found + [d for c in found for d in descendants(c, classes)]


def init_reads(cls: ast.ClassDef, module: Module) -> None:
    init = initializer(cls)
    subs = descendants(cls, module.classes)
    if init is None or not any(initializer(d) is not None for d in subs):
        return
    receiver = init.args.args[0].arg
    for node in walk(init):
        if not (isinstance(node, ast.Attribute) and node.attr in module.attributes and named(node.value, (receiver,))):
            continue
        sub = next(
            (d for d in subs if any(isinstance(i, ast.FunctionDef) and i.name == node.attr for i in d.body)), None
        )
        if sub is not None:
            raise error_at(
                node,
                Code.INVALID_CLASS_DEFINITION,
                f"`{sub.name}` overrides `{node.attr}`, but `{cls.name}.__init__` also runs for the `{cls.name}` "
                f"part of a `{sub.name}`, where CPython reads the override",
                help_only(f"read `{node.attr}` in a method other than `__init__`"),
            )


def forget_changed_constants(module: Module) -> None:
    changed = {name for func, _, _ in functions_of(module) for name in declared_global(func)}
    for item in [item for cls in module.classes for item in cls.body]:
        if vars(item).get(CLASS_CONSTANT, (None, None))[1] in changed:
            del vars(item)[CLASS_CONSTANT]


def lower_class_attributes(module: Module, errors: Diagnostics) -> None:
    module.attributes = {name for cls in module.classes for _, _, name, _ in attributes_of(cls)}
    known: dict[str, Attributes] = {}
    for cls in module.classes:
        lower_class(cls, module, known, errors)
    forget_changed_constants(module)
    module.settle(errors)
    module.attributes = {name for cls in module.classes for name in known[cls.name].types}
    for cls in module.classes:
        with errors.within():
            init_reads(cls, module)
    module.settle(errors)


def values_of(cls: ast.ClassDef, names: set[str]) -> dict[str, ast.expr]:
    found: dict[str, ast.expr] = {}
    for item in cls.body:
        if isinstance(item, ast.FunctionDef) and item.name in names and isinstance(item.body[0], ast.Return):
            assert item.body[0].value is not None
            found[item.name] = item.body[0].value
    return found


class AttributeReads(Transformer):
    def __init__(self, module: Module, errors: Diagnostics) -> None:
        self.names = module.attributes
        self.values = {cls.name: values_of(cls, self.names) for cls in module.classes}
        self.methods = {cls.name: {m.name for m in methods_of([cls])} for cls in module.classes}
        self.errors = errors
        self.current: str | None = None
        self.receiver: str | None = None

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.current = node.name
        self.generic_visit(node)
        self.current = None
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        outer = self.receiver
        if node.name == "__init__" and self.current is not None:
            self.receiver = node.args.args[0].arg
        self.generic_visit(node)
        self.receiver = outer
        return node

    def owner(self, node: ast.expr) -> str | None:
        if self.receiver is not None and named(node, (self.receiver,)):
            return self.current
        head = node.value if isinstance(node, ast.Subscript) else node
        return head.id if isinstance(head, ast.Name) and head.id in self.values else None

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        with self.errors.within():
            return self.read(node)
        return node

    def read(self, node: ast.Attribute) -> ast.expr:
        owner = self.owner(node.value)
        if owner is None or node.attr not in self.names:
            return node
        found = self.values[owner].get(node.attr)
        if found is None and node.attr not in self.methods[owner] and not named(node.value, (self.receiver or "",)):
            raise error_at(node, Code.UNRESOLVED_ATTRIBUTE, f"`{owner}` has no class constant `{node.attr}`")
        if found is None:
            return node
        if not isinstance(node.ctx, ast.Load):
            raise error_at(node, Code.INVALID_ASSIGNMENT, CONSTANT_ASSIGNED.format(name=node.attr))
        return placed(copied(found), node)
