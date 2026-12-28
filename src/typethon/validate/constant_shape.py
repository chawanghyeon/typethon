import ast
import operator
from collections.abc import Callable, Container, Mapping
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only
from typethon.diagnostics.private_names import written_tree
from typethon.middle.program import Enumeration
from typethon.syntax.astutil import order_of, placed, source_text, stands_for
from typethon.syntax.branches import removed
from typethon.syntax.calls import calls_builtin
from typethon.syntax.declarations import field_name
from typethon.syntax.expressions import display_items, is_none, named, same_expression, string_literal
from typethon.syntax.names import free_name, loaded_names
from typethon.syntax.rebinding import start
from typethon.syntax.statements import assigned_value
from typethon.syntax.walk import Transformer, walk
from typethon.validate.class_shape import Constant, attributes_of, is_field, methods_of
from typethon.validate.exports import bound_by
from typethon.validate.module import Module
from typethon.validate.module_values import LITERAL_PARTS, builds_at_start

CONSTANT_OPERATORS: dict[type[ast.AST], Callable[..., object]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Invert: operator.invert,
    ast.Not: operator.not_,
}
CONSTANT_PARTS = (*LITERAL_PARTS, ast.Name, *CONSTANT_OPERATORS)


def gives_again(source: str, node: ast.stmt) -> bool:
    body = written_tree(source).body
    own = next((s for s in body if start(s) == start(node)), None)
    value = None if own is None else assigned_value(own)
    if own is None or value is None:
        return False
    names, read = set(bound_by(own)), loaded_names(value)
    earlier = [s for s in body if start(s) < start(own)]
    given = [assigned_value(s) for s in earlier if names & set(bound_by(s))]
    parts = [name for s in earlier for name in bound_by(s) if name in read]
    return bool(given) and same_expression(given[-1], value) and len(parts) == len(set(parts))


def repeated_fix(node: ast.stmt, source: str) -> Fix:
    if stands_for(node) is not node or not gives_again(source, node):
        return help_only("bind each constant once")
    return Fix("take this one out, as it gives the same value again", Applicability.SAFE, (removed(source, node),))


def validate_constant(node: ast.stmt, name: str, value: Constant, module: Module, source: str) -> None:
    constants = module.constants
    if name in constants or name in module.values:
        fix = repeated_fix(node, source)
        raise error_at(node, Code.NAME_CONFLICT, f"`{name}` is already a module constant", fix)
    validate_constant_value(value, {*constants, *module.new_types}, "a module constant")
    constants[name] = value


def validate_constant_value(
    value: Constant,
    known: Container[str],
    what: str,
    earlier: str = "earlier module constants",
    enums: Mapping[str, Enumeration] | None = None,
) -> None:
    none = next((part for part in walk(value.value) if is_none(part)), None)
    if none is not None:
        advice = help_only("write its type as `ClassVar[str | None]`") if what == "a class constant" else None
        raise error_at(none, Code.INVALID_CONSTANT, f"{what} cannot be None", advice)
    validate_constant_shape(value.value, known, what, earlier, enums)


def validate_class_constants(node: ast.ClassDef, module: Module) -> None:
    known = {*module.constants, *module.new_types}
    taken = {f.name for f in methods_of([node])} | {field_name(i) for i in node.body if is_field(i)}
    for _, item, name, value in attributes_of(node):
        if name in taken:
            raise error_at(item, Code.NAME_CONFLICT, f"`{node.name}` already has `{name}`")
        if (node.name, name) not in module.shared:
            validate_constant_value(value, known, "a class constant", "constants defined earlier", module.enums)
        known.add(name)
        taken.add(name)


def is_frozen_call(e: ast.expr) -> TypeGuard[ast.Call]:
    return calls_builtin(e, "frozenset") and not e.keywords and len(e.args) <= 1


def held_constants(value: ast.expr, wrappers: Container[str]) -> list[ast.expr] | None:
    wraps = isinstance(value, ast.Call) and named(value.func, wrappers) and len(value.args) == 1 and not value.keywords
    if wraps or is_frozen_call(value):
        assert isinstance(value, ast.Call)
        return [item for arg in value.args for item in display_items(arg) or [arg]]
    return None


def builds_value(value: ast.expr, module: Module) -> bool:
    if any(map(is_none, walk(value))):
        return True
    items = held_constants(value, module.new_types)
    if items is not None:
        return any(builds_value(item, module) for item in items)
    return builds_at_start(value, CONSTANT_PARTS, module.values)


def member_parts(value: ast.expr, enums: Mapping[str, Enumeration]) -> set[ast.AST]:
    found: set[ast.AST] = set()
    for e in walk(value):
        if isinstance(e, ast.Attribute) and named(e.value, enums):
            enum = enums[e.value.id].node
            if order_of(e) <= (order_of(enum)[0], enum.end_lineno or 0):
                raise error_at(
                    e,
                    Code.FORWARD_REFERENCE,
                    f"CPython reads `{source_text(e)}` here before the enum `{e.value.id}` is defined",
                    help_only(f"define `{e.value.id}` above it"),
                )
            found |= {e, e.value}
    return found


def validate_constant_shape(
    value: ast.expr,
    known: Container[str],
    what: str,
    earlier: str = "earlier module constants",
    enums: Mapping[str, Enumeration] | None = None,
) -> None:
    items = held_constants(value, known)
    if items is not None:
        for item in items:
            validate_constant_shape(item, known, what, earlier, enums)
        return
    members = member_parts(value, enums or {})
    for part in [part for part in walk(value) if part not in members]:
        unknown = isinstance(part, ast.expr) and free_name(part, known)
        operator = getattr(part, "op", None)
        if not isinstance(part, CONSTANT_PARTS) or unknown or (operator and type(operator) not in CONSTANT_OPERATORS):
            raise error_at(
                part,
                Code.INVALID_CONSTANT,
                f"{what} is built from literals, operators, tuples and {earlier}",
            )


def written_float(node: ast.Call) -> float | None:
    alone = calls_builtin(node, "float") and len(node.args) == 1 and not node.keywords
    text = string_literal(node.args[0]) if alone else None
    try:
        return None if text is None else float(text)
    except ValueError:
        return None


class FloatTexts(Transformer):
    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        value = written_float(node)
        return node if value is None else placed(ast.Constant(value), node)


def fold_float_texts(tree: ast.Module) -> None:
    texts = FloatTexts()
    for given in [n for n in walk(tree) if isinstance(n, ast.arguments)]:
        given.defaults = [texts.visit(e) for e in given.defaults]
        given.kw_defaults = [None if e is None else texts.visit(e) for e in given.kw_defaults]
    held = [item for node in tree.body if isinstance(node, ast.ClassDef) for item in node.body]
    for stmt in [*tree.body, *held]:
        if isinstance(stmt, ast.Assign | ast.AnnAssign) and stmt.value is not None:
            stmt.value = texts.visit(stmt.value)
