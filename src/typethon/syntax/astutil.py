import ast
import copy
from abc import ABC, abstractmethod
from collections.abc import Collection, Container, Iterable, Iterator, Mapping
from dataclasses import dataclass
from types import EllipsisType
from typing import TypeGuard, TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at

IMPURE = (ast.Call, ast.Await, ast.NamedExpr, ast.Lambda, ast.ListComp, ast.GeneratorExp, ast.DictComp, ast.SetComp)


N = TypeVar("N", bound=ast.AST)
T = TypeVar("T")


@dataclass(frozen=True)
class Written:
    node: ast.AST

    def __deepcopy__(self, memo: dict[int, object]) -> "Written":
        return self


E = TypeVar("E", bound=ast.expr)


def write_as(node: ast.AST, written: ast.AST) -> None:
    vars(node)["written"] = Written(written)


def loads_from(stmt: ast.stmt, modules: Container[str | None]) -> TypeGuard[ast.ImportFrom]:
    return isinstance(stmt, ast.ImportFrom) and stmt.level == 0 and stmt.module in modules


def side_by_side(tree: ast.AST, twin: ast.AST) -> Iterator[tuple[ast.AST, ast.AST]]:
    return zip(ast.walk(tree), ast.walk(twin), strict=True)


def keep_written(tree: ast.AST, source: ast.AST) -> None:
    for node, written in side_by_side(tree, source):
        if isinstance(node, ast.expr):
            write_as(node, written)


COROUTINE = "coroutine"
KEPT = ("written", "file", "rank")


def keep_place(made: ast.AST, at: ast.AST, keys: tuple[str, ...] = KEPT) -> None:
    for key in keys:
        if key in vars(at):
            vars(made)[key] = vars(at)[key]


def is_coroutine(node: ast.AST) -> bool:
    return bool(vars(node).get(COROUTINE))


ASYNCIO_ERRORS = ("CancelledError", "TimeoutError")


class CoroutineNodes(ast.NodeTransformer):
    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if node.attr in ASYNCIO_ERRORS and isinstance(node.value, ast.Name) and node.value.id == "asyncio":
            name = ast.copy_location(ast.Name(node.attr, node.ctx), node)
            keep_place(name, node)
            return name
        self.generic_visit(node)
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.FunctionDef:
        self.generic_visit(node)
        plain = ast.FunctionDef(**{name: getattr(node, name) for name in node._fields})
        vars(plain)[COROUTINE] = True
        keep_place(plain, node)
        return ast.copy_location(plain, node)


def placed(made: N, at: ast.AST) -> N:
    keep_place(made, at)
    return ast.copy_location(made, at)


def source_at(source: str, at: ast.AST) -> list[ast.stmt]:
    return all_placed(ast.parse(source), at)


def all_placed(tree: ast.Module, at: ast.AST) -> list[ast.stmt]:
    for part in ast.walk(tree):
        placed(part, at)
    return tree.body


def order_of(node: ast.AST) -> tuple[int, int]:
    return getattr(node, "rank", 0), getattr(node, "lineno", 0)


def tuple_of(parts: list[ast.expr], at: ast.AST) -> ast.Tuple:
    return placed(ast.Tuple(parts, ast.Load()), at)


def whole(parts: list[ast.expr], at: ast.AST) -> ast.expr:
    return parts[0] if len(parts) == 1 else tuple_of(parts, at)


def stands_for(node: ast.AST) -> ast.AST:
    written = vars(node).get("written")
    return written.node if isinstance(written, Written) else node


def source_text(node: ast.AST) -> str:
    return ast.unparse(stands_for(node))


def tree_text(node: ast.AST) -> str:
    return ast.unparse(node)


def field_name(field: ast.AnnAssign) -> str:
    return tree_text(field.target)


def impure(e: ast.expr) -> bool:
    return any(isinstance(n, IMPURE) for n in ast.walk(e))


Comprehension = ast.ListComp | ast.GeneratorExp | ast.SetComp | ast.DictComp


