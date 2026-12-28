import ast
from collections.abc import Mapping, Sequence

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.json.crossing import INFO_FIELD, INFO_HELD, INFO_KNOWN
from typethon.libraries.pydantic.fields import V1, FieldDecl
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import named, string_literal, tests_membership
from typethon.syntax.new_nodes import called, loaded, membership
from typethon.syntax.walk import Transformer, copied

INFO_TYPE = "ValidationInfo"
INFO_ADVICE = (
    "a validator reads `info.data['name']`, `info.data.get('name')`, `'name' in info.data`, "
    "`info.field_name` or `info.context`"
)


def is_data(e: ast.expr, info: str) -> bool:
    return isinstance(e, ast.Attribute) and e.attr == "data" and named(e.value, (info,))


class InfoUses(Transformer):
    def __init__(self, info: str, readable: Sequence[str], data: str) -> None:
        self.info = info
        self.data = data
        self.readable = readable
        self.named = False
        self.reads: list[str] = []
        self.tested: set[str] = set()
        self.demanded: list[str] = []

    def statement(self, stmt: ast.stmt) -> list[ast.stmt]:
        self.demanded = []
        made = self.visit(stmt)
        needed = [name for name in dict.fromkeys(self.demanded) if name not in self.tested]
        return [*(missing(name, stmt) for name in needed), made]

    def field_of(self, key: ast.expr, at: ast.AST) -> str:
        text = string_literal(key)
        if text is None or text not in self.readable:
            earlier = ", ".join(f"`{n}`" for n in self.readable) or "none"
            message = f"`{self.data}` is read by the name of a field declared before the checked one: {earlier}"
            raise error_at(key if text is None else at, Code.INVALID_ARGUMENTS, message)
        return text

    def value(self, name: str, at: ast.AST, prefix: str = INFO_HELD) -> ast.Name:
        if name not in self.reads:
            self.reads.append(name)
        return loaded(prefix + name, at)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if not is_data(node.value, self.info):
            self.generic_visit(node)
            return node
        if not isinstance(node.ctx, ast.Load):
            raise error_at(node, Code.INVALID_ASSIGNMENT, f"`{self.data}` is read, and a validator does not change it")
        name = self.field_of(node.slice, node)
        self.demanded.append(name)
        return self.value(name, node)

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        if tests_membership(node) and is_data(node.comparators[0], self.info):
            name = self.field_of(node.left, node)
            self.tested.add(name)
            return membership(node.ops[0], self.value(name, node, INFO_KNOWN), node)
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "get" and is_data(func.value, self.info):
            if not node.args or len(node.args) > 2 or node.keywords:
                message = f"`{self.data}.get` takes the name of a field and a default"
                raise error_at(node, Code.INVALID_ARGUMENTS, message)
            name = self.field_of(node.args[0], node)
            default = node.args[1] if len(node.args) == 2 else placed(ast.Constant(None), node)
            return placed(ast.IfExp(self.value(name, node, INFO_KNOWN), self.value(name, node), default), node)
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not named(node.value, (self.info,)):
            self.generic_visit(node)
            return node
        if node.attr == "field_name":
            self.named = True
            return placed(ast.Name(INFO_FIELD, ast.Load()), node)
        if node.attr == "context":
            return placed(ast.Constant(None), node)
        if node.attr == "data" and self.data == self.info:
            advice = f'read one field at a time, as `{self.data}["name"]` or `"name" in {self.data}`'
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{self.data}` is no dict here", help_only(advice))
        message = f"typethon gives a validator no `info.{node.attr}`; {INFO_ADVICE}"
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, help_only("read the field as `self`'s value instead"))

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if node.id == self.info:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{self.info}` is used by its parts; {INFO_ADVICE}")
        return node


def missing(name: str, at: ast.AST) -> ast.stmt:
    absent = placed(ast.UnaryOp(ast.Not(), loaded(INFO_KNOWN + name, at)), at)
    error = called("KeyError", [placed(ast.Constant(name), at)], at)
    return placed(ast.If(absent, [placed(ast.Raise(error, None), at)], []), at)


def info_parameter(item: ast.FunctionDef) -> ast.arg | None:
    a = item.args
    if len(a.args) != 3 or a.vararg or a.kwonlyargs or a.kwarg or a.defaults:
        return None
    last = a.args[2]
    shown = last.annotation
    ok = named(shown, (INFO_TYPE,)) or (isinstance(shown, ast.Attribute) and shown.attr == INFO_TYPE)
    return last if ok else None


def rewrite_info(
    item: ast.FunctionDef, targets: Sequence[str], fields: Mapping[str, FieldDecl]
) -> tuple[tuple[str, ...], bool] | None:
    info = info_parameter(item)
    if info is None:
        return None
    order = list(fields)
    data = info.arg if V1 in vars(info) else "info.data"
    uses = InfoUses(info.arg, order[: min(map(order.index, targets), default=0)], data)
    item.body = [made for stmt in item.body for made in uses.statement(stmt)]
    item.args.args.pop()
    for name in uses.reads:
        item.args.args.append(placed(ast.arg(INFO_KNOWN + name, loaded("bool", item)), item))
        item.args.args.append(placed(ast.arg(INFO_HELD + name, copied(fields[name].annotation)), item))
    if uses.named:
        item.args.args.append(placed(ast.arg(INFO_FIELD, loaded("str", item)), item))
    return tuple(uses.reads), uses.named
