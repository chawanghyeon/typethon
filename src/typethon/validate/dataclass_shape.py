import ast
from dataclasses import dataclass
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.syntax.astutil import placed
from typethon.syntax.declarations import field_name
from typethon.syntax.expressions import dotted_name, named
from typethon.syntax.new_nodes import loaded
from typethon.syntax.walk import copied, walk

FLAGS = ("frozen", "kw_only", "slots", "order")
DEFAULT_ON = ("repr", "init", "match_args")
NO_HASH = "an object has no hash yet, so it cannot be a dict key or set item"
REFUSED = {
    "unsafe_hash": NO_HASH,
    "weakref_slot": "an object has no weak reference",
}
FIELD_KEYWORDS = ("default", "default_factory", "kw_only", "compare", "repr")
FIELD_REFUSED = {"hash": NO_HASH}
FACTORY_CONSTANTS = {"int": 0, "str": "", "float": 0.0, "bool": False}
FACTORY_SHAPE = (
    "`default_factory` is the name of a type, class or function, such as `list`, or a `lambda:` without parameters"
)
UNFIT = (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp, ast.NamedExpr, ast.Starred)


@dataclass(frozen=True)
class Options:
    frozen: bool = False
    kw_only: bool = False
    order: bool = False
    eq: bool = True


class Factory(ast.expr):
    _fields = ("value",)
    value: ast.expr


@dataclass(frozen=True)
class FieldInfo:
    default: ast.expr | None
    factory: ast.expr | None
    kw_only: bool | None
    compare: bool = True
    shown: bool = True


def flag_value(value: ast.expr, what: str) -> bool:
    if not isinstance(value, ast.Constant) or not isinstance(value.value, bool):
        raise error_at(value, Code.INVALID_CLASS_DEFINITION, f"`{what}` is `True` or `False`")
    return value.value


def option_value(kw: ast.keyword, found: dict[str, bool]) -> None:
    name = kw.arg or "**"
    if name in (*FLAGS, "eq"):
        found[name] = flag_value(kw.value, f"{name}=")
    elif name in DEFAULT_ON:
        if not flag_value(kw.value, f"{name}="):
            raise error_at(kw, Code.INVALID_CLASS_DEFINITION, f"`@dataclass({name}=False)` is not supported")
    elif name in REFUSED:
        raise error_at(kw, Code.INVALID_CLASS_DEFINITION, f"`@dataclass({name}=...)`: {REFUSED[name]}")
    else:
        raise error_at(kw, Code.INVALID_CLASS_DEFINITION, f"`@dataclass({name}=...)` is not an option it supports")


def decorator_options(deco: ast.expr) -> Options:
    if isinstance(deco, ast.Name) and deco.id == "dataclass":
        return Options()
    if not (isinstance(deco, ast.Call) and named(deco.func, ("dataclass",))):
        raise error_at(deco, Code.INVALID_CLASS_DEFINITION, "the only class decorator allowed is `@dataclass`")
    if deco.args:
        raise error_at(deco.args[0], Code.INVALID_CLASS_DEFINITION, "`@dataclass(...)` takes keyword options only")
    found: dict[str, bool] = {}
    for kw in deco.keywords:
        option_value(kw, found)
    return Options(
        frozen=found.get("frozen", False),
        kw_only=found.get("kw_only", False),
        order=found.get("order", False),
        eq=found.get("eq", True),
    )


def class_options(node: ast.ClassDef) -> Options | None:
    return decorator_options(node.decorator_list[0]) if node.decorator_list else None


def is_field_call(value: ast.expr | None) -> TypeGuard[ast.Call]:
    return isinstance(value, ast.Call) and named(value.func, ("field",))


def field_info(item: ast.AnnAssign) -> FieldInfo:
    value = item.value
    if not is_field_call(value):
        return FieldInfo(value, None, None)
    if value.args:
        raise error_at(value.args[0], Code.INVALID_CLASS_DEFINITION, "`field(...)` takes keyword arguments only")
    given = {kw.arg: kw.value for kw in value.keywords if kw.arg in FIELD_KEYWORDS}
    refused = next((kw for kw in value.keywords if kw.arg not in FIELD_KEYWORDS), None)
    if refused is not None:
        reason = FIELD_REFUSED.get(refused.arg or "", "it is not an option `field` has here")
        raise error_at(
            refused,
            Code.INVALID_CLASS_DEFINITION,
            f"`field({refused.arg or '**'}=...)` is not supported: {reason}",
            help_only("`field` takes `default`, `default_factory`, `kw_only`, `compare` and `repr`"),
        )
    if "default" in given and "default_factory" in given:
        raise error_at(value, Code.INVALID_CLASS_DEFINITION, "`field` cannot take both `default` and `default_factory`")
    only, compare, shown = given.get("kw_only"), given.get("compare"), given.get("repr")
    return FieldInfo(
        given.get("default"),
        given.get("default_factory"),
        None if only is None else flag_value(only, "kw_only="),
        True if compare is None else flag_value(compare, "compare="),
        True if shown is None else flag_value(shown, "repr="),
    )


def needs_default(item: ast.AnnAssign) -> CompileError:
    return error_at(
        item,
        Code.INVALID_CLASS_DEFINITION,
        f"field `{field_name(item)}` needs a default because an earlier field has one, as in CPython",
    )


def bound_in(factory: ast.Lambda) -> bool:
    return bool(factory.args.args or factory.args.kwonlyargs)


def unfit_part(factory: ast.Lambda) -> ast.AST | None:
    return next((n for n in walk(factory.body) if isinstance(n, UNFIT)), None)


def factory_expr(factory: ast.expr) -> ast.expr:
    if isinstance(factory, ast.Name):
        return placed(named_factory(factory), factory)
    if dotted_name(factory) is not None:
        return placed(ast.Call(copied(factory), [], []), factory)
    if isinstance(factory, ast.Lambda) and not bound_in(factory):
        unfit = unfit_part(factory)
        if unfit is not None:
            raise error_at(unfit, Code.INVALID_CLASS_DEFINITION, "a `default_factory` lambda is a plain expression")
        return copied(factory.body)
    raise error_at(factory, Code.INVALID_CLASS_DEFINITION, FACTORY_SHAPE)


def named_factory(factory: ast.Name) -> ast.expr:
    if factory.id == "list":
        return ast.List([], ast.Load())
    if factory.id == "dict":
        return ast.Dict([], [])
    if factory.id in FACTORY_CONSTANTS:
        return ast.Constant(FACTORY_CONSTANTS[factory.id])
    return ast.Call(loaded(factory.id, factory), [], [])


def keyword_only_field(item: ast.AnnAssign) -> None:
    value = item.value
    only = placed(ast.keyword("kw_only", placed(ast.Constant(True), item)), item)
    if is_field_call(value):
        value.keywords = [*value.keywords, only]
        return
    given = [] if value is None else [ast.keyword("default", value)]
    item.value = placed(ast.Call(placed(ast.Name("field", ast.Load()), item), [], [*given, only]), item)


def is_keyword_only(item: ast.AnnAssign) -> bool:
    return field_info(item).kw_only is True