def comprehension_items(e: Comprehension) -> list[ast.expr]:
    return [e.key, e.value] if isinstance(e, ast.DictComp) else [e.elt]


def call_args(e: ast.Call) -> list[ast.expr]:
    return [*e.args, *(kw.value for kw in e.keywords)]


def keyword_items(keywords: list[ast.keyword]) -> dict[str, ast.expr] | None:
    items = {kw.arg: kw.value for kw in keywords if kw.arg is not None}
    return items if len(items) == len(keywords) else None


def method_call(e: ast.expr) -> tuple[ast.Call, ast.Attribute] | None:
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute):
        return e, e.func
    return None


def called_name(e: ast.AST) -> str | None:
    return e.func.id if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) else None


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


def unquoted(e: ast.expr) -> ast.expr:
    text = string_literal(e)
    if text is None:
        return e
    try:
        return parsed_at(text, e)
    except SyntaxError:
        raise error_at(e, Code.INVALID_TYPE_FORM, f"the quoted type `{text}` is not a valid expression") from None


def parsed_at(text: str, at: ast.AST) -> ast.expr:
    made = ast.parse(text, mode="eval").body
    for node in ast.walk(made):
        keep_place(node, at, ("file", "rank"))
        ast.copy_location(node, at)
    return made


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


READ_BACK = "read_back"


def read_as(nodes: Iterable[ast.AST], name: str) -> list[ast.Name]:
    return [n for n in nodes if isinstance(n, ast.Name) and n.id == name]


def names_of(nodes: Iterable[ast.AST], name: str) -> list[ast.Name]:
    return [n for node in nodes for n in read_as(ast.walk(node), name)]


def is_method(e: ast.Call, name: str) -> bool:
    return isinstance(e.func, ast.Attribute) and e.func.attr == name


def as_list(e: ast.List | ast.Set | ast.Tuple) -> ast.List:
    return placed(ast.List(e.elts, ast.Load()), e)


DISPLAYS = (ast.List, ast.Set, ast.Tuple)


def display_items(e: ast.expr) -> list[ast.expr]:
    return e.elts if isinstance(e, DISPLAYS) else []


def int_literal(e: ast.expr) -> int | None:
    return e.value if isinstance(e, ast.Constant) and type(e.value) is int else None


def indexed(seq: ast.expr, index: ast.expr, node: ast.AST) -> ast.Subscript:
    return placed(ast.Subscript(copy.deepcopy(seq), index, ast.Load()), node)


def assigned(name: str, value: ast.expr, node: ast.AST) -> ast.Assign:
    return placed(ast.Assign([store_name(name, node)], value), node)


def called_on(e: ast.AST, method: str) -> ast.expr | None:
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and e.func.attr == method:
        return e.func.value
    return None


def string_literal(e: ast.expr) -> str | None:
    return e.value if isinstance(e, ast.Constant) and isinstance(e.value, str) else None


def generic_params(base: ast.expr) -> list[ast.expr] | None:
    if isinstance(base, ast.Subscript) and named(base.value, ("Generic",)):
        return subscripts(base)
    return None


def generic_name(node: ast.expr) -> str | None:
    if not isinstance(node, ast.Subscript):
        return None
    value = node.value
    if isinstance(value, ast.Name):
        return value.id
    task = isinstance(value, ast.Attribute) and value.attr == "Task" and named(value.value, ("asyncio",))
    return "asyncio_Task" if task else None


def union_parts(node: ast.expr) -> list[ast.expr] | None:
    return [node.left, node.right] if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr) else None


def starred(args: list[ast.expr]) -> bool:
    return any(isinstance(a, ast.Starred) for a in args)


def literal_type_name(e: ast.AST | None) -> str | None:
    if isinstance(e, ast.Constant) and type(e.value) in (bool, int, float, str):
        return type(e.value).__name__
    return None


def subscripted_name(e: ast.expr) -> ast.Name | None:
    return e.value if isinstance(e, ast.Subscript) and isinstance(e.value, ast.Name) else None


def is_false(e: ast.AST) -> bool:
    return isinstance(e, ast.Constant) and e.value is False


