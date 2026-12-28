import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, already_named, error_at
from typethon.syntax.annotation_parts import generic_params, named_base, takes_type_variables, type_arguments, unquoted
from typethon.syntax.astutil import source_text
from typethon.syntax.walk import walk
from typethon.validate.class_shape import (
    base_name,
    is_enum,
    is_record,
    refuse_class_arguments,
    validate_class,
    validate_enum,
    validate_exception,
    validate_mixins,
    validate_record,
)
from typethon.validate.constant_shape import validate_class_constants
from typethon.validate.markers import erase_markers
from typethon.validate.module import Module


def declare_class(node: ast.ClassDef, module: Module) -> None:
    try:
        if any(named_base(base) in module.refused for base in node.bases):
            raise CompileError()
        top_class(node, module)
    except CompileError:
        module.refused.add(node.name)
        raise


def top_class(node: ast.ClassDef, module: Module) -> None:
    if is_enum(node) or is_record(node):
        if node.name in module.definitions():
            raise already_named(node, node.name, "enum" if is_enum(node) else "NamedTuple")
        if is_enum(node):
            module.enums[node.name] = validate_enum(node)
        else:
            module.records[node.name] = validate_record(node)
        return
    protocol = erase_markers(node, {c.name: c for c in module.classes}, module.markers)
    refuse_class_arguments(node)
    if takes_type_variables(node):
        validate_generic_class(node, module)
        plain_class(node, module, protocol)
    elif node.bases and not subclass(node, module):
        validate_exception(node, module.bases())
        module.exceptions.append(node)
    else:
        if node.bases:
            validate_base(node, module)
        plain_class(node, module, protocol)


def plain_class(node: ast.ClassDef, module: Module, protocol: bool) -> None:
    validate_class(node, protocol, module.generic_classes.get(node.name, ()), module.slots_read)
    validate_class_constants(node, module)
    module.classes.append(node)


def validate_base(node: ast.ClassDef, module: Module) -> None:
    validate_mixins(node, {c.name for c in module.classes} - set(module.generic_classes))
    base = node.bases[0]
    name = base_name(node)
    if name not in module.generic_classes:
        return
    if not isinstance(base, ast.Subscript):
        raise error_at(
            base,
            Code.INVALID_CLASS_DEFINITION,
            f"`{name}` is generic, so a class extends one of its copies, as `{name}[int]` or `{name}[T]`",
        )
    parts = type_arguments(base, module.generic_classes[name])
    found = [n.id for part in parts for n in walk(unquoted(part)) if isinstance(n, ast.Name)]
    params = tuple(dict.fromkeys(n for n in found if n in module.type_vars))
    if params:
        module.generic_classes[node.name] = params


def validate_generic_class(node: ast.ClassDef, module: Module) -> None:
    extended = [b for b in node.bases if named_base(b) in module.generic_classes]
    if extended:
        raise error_at(
            extended[0],
            Code.INVALID_CLASS_DEFINITION,
            f"a class that extends `{source_text(extended[0])}` is generic in the type variables it names, "
            "so it lists no `Generic[...]`",
        )
    if len(node.bases) != 1:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "a generic class has the one base `Generic[...]`; it cannot extend another class yet",
        )
    names: list[str] = []
    for param in generic_params(node.bases[0]) or []:
        if not isinstance(param, ast.Name) or param.id not in module.type_vars or param.id in names:
            raise error_at(
                param,
                Code.INVALID_GENERIC,
                "`Generic[...]` lists type variables made with `TypeVar`, each once",
            )
        names.append(param.id)
    module.generic_classes[node.name] = tuple(names)


def subclass(node: ast.ClassDef, module: Module) -> bool:
    return named_base(node.bases[0]) in {c.name for c in module.classes}
