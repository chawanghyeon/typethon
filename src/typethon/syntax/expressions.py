import ast
from collections.abc import Container, Iterable
from types import EllipsisType
from typing import TypeGuard

from typethon.syntax.walk import Transformer, walk

IMPURE = (ast.Call, ast.Await, ast.NamedExpr, ast.Lambda, ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp)
TESTED_PARTS = 2


def impure(e: ast.expr) -> bool:
    return any(isinstance(n, IMPURE) for n in walk(e))


def compares_identity(e: ast.Compare) -> bool:
    return isinstance(e.ops[0], ast.Is | ast.IsNot)


def same_expression(a: object, b: object) -> bool:
    if type(a) is not type(b):
        return False
    if isinstance(a, ast.AST):
        return all(same_expression(getattr(a, f), getattr(b, f)) for f in a._fields if f != "ctx")
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same_expression, a, b))
    return a == b


def leaves(e: ast.expr) -> list[ast.expr]:
    return [*leaves(e.body), *leaves(e.orelse)] if isinstance(e, ast.IfExp) else [e]


def access_path(e: ast.expr) -> list[ast.expr]:
    path = [e]
    while isinstance(path[0], ast.Attribute | ast.Subscript):
        path.insert(0, path[0].value)
    return path


def is_held(e: ast.expr) -> bool:
    return isinstance(access_path(e)[0], ast.Name)


def takes_slice(e: ast.AST) -> TypeGuard[ast.Subscript]:
    return isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Slice)


def named(e: ast.AST | None, names: Container[str]) -> TypeGuard[ast.Name]:
    return isinstance(e, ast.Name) and e.id in names


def dotted_name(e: ast.expr) -> str | None:
    if isinstance(e, ast.Name):
        return e.id
    if not isinstance(e, ast.Attribute):
        return None
    owner = dotted_name(e.value)
    return None if owner is None else f"{owner}.{e.attr}"


DISPLAYS = (ast.List, ast.Set, ast.Tuple)


def instance_test(e: ast.Call) -> tuple[ast.expr, ast.expr] | None:
    tests = named(e.func, ("isinstance",)) and len(e.args) == TESTED_PARTS
    return (e.args[0], e.args[1]) if tests and not impure(e.args[0]) else None


def classes_named(e: ast.expr) -> list[ast.expr]:
    return e.elts if isinstance(e, ast.Tuple) else [e]


def display_items(e: ast.expr) -> list[ast.expr]:
    return e.elts if isinstance(e, DISPLAYS) else []


def text_keys(e: ast.Dict) -> bool:
    return all(key is not None and string_literal(key) is not None for key in e.keys)


def int_literal(e: ast.expr) -> int | None:
    return e.value if isinstance(e, ast.Constant) and type(e.value) is int else None


def signed_literal(e: ast.expr) -> int | None:
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
        whole = int_literal(e.operand)
        return None if whole is None else -whole
    return int_literal(e)


def negative_exponent(node: ast.AST) -> bool:
    power = node.right if isinstance(node, ast.BinOp) else node.value if isinstance(node, ast.AugAssign) else None
    whole = None if power is None else signed_literal(power)
    return whole is not None and whole < 0


def plain_utf8(option: str, value: ast.expr) -> bool:
    text = string_literal(value)
    if option == "encoding":
        return text is not None and text.lower() in ("utf-8", "utf8")
    return option == "newline" and text in ("", "\n")


def string_literal(e: ast.expr) -> str | None:
    return e.value if isinstance(e, ast.Constant) and isinstance(e.value, str) else None


def literal_type_name(e: ast.AST | None) -> str | None:
    if isinstance(e, ast.Constant) and type(e.value) in (bool, int, float, str):
        return type(e.value).__name__
    return None


def is_false(e: ast.AST) -> bool:
    return isinstance(e, ast.Constant) and e.value is False


def is_ellipsis(e: ast.AST) -> bool:
    return is_constant(e, ...)


def is_number(value: object) -> TypeGuard[int | float]:
    return isinstance(value, int | float) and not isinstance(value, bool)


def is_not(e: ast.AST) -> TypeGuard[ast.UnaryOp]:
    return isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not)


def is_constant(e: ast.AST, value: bool | EllipsisType | None) -> bool:
    return isinstance(e, ast.Constant) and e.value is value


def is_none(e: ast.AST) -> bool:
    return is_constant(e, None)


def blank(e: ast.expr) -> bool:
    return not e.keys if isinstance(e, ast.Dict) else isinstance(e, DISPLAYS) and not e.elts


def true_constant(e: ast.expr) -> bool:
    return isinstance(e, ast.Constant) and bool(e.value)


def all_leaves(exprs: Iterable[ast.expr]) -> list[ast.expr]:
    return [leaf for e in exprs for leaf in leaves(e)]


def plain_items(e: ast.expr | None) -> list[ast.expr] | None:
    items = e.elts if isinstance(e, ast.List | ast.Tuple) else None
    return None if items is None or any(isinstance(x, ast.Starred) for x in items) else items


def changes_part(n: ast.AST) -> TypeGuard[ast.Attribute | ast.Subscript]:
    return isinstance(n, ast.Attribute | ast.Subscript) and not isinstance(n.ctx, ast.Load)


def bool_literal(e: ast.expr) -> bool | None:
    return e.value if isinstance(e, ast.Constant) and isinstance(e.value, bool) else None


def compared_pair(test: ast.Compare) -> tuple[ast.expr, ast.expr]:
    return test.left, test.comparators[0]


def name_attribute(e: ast.expr) -> ast.Attribute | None:
    return e if isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) else None


def listed_items(e: ast.expr) -> list[ast.expr]:
    return list(e.elts) if isinstance(e, ast.List | ast.Tuple) else [e]


def visited(visitor: Transformer, e: ast.expr) -> ast.expr:
    made = visitor.visit(e)
    assert isinstance(made, ast.expr)
    return made


def is_place(e: ast.AST) -> TypeGuard[ast.Name | ast.Attribute | ast.Subscript]:
    return isinstance(e, ast.Name | ast.Attribute | ast.Subscript)


def tests_membership(e: ast.expr) -> TypeGuard[ast.Compare]:
    return isinstance(e, ast.Compare) and len(e.ops) == 1 and isinstance(e.ops[0], ast.In | ast.NotIn)


def is_literal(e: ast.expr) -> bool:
    return isinstance(e.operand if isinstance(e, ast.UnaryOp) else e, ast.Constant)


def owner_read(e: ast.expr, name: str) -> ast.Name | None:
    return e.value if isinstance(e, ast.Attribute) and e.attr == name and isinstance(e.value, ast.Name) else None


def dict_entries(e: ast.Dict) -> list[ast.expr]:
    return [part for entry in zip(e.keys, e.values, strict=True) for part in entry if part is not None]