def is_ellipsis(e: ast.AST) -> bool:
    return is_constant(e, ...)


def has_yield(nodes: list[ast.AST]) -> bool:
    return any(isinstance(n, ast.Yield | ast.YieldFrom) for n in nodes)


def is_number(value: object) -> TypeGuard[int | float]:
    return isinstance(value, int | float) and not isinstance(value, bool)


def called_statement(node: ast.stmt) -> ast.Call | None:
    return node.value if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) else None


def is_not(e: ast.AST) -> TypeGuard[ast.UnaryOp]:
    return isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not)


def is_store(n: ast.AST) -> TypeGuard[ast.Name]:
    return isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)


def store_name(name: str, node: ast.AST) -> ast.Name:
    return placed(ast.Name(name, ast.Store()), node)


def subscripted(name: str, item: ast.expr) -> ast.Subscript:
    return placed(ast.Subscript(loaded(name, item), item, ast.Load()), item)


def replaced_in(body: list[ast.stmt], visitor: ast.NodeTransformer) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in body:
        done = visitor.visit(stmt)
        out += done if isinstance(done, list) else [done]
    return out


def loaded(name: str, node: ast.AST) -> ast.Name:
    return placed(ast.Name(name, ast.Load()), node)


def suspended_tries(node: ast.AST) -> list[ast.Try]:
    tries = [n for n in ast.walk(node) if isinstance(n, ast.Try) and n.handlers]
    return [t for t in tries if any(isinstance(y, ast.Yield) for s in t.body for y in ast.walk(s))]


def cleans_up(node: ast.AST) -> bool:
    return bool(suspended_tries(node))


def in_order(names: Iterable[E]) -> list[E]:
    return sorted(names, key=lambda n: (n.lineno, n.col_offset))


def every_arg(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> list[ast.arg]:
    a = node.args
    return [*a.args, *a.kwonlyargs, *([a.vararg] if a.vararg else []), *([a.kwarg] if a.kwarg else [])]


def annotated_parts(node: ast.expr) -> tuple[ast.expr, list[ast.expr]]:
    inner: ast.expr = node
    extra: list[ast.expr] = []
    while isinstance(inner, ast.Subscript) and named(inner.value, ("Annotated",)):
        parts = subscripts(inner)
        if len(parts) < 2:
            raise error_at(
                inner,
                Code.INVALID_TYPE_FORM,
                "`Annotated` takes a type and at least one more part, as `Annotated[int, Query(gt=0)]`",
            )
        inner, extra = parts[0], [*parts[1:], *extra]
    return inner, extra


def type_names(annotation: ast.expr | None) -> set[str]:
    if annotation is None:
        return set()
    return {n.id for n in ast.walk(unquoted(annotation)) if isinstance(n, ast.Name)}


def subscripts(node: ast.Subscript) -> list[ast.expr]:
    return node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]


def named_base(base: ast.expr) -> str | None:
    return generic_name(base) if isinstance(base, ast.Subscript) else base.id if isinstance(base, ast.Name) else None


def type_arguments(node: ast.Subscript, params: tuple[str, ...]) -> list[ast.expr]:
    parts = subscripts(node)
    if len(parts) != len(params):
        name = generic_name(node)
        raise error_at(
            node,
            Code.INVALID_GENERIC,
            f"`{name}` takes {len(params)} type argument(s), as `{name}[{', '.join(params)}]`",
        )
    return parts


def bare_constant(node: ast.AST) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)


def only_positional(a: ast.arguments) -> bool:
    return not (a.vararg or a.kwarg or a.kwonlyargs)


def own_statements(function: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.stmt]:
    return [s for s in function.body if not is_docstring(s)]


def is_docstring(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)


def calls_builtin(e: ast.expr, name: str) -> TypeGuard[ast.Call]:
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == name


def empty_set(e: ast.expr, names: tuple[str, ...] = ("set", "frozenset")) -> bool:
    return isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id in names and not call_args(e)


