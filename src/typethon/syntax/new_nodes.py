import ast
import builtins
from collections.abc import Container, Iterable, Sequence

from typethon.syntax.astutil import placed, receiver_last, relocated, source_text, write_as
from typethon.syntax.scopes import SLOT
from typethon.syntax.statements import only_name
from typethon.syntax.walk import copied


def lambda_of(node: ast.AST, params: list[str], body: ast.expr) -> ast.Lambda:
    arguments = ast.arguments([], [ast.arg(p) for p in params], None, [], [], None, [])
    return relocated(ast.Lambda(arguments, body), node)


def tuple_of(parts: list[ast.expr], at: ast.AST) -> ast.Tuple:
    return placed(ast.Tuple(parts, ast.Load()), at)


def whole(parts: list[ast.expr], at: ast.AST) -> ast.expr:
    return parts[0] if len(parts) == 1 else tuple_of(parts, at)


def as_list(e: ast.List | ast.Set | ast.Tuple) -> ast.List:
    return placed(ast.List(e.elts, ast.Load()), e)


def indexed(seq: ast.expr, index: ast.expr, node: ast.AST) -> ast.Subscript:
    return placed(ast.Subscript(copied(seq), index, ast.Load()), node)


def assigning(name: str, value: ast.expr, node: ast.AST) -> ast.Assign:
    return placed(ast.Assign([store_name(name, node)], value), node)


def deleting(name: str, node: ast.AST) -> ast.Delete:
    return placed(ast.Delete([placed(ast.Name(name, ast.Del()), node)]), node)


def store_name(name: str, node: ast.AST) -> ast.Name:
    return placed(ast.Name(name, ast.Store()), node)


def subscripted(name: str, item: ast.expr) -> ast.Subscript:
    return placed(ast.Subscript(loaded(name, item), item, ast.Load()), item)


def loaded(name: str, node: ast.AST) -> ast.Name:
    return placed(ast.Name(name, ast.Load()), node)


def joined_text(parts: list[str | ast.expr], at: ast.AST) -> ast.expr:
    values: list[ast.expr] = []
    for part in parts:
        last = values[-1] if values else None
        if isinstance(part, ast.expr):
            values.append(placed(ast.FormattedValue(part, ord("s"), None), at))
        elif isinstance(last, ast.Constant):
            last.value = f"{last.value}{part}"
        else:
            values.append(placed(ast.Constant(part), at))
    return values[0] if len(values) == 1 and isinstance(values[0], ast.Constant) else placed(ast.JoinedStr(values), at)


def declaring(name: str, annotation: ast.expr | None, value: ast.expr, at: ast.AST) -> ast.Assign | ast.AnnAssign:
    made = assigning(name, value, at)
    return made if annotation is None else annotated_assign(made, copied(annotation))


def annotated_assign(node: ast.Assign, annotation: ast.expr) -> ast.AnnAssign:
    return placed(ast.AnnAssign(only_name(node), annotation, node.value, 1), node)


def constants_at(values: Iterable[int | str | bytes | None], at: ast.AST) -> list[ast.expr]:
    return [placed(ast.Constant(v), at) for v in values]


def constant_list(values: Iterable[int | str | bytes], at: ast.AST) -> ast.List:
    return placed(ast.List(constants_at(values, at), ast.Load()), at)


def called_method(base: ast.expr, name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
    return placed(ast.Call(part_of(base, name, at), args, []), at)


def written_to(file: ast.expr, text: ast.expr, at: ast.AST) -> ast.Call:
    return receiver_last(called_method(file, "write", [text], at))


def recalled(func: ast.expr, node: ast.Call) -> ast.Call:
    return placed(ast.Call(func, node.args, node.keywords), node)


def minus_one(at: ast.AST) -> ast.expr:
    return placed(ast.UnaryOp(ast.USub(), placed(ast.Constant(1), at)), at)


def rows_listed(source: ast.expr) -> ast.expr:
    if isinstance(source, ast.Tuple) and source.elts and all(isinstance(row, ast.Tuple) for row in source.elts):
        return as_list(source)
    return source


def with_return(node: ast.stmt, value: ast.expr) -> ast.FunctionDef:
    assert isinstance(node, ast.FunctionDef) and isinstance(node.body[0], ast.Return)
    node.body[0].value = value
    return node


def callee(name: str, at: ast.AST) -> ast.Name:
    made = loaded(name, at)
    if hasattr(builtins, name):
        vars(made)[SLOT] = f"${name}"
    return made


def called(name: str, args: list[ast.expr], at: ast.AST, **named: ast.expr) -> ast.Call:
    keywords = [placed(ast.keyword(key, value), at) for key, value in named.items()]
    return placed(ast.Call(callee(name, at), args, keywords), at)


def written_call(name: str, args: list[ast.expr], at: ast.expr) -> ast.Call:
    call = called(name, args, at)
    write_as(call, at)
    return call


def membership(op: ast.cmpop, found: ast.expr, at: ast.AST) -> ast.expr:
    return found if isinstance(op, ast.In) else placed(ast.UnaryOp(ast.Not(), found), at)


def is_present(e: ast.expr, at: ast.AST) -> ast.expr:
    return placed(ast.Compare(e, [ast.IsNot()], constants_at([None], at)), at)


def conjunction(tests: list[ast.expr], at: ast.AST) -> ast.expr:
    if not tests:
        return placed(ast.Constant(True), at)
    return tests[0] if len(tests) == 1 else placed(ast.BoolOp(ast.And(), tests), at)


def part_of(e: ast.expr, name: str, at: ast.AST) -> ast.Attribute:
    return placed(ast.Attribute(e, name, ast.Load()), at)


def name_import(module: str, name: str, at: ast.AST, bound: str | None = None) -> ast.ImportFrom:
    return placed(ast.ImportFrom(module, [placed(ast.alias(name, bound), at)], 0), at)


def module_import(module: str, at: ast.AST) -> ast.Import:
    return placed(ast.Import([ast.alias(module)]), at)


def yielding_item(value: ast.expr, at: ast.AST) -> ast.stmt:
    return placed(ast.Expr(placed(ast.Yield(value), at)), at)


class KeptValues:
    def __init__(self, prefix: str, shown: dict[str, str], changing: Container[ast.AST] = ()) -> None:
        self.prefix, self.shown, self.changing = prefix, shown, changing
        self.count = 0
        self.steps: list[ast.stmt] = []

    def taken(self) -> list[ast.stmt]:
        steps, self.steps = self.steps, []
        return steps

    def value(self, value: ast.expr) -> ast.expr:
        stays = isinstance(value, ast.Name | ast.Constant) and value not in self.changing
        return value if stays else self.held(value)

    def held(self, value: ast.expr) -> ast.expr:
        self.count += 1
        name = f"{self.prefix}{self.count}"
        self.shown[name] = source_text(value)
        self.steps.append(assigning(name, value, value))
        return loaded(name, value)

    def arguments(self, args: list[ast.expr], keywords: list[ast.keyword]) -> tuple[list[ast.expr], list[ast.keyword]]:
        given = [self.value(a) for a in args]
        return given, [placed(ast.keyword(k.arg, self.value(k.value)), k) for k in keywords]


def entries_given(tables: Sequence[ast.expr], call: ast.Call) -> ast.expr:
    names = [None if k.arg is None else placed(ast.Constant(k.arg), k) for k in call.keywords]
    return placed(ast.Dict([*(None for _ in tables), *names], [*tables, *(k.value for k in call.keywords)]), call)
