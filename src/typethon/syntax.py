import ast
from collections.abc import Container
from dataclasses import dataclass
from typing import TypeGuard

from typethon.errors import error_at

ALLOWED_IMPORTS = {
    ("__future__", "annotations"),
    ("dataclasses", "dataclass"),
    ("typethon", "inout"),
    ("typethon", "own"),
    ("typing", "Self"),
}


CONSTANT_PARTS = (ast.Constant, ast.UnaryOp, ast.BinOp, ast.Tuple, ast.Name, ast.operator, ast.unaryop, ast.Load)


@dataclass
class Constant:
    value: ast.expr
    annotation: ast.expr | None


@dataclass
class Module:
    classes: list[ast.ClassDef]
    funcs: list[ast.FunctionDef]
    math: bool
    copy: bool
    constants: dict[str, Constant]


class NegativeLiterals(ast.NodeTransformer):
    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        self.generic_visit(node)
        value = node.operand.value if isinstance(node.operand, ast.Constant) else None
        if isinstance(node.op, ast.USub) and type(value) in (int, float):
            assert isinstance(value, int | float)
            return ast.copy_location(ast.Constant(-value), node)
        return node


def validate(tree: ast.Module) -> Module:
    NegativeLiterals().visit(tree)
    validate_text(tree)
    module = Module([], [], False, False, {})
    for node in tree.body:
        if (named := constant(node)) is not None:
            validate_constant(node, named[0], named[1], module.constants)
        elif isinstance(node, ast.ClassDef):
            validate_class(node)
            module.classes.append(node)
        elif isinstance(node, ast.FunctionDef):
            validate_function(node)
            module.funcs.append(node)
        elif imported(node) == "math":
            module.math = True
        elif imported(node) == "copy":
            module.copy = True
        elif is_main_guard(node):
            validate_guard(node)
        elif not is_allowed_import(node):
            raise error_at(
                node,
                'only def, class, imports and the `if __name__ == "__main__"` guard may appear at the top level',
            )
    return module


def validate_text(tree: ast.Module) -> None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and not utf8(node.value):
            raise error_at(node, "a string cannot hold a lone surrogate; strings are UTF-8")


def utf8(text: str) -> bool:
    try:
        text.encode()
    except UnicodeEncodeError:
        return False
    return True


def constant(node: ast.stmt) -> tuple[str, Constant] | None:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id, Constant(node.value, None)
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
        return node.target.id, Constant(node.value, node.annotation)
    return None


def validate_constant(node: ast.stmt, name: str, value: Constant, constants: dict[str, Constant]) -> None:
    if name in constants:
        raise error_at(node, f"`{name}` is already a module constant; bind each constant once")
    none = next((part for part in ast.walk(value.value) if is_none(part)), None)
    if none is not None:
        raise error_at(none, "a module constant cannot be None")
    validate_constant_shape(value.value, constants, "a module constant")
    constants[name] = value


def validate_constant_shape(value: ast.expr, known: Container[str], what: str) -> None:
    for part in ast.walk(value):
        if not isinstance(part, CONSTANT_PARTS) or (isinstance(part, ast.Name) and part.id not in known):
            raise error_at(part, f"{what} is built from literals, operators, tuples and earlier module constants")


def imported(node: ast.stmt) -> str | None:
    if isinstance(node, ast.Import) and len(node.names) == 1 and node.names[0].asname is None:
        return node.names[0].name
    return None


def compares_identity(e: ast.Compare) -> bool:
    return isinstance(e.ops[0], ast.Is | ast.IsNot)


def is_constant(e: ast.AST, value: bool | None) -> bool:
    return isinstance(e, ast.Constant) and e.value is value


def is_none(e: ast.AST) -> bool:
    return is_constant(e, None)


def calls_builtin(e: ast.expr, name: str) -> TypeGuard[ast.Call]:
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == name


def call_args(e: ast.Call) -> list[ast.expr]:
    return [*e.args, *(kw.value for kw in e.keywords)]


def print_keywords(e: ast.Call) -> list[ast.keyword]:
    return sorted((kw for kw in e.keywords if kw.arg in ("sep", "end")), key=lambda kw: str(kw.arg), reverse=True)