def is_constant(e: ast.AST, value: bool | EllipsisType | None) -> bool:
    return isinstance(e, ast.Constant) and e.value is value


def is_none(e: ast.AST) -> bool:
    return is_constant(e, None)


def joined_text(parts: list[str | ast.expr], at: ast.AST) -> ast.expr:
    values: list[ast.expr] = []
    for part in parts:
        last = values[-1] if values else None
        if isinstance(part, ast.expr):
            values.append(placed(ast.FormattedValue(part, -1, None), at))
        elif isinstance(last, ast.Constant):
            last.value = f"{last.value}{part}"
        else:
            values.append(placed(ast.Constant(part), at))
    return values[0] if len(values) == 1 and isinstance(values[0], ast.Constant) else placed(ast.JoinedStr(values), at)


def after_imports(body: list[ast.stmt]) -> int:
    for i, node in enumerate(body):
        if not (is_docstring(node) or isinstance(node, ast.Import | ast.ImportFrom)):
            return i
    return len(body)


def anchor_of(body: list[ast.stmt]) -> ast.stmt:
    return body[0] if body else ast.Pass(lineno=1, col_offset=0, end_lineno=1, end_col_offset=0)


def blank(e: ast.expr) -> bool:
    return not e.keys if isinstance(e, ast.Dict) else isinstance(e, DISPLAYS) and not e.elts


def bound_in(node: ast.AST) -> tuple[set[str], set[str]]:
    parts = list(ast.walk(node))
    return {n.id for n in parts if is_store(n)}, {a.arg for a in parts if isinstance(a, ast.arg)}


def assigning(name: str, value: ast.expr, at: ast.AST) -> ast.Assign:
    return placed(ast.Assign([placed(ast.Name(name, ast.Store()), at)], value), at)


def declaring(name: str, annotation: ast.expr | None, value: ast.expr, at: ast.AST) -> ast.Assign | ast.AnnAssign:
    made = assigning(name, value, at)
    return made if annotation is None else annotated_assign(made, copy.deepcopy(annotation))


def only_name(node: ast.Assign) -> ast.Name:
    target = node.targets[0]
    assert isinstance(target, ast.Name)
    return target


def annotated_assign(node: ast.Assign, annotation: ast.expr) -> ast.AnnAssign:
    return placed(ast.AnnAssign(only_name(node), annotation, node.value, 1), node)


def assigned_call(node: ast.stmt) -> ast.Call | None:
    if isinstance(node, ast.Assign | ast.AnnAssign) and isinstance(node.value, ast.Call):
        return node.value
    return None


def assigned_targets(node: ast.Assign | ast.AnnAssign) -> list[ast.expr]:
    return node.targets if isinstance(node, ast.Assign) else [node.target]


def assigned_names(node: ast.Assign | ast.AnnAssign) -> list[str]:
    return plain_names(assigned_targets(node))


def assigned_target(node: ast.Assign | ast.AnnAssign) -> ast.expr | None:
    if isinstance(node, ast.AnnAssign):
        return node.target
    return node.targets[0] if len(node.targets) == 1 else None


def hide_locals(tree: ast.AST) -> None:
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        names, given = bound_in(node)
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and n.id in names - given and not n.id.startswith("$"):
                n.id = f"$_{n.id}"


def calls_hidden(e: ast.Call, prefix: str) -> bool:
    return (called_name(e) or "").startswith(prefix)


def hidden_name(e: ast.Call, prefix: str) -> str:
    return (called_name(e) or "").removeprefix(prefix)


def attributes_in(node: ast.AST) -> set[str]:
    return {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}


def global_names(nodes: Iterable[ast.AST], kind: type[ast.Global | ast.Nonlocal] = ast.Global) -> set[str]:
    return {name for n in nodes if isinstance(n, kind) for name in n.names}


def parameter_names(args: ast.AST) -> set[str]:
    return {a.arg for a in ast.walk(args) if isinstance(a, ast.arg)}


def fixed_parameters(a: ast.arguments) -> list[ast.arg]:
    return [*a.posonlyargs, *a.args, *a.kwonlyargs]


