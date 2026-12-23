import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.program import Class
from typethon.middle.types import BOOL, FLOAT, INT, NONE, STR, ClassT, DictT, ListT, OptT, Type, VarTupleT, show
from typethon.syntax.astutil import called, placed, visit_arguments
from typethon.syntax.walk import Transformer

ASDICT_FLAGS = 49
ASDICT_BIT = 32
ASDICT_ADVICE = (
    "pass a dataclass whose fields are `int`, `float`, `bool`, `str`, optionals, lists, dicts with `str` keys "
    "and such dataclasses"
)


def dataclass_import(node: ast.stmt) -> ast.ImportFrom | None:
    if isinstance(node, ast.ImportFrom) and node.module == "dataclasses" and node.level == 0:
        return node
    return None


def is_asdict(e: ast.expr) -> bool:
    return isinstance(e, ast.Name) and e.id == "asdict"


class AsdictCalls(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors
        self.count = 0

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if not is_asdict(node.func):
            self.generic_visit(node)
            return node
        visit_arguments(self, node)
        if len(node.args) != 1 or node.keywords or isinstance(node.args[0], ast.Starred):
            message = "`asdict` takes one dataclass object, and no `dict_factory`"
            with self.errors.within():
                raise error_at(node, Code.INVALID_ARGUMENTS, message)
            return node
        self.count += 1
        flags = [placed(ast.Constant(ASDICT_FLAGS), node), placed(ast.Constant(-1), node)]
        return called("JsonValue", [called("pydantic_dumps", [node.args[0], *flags], node)], node)

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if is_asdict(node) and isinstance(node.ctx, ast.Load):
            with self.errors.within():
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, "`asdict` is called, as `asdict(obj)`, not passed on")
        return node


def lower_asdict(tree: ast.Module, errors: Diagnostics) -> bool:
    wanted = False
    body: list[ast.stmt] = []
    for stmt in tree.body:
        found = dataclass_import(stmt)
        if found is not None and any(a.name == "asdict" and a.asname is None for a in found.names):
            wanted = True
            found.names = [a for a in found.names if a.name != "asdict"]
            if not found.names:
                continue
        body.append(stmt)
    if not wanted:
        return False
    tree.body = body
    calls = AsdictCalls(errors)
    calls.visit(tree)
    return calls.count > 0


def written_otherwise(t: Type) -> str:
    return f"a value of type {show(t)} would be written differently from CPython's `asdict`"


def container_problem(t: Type, classes: dict[str, Class], models: set[str], seen: tuple[str, ...]) -> str | None:
    if isinstance(t, VarTupleT):
        return "a tuple stays a tuple in CPython's `asdict`"
    if isinstance(t, DictT) and t.key != STR:
        return "a dict key that is not a `str` would be written as text"
    assert isinstance(t, OptT | ListT | DictT)
    inner = t.inner if isinstance(t, OptT) else t.elem if isinstance(t, ListT) else t.value
    return asdict_problem(inner, classes, models, seen)


def class_problem(t: ClassT, classes: dict[str, Class], models: set[str], seen: tuple[str, ...]) -> str | None:
    if t.name in models:
        return f"`{t.name}` is a pydantic model, and `asdict` raises TypeError for it; use `model_dump()`"
    if t.name not in classes or not classes[t.name].dataclass:
        return written_otherwise(t)
    if t.name in seen:
        return None
    found = (asdict_problem(ft, classes, models, (*seen, t.name)) for ft in classes[t.name].fields.values())
    return next((p for p in found if p is not None), None)


def asdict_problem(t: Type, classes: dict[str, Class], models: set[str], seen: tuple[str, ...] = ()) -> str | None:
    if t in (INT, FLOAT, BOOL, STR, NONE):
        return None
    if isinstance(t, OptT | ListT | DictT):
        return container_problem(t, classes, models, seen)
    if isinstance(t, ClassT):
        return class_problem(t, classes, models, seen)
    return written_otherwise(t)


def check_asdict(e: ast.Call, t: Type, classes: dict[str, Class], models: set[str]) -> None:
    flags = e.args[1]
    if not (isinstance(flags, ast.Constant) and isinstance(flags.value, int) and flags.value & ASDICT_BIT):
        return
    problem = asdict_problem(t, classes, models) if isinstance(t, ClassT) else "it takes a dataclass object"
    if problem is not None:
        raise error_at(
            e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`asdict` of {show(t)}: {problem}", help_only(ASDICT_ADVICE)
        )
