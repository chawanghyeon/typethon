import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Diagnostics,
    Edit,
    Fix,
    already_named,
    error_at,
    help_only,
    replaced,
)
from typethon.syntax.annotation_parts import type_names, unquoted
from typethon.syntax.expressions import named, string_literal
from typethon.syntax.scopes import own_parameters
from typethon.syntax.walk import walk
from typethon.validate.class_shape import constant, declared_alias, is_type_form, methods_of, new_type_call
from typethon.validate.markers import protocol_parameters, protocol_tests, taking_protocols
from typethon.validate.module import Module, forget_names

ABSTRACT = ("Sequence", "Iterable", "Collection")
BY_INDEX = ("Sequence", "Collection")


def declares_type(node: ast.stmt, module: Module) -> bool:
    alias, made = declared_alias(node), new_type_call(node)
    value = constant(node)
    if alias is None and value is not None and isinstance(node, ast.Assign):
        alias = (value[0], value[1].value, False) if is_type_form(value[1].value, module.known_types()) else None
    found = alias or made
    if found is None:
        return False
    name = found[0]
    if name in module.type_names() or name in module.constants:
        raise already_named(node, name, "type")
    if alias is not None:
        validate_alias(node, *alias, module)
    elif made is not None:
        validate_new_type(*made, module)
    return True


def validate_alias(node: ast.stmt, name: str, value: ast.expr, generic: bool, module: Module) -> None:
    variables = [n for n in walk(value) if named(n, module.type_vars)]
    if generic or variables:
        raise error_at(
            variables[0] if variables else node,
            Code.INVALID_GENERIC,
            f"`{name}` would be a generic alias, which typethon does not support yet",
            help_only("write the type out where it is used"),
        )
    module.aliases[name] = value


def validate_new_type(name: str, call: ast.Call, module: Module) -> None:
    if len(call.args) != 2 or call.keywords or string_literal(call.args[0]) != name:
        raise error_at(
            call,
            Code.INVALID_TYPE_FORM,
            f'`NewType` takes the name of the variable and its base type, as `{name} = NewType("{name}", int)`',
        )
    module.new_types[name] = call


def validate_type_names(module: Module, errors: Diagnostics) -> None:
    taken = module.definitions() | set(module.constants) | set(module.bases())
    for name, value in {**module.aliases, **module.new_types}.items():
        if name in taken:
            errors.record(already_named(value, name, "type"))
            forget_names((module.aliases, module.new_types), {name})


def calls_type_var(value: ast.expr) -> bool:
    return isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "TypeVar"


def name_written(value: ast.Call, name: str) -> Edit:
    return replaced(value.args[0], f'"{name}"') if value.args else replaced(value, f'TypeVar("{name}")')


def validate_type_var(node: ast.Assign, name: str, module: Module) -> None:
    value = node.value
    assert isinstance(value, ast.Call)
    if name in module.definitions() or name in module.constants:
        raise already_named(node, name, "type variable")
    if len(value.args) > 1 or any(k.arg != "bound" for k in value.keywords):
        raise error_at(
            value,
            Code.INVALID_GENERIC,
            "a type variable takes its name and a `bound`; constraints and variance are not supported yet",
            help_only(f'write `{name} = TypeVar("{name}")`'),
        )
    if value.keywords and type_var_bound(node) is None:
        raise error_at(value.keywords[0].value, Code.INVALID_GENERIC, "a `bound` names a class, as `bound=Shape`")
    if not value.args or string_literal(value.args[0]) != name:
        raise error_at(
            value,
            Code.INVALID_GENERIC,
            "`TypeVar` takes the name of the variable it is assigned to, as mypy asks",
            Fix(f'name it "{name}"', Applicability.SAFE, (name_written(value, name),)),
        )
    module.type_vars[name] = node


def type_var_bound(node: ast.Assign) -> str | None:
    value = node.value
    assert isinstance(value, ast.Call)
    if not value.keywords:
        return None
    bound = unquoted(value.keywords[0].value)
    return bound.id if isinstance(bound, ast.Name) else None


def is_generic(node: ast.FunctionDef, type_vars: Container[str]) -> bool:
    names = set().union(*(type_names(arg.annotation) for arg in own_parameters(node.args)))
    return any(name in type_vars or name in ABSTRACT for name in names)


def bind_protocols(tree: ast.Module, module: Module, errors: Diagnostics) -> None:
    markers = module.markers
    if not markers.protocols:
        return
    kept = {"__init__", *taking_protocols(module.classes, markers.protocols)}
    owners = [c for c in module.classes if c.name not in markers.protocols]
    for func in [*module.funcs, *(m for m in methods_of(owners) if m.name not in kept)]:
        protocol_parameters(func, markers.protocols, module.type_vars)
    for use in protocol_tests(tree, markers.protocols):
        with errors.within():
            raise error_at(
                use,
                Code.INVALID_TYPE_FORM,
                f"`{use.id}` is a protocol, which has no objects of its own: `isinstance` and `match` test a class",
                help_only("test the classes that fit it, or give the protocol a method that tells them apart"),
            )