def positional_defaults(a: ast.arguments) -> list[tuple[ast.arg, ast.expr | None]]:
    given = [*a.posonlyargs, *a.args]
    return list(zip(given, [*([None] * (len(given) - len(a.defaults))), *a.defaults], strict=True))


def keyword_defaults(a: ast.arguments) -> list[tuple[ast.arg, ast.expr | None]]:
    return list(zip(a.kwonlyargs, a.kw_defaults, strict=True))


def untaken(name: str, taken: set[str]) -> str:
    while name in taken:
        name += "_"
    taken.add(name)
    return name


def falls_through(body: list[ast.stmt]) -> bool:
    return not body or not isinstance(body[-1], ast.Return | ast.Raise)


def undocumented(body: list[ast.stmt]) -> list[ast.stmt]:
    return body[is_docstring(body[0]) :]


def head_name(e: ast.expr) -> str | None:
    return e.id if isinstance(e, ast.Name) else generic_name(e)


def classes_by_name(nodes: Iterable[ast.AST]) -> dict[str, ast.ClassDef]:
    return {n.name: n for n in nodes if isinstance(n, ast.ClassDef)}


def endless(stmt: ast.While) -> bool:
    return isinstance(stmt.test, ast.Constant) and bool(stmt.test.value)


def stops_while(stmt: ast.While) -> bool:
    return endless(stmt) and not any(isinstance(n, ast.Break) for n in ast.walk(stmt))


def stops_try(stmt: ast.Try, never: Container[ast.expr]) -> bool:
    if stmt.finalbody and not may_fall_off(stmt.finalbody, never):
        return True
    through = may_fall_off([*stmt.body, *stmt.orelse], never)
    return not through and not any(may_fall_off(h.body, never) for h in stmt.handlers)


def stops_here(stmt: ast.stmt, never: Container[ast.expr]) -> bool:
    if isinstance(stmt, ast.Return | ast.Raise):
        return True
    if isinstance(stmt, ast.If):
        return not may_fall_off(stmt.body, never) and not may_fall_off(stmt.orelse, never)
    if isinstance(stmt, ast.With | ast.AsyncWith):
        return not may_fall_off(stmt.body, never)
    if isinstance(stmt, ast.While):
        return stops_while(stmt)
    if isinstance(stmt, ast.Expr):
        return stmt.value in never
    return isinstance(stmt, ast.Try) and stops_try(stmt, never)


def may_fall_off(body: list[ast.stmt], never: Container[ast.expr] = ()) -> bool:
    return not any(stops_here(stmt, never) for stmt in body)


def functions_by_name(body: Iterable[ast.AST]) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    return {s.name: s for s in body if isinstance(s, ast.FunctionDef | ast.AsyncFunctionDef)}


def constants_at(values: Iterable[int | str | None], at: ast.AST) -> list[ast.expr]:
    return [placed(ast.Constant(v), at) for v in values]


def constant_list(values: Iterable[int | str], at: ast.AST) -> ast.List:
    return placed(ast.List(constants_at(values, at), ast.Load()), at)


def defines(node: ast.AST) -> TypeGuard[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]:
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)


def binder_name(node: ast.AST) -> str | None:
    if defines(node) or isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar):
        return node.name
    return node.rest if isinstance(node, ast.MatchMapping) else None


def is_moded(e: ast.AST) -> TypeGuard[ast.Subscript]:
    return isinstance(e, ast.Subscript) and named(e.value, ("inout", "own"))


def functions_in(node: ast.AST) -> list[ast.FunctionDef]:
    return [n for n in ast.walk(node) if isinstance(n, ast.FunctionDef)]


def all_leaves(exprs: Iterable[ast.expr]) -> list[ast.expr]:
    return [leaf for e in exprs for leaf in leaves(e)]


def plain_names(nodes: Iterable[ast.AST]) -> list[str]:
    return [n.id for n in nodes if isinstance(n, ast.Name)]