def unquoted(e: ast.expr) -> ast.expr:
    if not (isinstance(e, ast.Constant) and isinstance(e.value, str)):
        return e
    try:
        inner = ast.parse(e.value, mode="eval").body
    except SyntaxError:
        raise error_at(e, f"the quoted type `{e.value}` is not a valid expression") from None
    for node in ast.walk(inner):
        ast.copy_location(node, e)
    return inner


def is_allowed_import(node: ast.stmt) -> bool:
    return isinstance(node, ast.ImportFrom) and all(
        (node.module, a.name) in ALLOWED_IMPORTS and a.asname is None for a in node.names
    )


def is_main_guard(node: ast.stmt) -> bool:
    if not isinstance(node, ast.If) or node.orelse:
        return False
    test = node.test
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


def validate_guard(node: ast.stmt) -> None:
    assert isinstance(node, ast.If)
    extra = [s for i, s in enumerate(node.body) if i or ast.unparse(s) != "main()"]
    if extra:
        raise error_at(extra[0], 'the `if __name__ == "__main__"` guard may only call `main()`')


def validate_class(node: ast.ClassDef) -> None:
    if node.bases or node.keywords:
        raise error_at(node, "classes cannot inherit")
    for deco in node.decorator_list:
        if not (isinstance(deco, ast.Name) and deco.id == "dataclass"):
            raise error_at(deco, "the only class decorator allowed is `@dataclass`")
    if not node.decorator_list:
        raise error_at(node, "a class needs `@dataclass`, which writes the constructor CPython calls")
    for item in node.body:
        if isinstance(item, ast.Pass):
            continue
        if isinstance(item, ast.FunctionDef):
            validate_method(item)
            continue
        if not is_field(item):
            raise error_at(item, "a class body holds only field annotations like `x: int` and methods")


def is_field(item: ast.stmt) -> TypeGuard[ast.AnnAssign]:
    return isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)


def validate_method(node: ast.FunctionDef) -> None:
    if node.name.startswith("__") and node.name.endswith("__"):
        raise error_at(node, f"special method `{node.name}` is not supported")
    args = node.args.args
    if not args or args[0].arg != "self":
        raise error_at(node, f"method `{node.name}` needs `self` as its first parameter")
    if args[0].annotation is None:
        args[0].annotation = ast.Name("Self", ctx=ast.Load(), lineno=args[0].lineno, col_offset=args[0].col_offset)
    validate_function(node)


def validate_function(node: ast.FunctionDef) -> None:
    if node.decorator_list:
        raise error_at(node, "function decorators are not supported")
    args = node.args
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg:
        raise error_at(node, "only plain positional parameters are supported")
    if node.returns is None:
        raise error_at(node, f"function `{node.name}` needs a return annotation like `-> None`")
    seen: set[str] = set()
    for arg in args.args:
        if arg.arg in seen:
            raise error_at(arg, f"duplicate argument '{arg.arg}' in function definition")
        seen.add(arg.arg)
        if arg.annotation is None:
            raise error_at(arg, f"parameter `{arg.arg}` needs a type annotation")


def same_expression(a: object, b: object) -> bool:
    if type(a) is not type(b):
        return False
    if isinstance(a, ast.AST):
        return all(same_expression(getattr(a, f), getattr(b, f)) for f in a._fields if f != "ctx")
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same_expression, a, b))
    return a == b


def access_path(e: ast.expr) -> list[ast.expr]:
    path = [e]
    while isinstance(path[0], ast.Attribute | ast.Subscript):
        path.insert(0, path[0].value)
    return path


def stored_roots(targets: list[ast.expr]) -> set[str]:
    return {root.id for t in targets if isinstance(root := access_path(t)[0], ast.Name)}


def index_names(targets: list[ast.expr]) -> set[str]:
    subscripts = [n for t in targets for n in ast.walk(t) if isinstance(n, ast.Subscript)]
    return {n.id for sub in subscripts for n in ast.walk(sub.slice) if isinstance(n, ast.Name)}
