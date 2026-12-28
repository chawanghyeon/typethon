import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.fastapi.params import DEPENDS, Function, Unit, unit_of
from typethon.libraries.fastapi.routes import ROUTE_METHODS
from typethon.libraries.pydantic.imports import MODEL_IMPORT, as_model, is_maker, with_one_root
from typethon.syntax.astutil import placed
from typethon.syntax.calls import method_call
from typethon.syntax.expressions import dotted_name
from typethon.syntax.imports import keep_names
from typethon.syntax.names import read_names
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import walk

STDLIB_DATACLASS = "dataclasses.dataclass"
KIND = "a `dataclass` that a route reaches"
APP_KINDS = ("FastAPI", "APIRouter")
API_ATTRS = (*ROUTE_METHODS, "api_route")


def router_names(tree: ast.Module, unit: Unit) -> set[str]:
    found: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.Assign | ast.AnnAssign) or not isinstance(node.value, ast.Call):
            continue
        target = assigned_target(node)
        if isinstance(target, ast.Name) and unit.imports.web_name(node.value.func) in APP_KINDS:
            found.add(target.id)
    return found


def routing_call(call: ast.Call, routers: set[str], attrs: tuple[str, ...]) -> bool:
    found = method_call(call)
    if found is None:
        return False
    root = dotted_name(found[1].value)
    return root is not None and root.split(".")[0] in routers and found[1].attr in attrs


def annotation_names(node: Function) -> set[str]:
    found = {n for a in walk(node.args) if isinstance(a, ast.arg) and a.annotation for n in read_names(a.annotation)}
    return found | (read_names(node.returns) if node.returns is not None else set())


def response_names(call: ast.Call) -> set[str]:
    return {n for kw in call.keywords if kw.arg == "response_model" for n in read_names(kw.value)}


def decorated_names(tree: ast.Module, routers: set[str]) -> set[str]:
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            routes = [d for d in node.decorator_list if isinstance(d, ast.Call) and routing_call(d, routers, API_ATTRS)]
            if routes:
                names |= annotation_names(node).union(*(response_names(d) for d in routes))
    return names


def called_names(tree: ast.Module, unit: Unit, routers: set[str]) -> set[str]:
    names: set[str] = set()
    for call in (n for n in walk(tree) if isinstance(n, ast.Call)):
        added = routing_call(call, routers, ("add_api_route",)) and len(call.args) == 2
        depends = unit.imports.web_name(call.func) in DEPENDS and bool(call.args)
        target = unit.defined(call.args[1 if added else 0]) if added or depends else None
        if isinstance(target, ast.FunctionDef | ast.AsyncFunctionDef):
            names |= annotation_names(target) | (response_names(call) if added else set())
    return names


def route_names(tree: ast.Module, unit: Unit, routers: set[str]) -> set[str]:
    return decorated_names(tree, routers) | called_names(tree, unit, routers)


def reached_classes(names: set[str], unit: Unit) -> list[ast.ClassDef]:
    found: dict[str, ast.ClassDef] = {}
    pending = sorted(names)
    while pending:
        cls = unit.defs.get(pending.pop())
        if not isinstance(cls, ast.ClassDef) or cls.name in found:
            continue
        found[cls.name] = cls
        for base in cls.bases:
            pending.extend(read_names(base))
        for stmt in cls.body:
            if isinstance(stmt, ast.AnnAssign):
                pending.extend(read_names(stmt.annotation))
    return list(found.values())


def mentions_init_var(e: ast.expr) -> bool:
    return any(
        (isinstance(n, ast.Name) and n.id == "InitVar") or (isinstance(n, ast.Attribute) and n.attr == "InitVar")
        for n in walk(e)
    )


def refuse_stmt(stmt: ast.stmt) -> str | None:
    if isinstance(stmt, ast.FunctionDef) and stmt.name == "__post_init__":
        return "`__post_init__` runs after the fields are read, and a model has no such step"
    if not isinstance(stmt, ast.AnnAssign):
        return None
    if mentions_init_var(stmt.annotation):
        return "`InitVar` is a parameter of `__init__` that is not a field, and a model reads only fields"
    value = stmt.value
    if isinstance(value, ast.Call) and any(kw.arg == "init" for kw in value.keywords):
        return "`field(init=False)` leaves a field out of `__init__`, and a model reads every field"
    return None


def refuse_option(node: ast.ClassDef) -> None:
    for stmt in node.body:
        reason = refuse_stmt(stmt)
        if reason is not None:
            raise error_at(
                stmt,
                Code.UNSUPPORTED_SYNTAX,
                f"`{node.name}` is reached by a route, which reads it as a model, and {reason}",
                help_only("write the class as a `BaseModel`, or keep it out of the route's types"),
            )


def import_models(tree: ast.Module, unit: Unit) -> None:
    missing = [n for n in ("BaseModel", "Field") if unit.imports.names.get(n) != f"pydantic.{n}"]
    last = max(i for i, n in enumerate(tree.body) if isinstance(n, ast.Import | ast.ImportFrom))
    [models] = ast.parse(MODEL_IMPORT).body
    assert isinstance(models, ast.ImportFrom)
    if missing:
        keep_names(models, missing)
        tree.body.insert(last + 1, placed(models, tree.body[last]))


def routed_dataclasses(tree: ast.Module, errors: Diagnostics) -> None:
    unit = unit_of(tree)
    makers = [name for name, qualified in unit.imports.names.items() if qualified == STDLIB_DATACLASS]
    routers = router_names(tree, unit)
    if not makers or not routers:
        return
    converted = 0
    for node in reached_classes(route_names(tree, unit, routers), unit):
        name = next((m for m in makers if any(is_maker(d, m) for d in node.decorator_list)), None)
        if name is None:
            continue
        with errors.within():
            refuse_option(node)
            as_model(node, name, KIND)
            converted += 1
    if converted:
        with_one_root(tree)
        import_models(tree, unit)