def sole_argument(call: ast.Call, alone: bool = True) -> ast.expr | None:
    if len(call.args) != 1 or isinstance(call.args[0], ast.Starred) or (alone and call.keywords):
        return None
    return call.args[0]


def plain_items(e: ast.expr | None) -> list[ast.expr] | None:
    items = e.elts if isinstance(e, ast.List | ast.Tuple) else None
    return None if items is None or any(isinstance(x, ast.Starred) for x in items) else items


def called_method(base: ast.expr, name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
    return placed(ast.Call(part_of(base, name, at), args, []), at)


def definition_names(nodes: Iterable[ast.AST]) -> set[str]:
    return {n.name for n in nodes if isinstance(n, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)}


def recalled(func: ast.expr, node: ast.Call) -> ast.Call:
    return placed(ast.Call(func, node.args, node.keywords), node)


def keep_names(node: ast.ImportFrom, wanted: Container[str]) -> list[ast.alias]:
    node.names = [a for a in node.names if a.name in wanted]
    return node.names


def sole_arg(node: ast.Call) -> ast.expr | None:
    return node.args[0] if len(node.args) == 1 else None


def free_name(e: ast.AST, taken: Container[str]) -> TypeGuard[ast.Name]:
    return isinstance(e, ast.Name) and e.id not in taken


def free_attribute(e: ast.AST, taken: Container[str]) -> TypeGuard[ast.Attribute]:
    return isinstance(e, ast.Attribute) and e.attr not in taken


def rebound_name(n: ast.AST) -> TypeGuard[ast.Name]:
    return isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)


def changes_part(n: ast.AST) -> TypeGuard[ast.Attribute | ast.Subscript]:
    return isinstance(n, ast.Attribute | ast.Subscript) and not isinstance(n.ctx, ast.Load)


def nodes_in(trees: Iterable[ast.AST]) -> list[ast.AST]:
    return [n for tree in trees for n in ast.walk(tree)]


def caught_classes(handler: ast.ExceptHandler) -> list[ast.expr]:
    if handler.type is None:
        return []
    return handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]


def keyword_values(node: ast.Call) -> dict[str, ast.expr]:
    return {k.arg: k.value for k in node.keywords if k.arg is not None}


def assigned_value(node: ast.AST) -> ast.expr | None:
    return node.value if isinstance(node, ast.Assign | ast.AnnAssign) else None


def bool_literal(e: ast.expr) -> bool | None:
    return e.value if isinstance(e, ast.Constant) and isinstance(e.value, bool) else None


def minus_one(at: ast.AST) -> ast.expr:
    return placed(ast.UnaryOp(ast.USub(), placed(ast.Constant(1), at)), at)


def compared_pair(test: ast.Compare) -> tuple[ast.expr, ast.expr]:
    return test.left, test.comparators[0]


def name_attribute(e: ast.expr) -> ast.Attribute | None:
    return e if isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) else None


def listed_items(e: ast.expr) -> list[ast.expr]:
    return list(e.elts) if isinstance(e, ast.List | ast.Tuple) else [e]


def imports_from(node: ast.AST, module: str) -> TypeGuard[ast.ImportFrom]:
    return isinstance(node, ast.ImportFrom) and node.module == module


def annotated_fields(node: ast.ClassDef) -> list[ast.AnnAssign]:
    return [i for i in node.body if isinstance(i, ast.AnnAssign) and isinstance(i.target, ast.Name)]


def assigned_name(node: ast.AST) -> str | None:
    target = assigned_target(node) if isinstance(node, ast.Assign | ast.AnnAssign) else None
    return target.id if isinstance(target, ast.Name) else None


def bound_arguments(names: Iterable[str], call: ast.Call) -> dict[str, ast.expr]:
    return dict(zip(names, call.args, strict=False)) | keyword_values(call)


class OwnStatements(ast.NodeTransformer):
    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return node


def visited(visitor: ast.NodeTransformer, e: ast.expr) -> ast.expr:
    made = visitor.visit(e)
    assert isinstance(made, ast.expr)
    return made


