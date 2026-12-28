import ast
from collections.abc import Container, Mapping

from typethon.diagnostics.errors import help_only
from typethon.middle.conversions import STR_CASES
from typethon.syntax.astutil import is_coroutine, source_text
from typethon.syntax.contracts import lends_result
from typethon.syntax.declarations import annotated_fields, functions_by_name
from typethon.syntax.expressions import dotted_name, is_none, literal_type_name, named
from typethon.syntax.flow import has_yield, may_fall_off
from typethon.syntax.names import is_store
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import own_nodes, walk
from typethon.validate.class_shape import members
from typethon.validate.generator_types import ITERATORS

Known = Mapping[str, str]

ITSELF = "the result asked for"
WRITE_RESULT = help_only("write the type it returns after the parameters")
SHARED = ("int", "float", "str", "bool", "bytes")
MADE = {"len": "int", "ord": "int", "str": "str", "repr": "str", "chr": "str", "float": "float", "bool": "bool"}
TEXT_METHODS = (*STR_CASES, "strip", "lstrip", "rstrip", "replace", "join", "format", "zfill", "center")
COUNTS = (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)


def shown_operation(e: ast.BinOp, known: Known) -> str | None:
    kinds = {shown_type(e.left, known), shown_type(e.right, known)} - {ITSELF}
    if kinds == {"str"} and isinstance(e.op, ast.Add):
        return "str"
    if not kinds <= {"int", "float"} or not isinstance(e.op, (*COUNTS, ast.Div)):
        return None
    if isinstance(e.op, ast.Div) or "float" in kinds:
        return "float"
    return "int" if kinds else ITSELF


def shown_call(e: ast.Call, known: Known) -> str | None:
    f = e.func
    if isinstance(f, ast.Attribute) and f.attr in TEXT_METHODS and shown_type(f.value, known) == "str":
        return "str"
    return known.get(f"{dotted_name(f)}()")


def shown_type(e: ast.expr, known: Known) -> str | None:
    if isinstance(e, ast.JoinedStr):
        return "str"
    if isinstance(e, ast.Compare) or (isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not)):
        return "bool"
    if isinstance(e, ast.BinOp):
        return shown_operation(e, known)
    if isinstance(e, ast.Call):
        return shown_call(e, known)
    return literal_type_name(e) or known.get(dotted_name(e) or "")


def shared_type(annotation: ast.expr | None) -> str | None:
    return annotation.id if named(annotation, SHARED) else None


def typed_fields(owner: ast.ClassDef) -> dict[str, str]:
    init = functions_by_name(owner.body).get("__init__")
    kept = [] if init is None else [n for n in own_nodes(init) if isinstance(n, ast.AnnAssign)]
    placed = [(n.target.attr, n.annotation) for n in kept if isinstance(n.target, ast.Attribute)]
    named_fields = [(source_text(n.target), n.annotation) for n in annotated_fields(owner)]
    return {name: t for name, annotation in [*named_fields, *placed] if (t := shared_type(annotation)) is not None}


def outside_types(node: ast.FunctionDef, owner: ast.ClassDef | None, names: Container[str]) -> dict[str, str]:
    receiver = f"{node.args.args[0].arg}." if owner is not None and node.args.args else ""
    fields = {} if owner is None else {f"{receiver}{name}": t for name, t in typed_fields(owner).items()}
    made = {f"{name}()": t for name, t in MADE.items() if name not in names}
    return {**made, **fields, f"{receiver}{node.name}()": ITSELF}


def known_types(node: ast.FunctionDef, outside: Known) -> dict[str, str]:
    known, body = dict(outside), own_nodes(node)
    single = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
    params = {a.arg: shared_type(a.annotation) for a in single}
    stored = [n.id for n in body if is_store(n)]
    known |= {name: t for name, t in params.items() if t is not None and name not in stored}
    taken = {a.arg for a in own_parameters(node.args)}
    for n in [n for n in body if isinstance(n, ast.Assign)]:
        name = assigned_name(n) or ""
        if name not in taken and stored.count(name) == 1 and (t := shown_type(n.value, known)) is not None:
            known[name] = t
    return known


def shown_result(node: ast.FunctionDef, outside: Known) -> str | None:
    body, known = own_nodes(node), known_types(node, outside)
    if any(isinstance(n, ast.YieldFrom) for n in body):
        return None
    if has_yield(body):
        given = [n.value for n in body if isinstance(n, ast.Yield)]
        items = {"None" if e is None or is_none(e) else shown_type(e, known) for e in given}
        item = items.pop() if len(items) == 1 else None
        return None if item in (None, ITSELF) else f"{ITERATORS[is_coroutine(node)]}[{item}]"
    returned = [n.value for n in body if isinstance(n, ast.Return)]
    kinds = {None if e is None else shown_type(e, known) for e in returned} - {ITSELF}
    return None if len(kinds) != 1 or may_fall_off(node.body) else kinds.pop()


def overrides_of(
    owner: ast.ClassDef, name: str, classes: list[ast.ClassDef]
) -> list[tuple[ast.FunctionDef, ast.ClassDef]]:
    below = {owner.name}
    for cls in classes:
        if any(named(base, below) for base in cls.bases):
            below.add(cls.name)
    return [(members(c)[name], c) for c in classes if c is not owner and c.name in below and name in members(c)]


def written_or_shown(node: ast.FunctionDef, outside: Known) -> str | None:
    if lends_result(node):
        return None
    if node.returns is None:
        return shown_result(node, outside)
    names = {n.id for n in walk(node.returns) if isinstance(n, ast.Name)}
    return None if "Self" in names else source_text(node.returns)