def visit_arguments(visitor: ast.NodeTransformer, call: ast.Call) -> None:
    call.args = [visitor.visit(a) for a in call.args]
    for kw in call.keywords:
        kw.value = visitor.visit(kw.value)


def rows_listed(source: ast.expr) -> ast.expr:
    if isinstance(source, ast.Tuple) and source.elts and all(isinstance(row, ast.Tuple) for row in source.elts):
        return as_list(source)
    return source


def stored_attributes(node: ast.AST) -> list[ast.Attribute]:
    return [n for n in ast.walk(node) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)]


def with_return(node: ast.stmt, value: ast.expr) -> ast.FunctionDef:
    assert isinstance(node, ast.FunctionDef) and isinstance(node.body[0], ast.Return)
    node.body[0].value = value
    return node


def awaited_call(e: ast.expr) -> ast.Call | None:
    return e.value if isinstance(e, ast.Await) and isinstance(e.value, ast.Call) else None


def called(name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
    return placed(ast.Call(loaded(name, at), args, []), at)


def stores_part(s: ast.Assign | ast.AnnAssign) -> bool:
    return isinstance(assigned_target(s), ast.Attribute | ast.Subscript)


def is_place(e: ast.AST) -> TypeGuard[ast.Name | ast.Attribute | ast.Subscript]:
    return isinstance(e, ast.Name | ast.Attribute | ast.Subscript)


def written_call(name: str, args: list[ast.expr], at: ast.expr) -> ast.Call:
    call = called(name, args, at)
    write_as(call, at)
    return call


def classes_in(nodes: Iterable[ast.AST], names: Container[str]) -> list[ast.ClassDef]:
    return [n for n in nodes if is_class_in(n, names)]


def tests_membership(e: ast.expr) -> TypeGuard[ast.Compare]:
    return isinstance(e, ast.Compare) and len(e.ops) == 1 and isinstance(e.ops[0], ast.In | ast.NotIn)


def membership(op: ast.cmpop, found: ast.expr, at: ast.AST) -> ast.expr:
    return found if isinstance(op, ast.In) else placed(ast.UnaryOp(ast.Not(), found), at)


def is_class_in(node: ast.AST, names: Container[str]) -> TypeGuard[ast.ClassDef]:
    return isinstance(node, ast.ClassDef) and node.name in names


def decorated_by(item: ast.FunctionDef | ast.AsyncFunctionDef, name: str) -> bool:
    return any(named(d, (name,)) for d in item.decorator_list)


def drop_empty_imports(tree: ast.Module) -> None:
    tree.body = [n for n in tree.body if not (isinstance(n, ast.ImportFrom) and not n.names)]


def takes_type_variables(node: ast.ClassDef) -> bool:
    return any(generic_params(b) is not None for b in node.bases)


def part_of(e: ast.expr, name: str, at: ast.AST) -> ast.Attribute:
    return placed(ast.Attribute(e, name, ast.Load()), at)


def yielding(s: ast.AST) -> TypeGuard[ast.Expr]:
    return isinstance(s, ast.Expr) and isinstance(s.value, ast.Yield)


def yielded(s: ast.AST) -> ast.expr | None:
    return s.value.value if yielding(s) and isinstance(s.value, ast.Yield) else None


def is_literal(e: ast.expr) -> bool:
    return isinstance(e.operand if isinstance(e, ast.UnaryOp) else e, ast.Constant)


class NameMap(ast.NodeTransformer):
    def __init__(self, names: Mapping[str, str]) -> None:
        self.names = names

    def visit_Name(self, node: ast.Name) -> ast.Name:
        node.id = self.names.get(node.id, node.id)
        return node


def comprehension_targets(e: Comprehension) -> set[str]:
    return {n.id for g in e.generators for n in ast.walk(g.target) if isinstance(n, ast.Name)}


class ComprehensionScopes(ast.NodeTransformer, ABC):
    @abstractmethod
    def enter(self, node: Comprehension) -> None: ...

    @abstractmethod
    def leave(self) -> None: ...

    def comprehension(self, node: Comprehension) -> ast.expr:
        first = node.generators[0]
        first.iter = self.visit(first.iter)
        self.enter(node)
        for k, g in enumerate(node.generators):
            g.iter = self.visit(g.iter) if k else g.iter
            g.ifs = [self.visit(i) for i in g.ifs]
        if isinstance(node, ast.DictComp):
            node.key, node.value = self.visit(node.key), self.visit(node.value)
        else:
            node.elt = self.visit(node.elt)
        self.leave()
        return node

    visit_ListComp = comprehension
    visit_SetComp = comprehension
    visit_GeneratorExp = comprehension
    visit_DictComp = comprehension


class ScopeMap(NameMap):
    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.arg = self.names.get(node.arg, node.arg)
        self.generic_visit(node)
        return node

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.ExceptHandler:
        self.generic_visit(node)
        node.name = self.names.get(node.name or "", node.name)
        return node


def bound_names(func: ast.AST) -> set[str]:
    caught = {h.name for h in ast.walk(func) if isinstance(h, ast.ExceptHandler) and h.name is not None}
    return caught.union(*bound_in(func))


def without_names(values: Mapping[str, T], names: Collection[str]) -> dict[str, T]:
    return {name: value for name, value in values.items() if name not in names}


def first_return(func: ast.AST) -> ast.Return | None:
    return next((n for n in own_nodes(func) if isinstance(n, ast.Return)), None)


def own_nodes(node: ast.AST) -> list[ast.AST]:
    found: list[ast.AST] = []
    for child in ast.iter_child_nodes(node):
        found.append(child)
        if not isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef):
            found += own_nodes(child)
    return found


def parents_in(node: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: parent for parent in ast.walk(node) for child in ast.iter_child_nodes(parent)}


def is_block(value: object) -> TypeGuard[list[ast.stmt]]:
    return isinstance(value, list) and bool(value) and isinstance(value[0], ast.stmt)


def calls_within(node: ast.AST) -> list[ast.Call]:
    return [n for n in ast.walk(node) if isinstance(n, ast.Call)]


def loaded_names(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def names_within(node: ast.AST) -> list[ast.Name]:
    return [n for n in ast.walk(node) if isinstance(n, ast.Name)]


def read_names(e: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(e) if isinstance(n, ast.Name)}


class Shadowing(ast.NodeTransformer):
    def __init__(self) -> None:
        self.hidden: list[set[str]] = []

    def scope(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> ast.AST:
        self.hidden.append(bound_names(node))
        self.generic_visit(node)
        self.hidden.pop()
        return node

    visit_FunctionDef = scope
    visit_AsyncFunctionDef = scope
    visit_Lambda = scope

    def visible(self, e: ast.expr, names: Container[str]) -> str | None:
        if isinstance(e, ast.Name) and e.id in names and not any(e.id in found for found in self.hidden):
            return e.id
        return None


def name_import(module: str, name: str, at: ast.AST) -> ast.ImportFrom:
    return placed(ast.ImportFrom(module, [ast.alias(name)], 0), at)


def module_import(module: str, at: ast.AST) -> ast.Import:
    return placed(ast.Import([ast.alias(module)]), at)


def taken_names(tree: ast.Module, modules: Container[str | None], names: Container[str]) -> set[str]:
    found: set[str] = set()
    for node in list(tree.body):
        if isinstance(node, ast.ImportFrom) and node.module in modules:
            found |= {a.name for a in node.names if a.name in names and a.asname is None}
            node.names = [a for a in node.names if a.name not in names or a.asname is not None]
            if not node.names:
                tree.body.remove(node)
    return found


def imports_whole(tree: ast.Module, module: str) -> bool:
    return any_alias(tree, ast.Import, module)


def imports_by_name(tree: ast.Module, name: str) -> bool:
    return any_alias(tree, ast.ImportFrom, name)


def any_alias(tree: ast.Module, kind: type[ast.Import | ast.ImportFrom], name: str) -> bool:
    return any(isinstance(s, kind) and any(a.name == name for a in s.names) for s in tree.body)
