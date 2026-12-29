import ast
from collections.abc import Container

from typethon.libraries.pydantic.source import FILL_GIVEN
from typethon.libraries.pydantic.specs import SPEC_KEYS, V1_DUMPS
from typethon.syntax.annotation_parts import generic_name
from typethon.syntax.calls import call_args, is_method
from typethon.syntax.expressions import changes_part, is_none, string_literal
from typethon.syntax.scopes import parameter_names
from typethon.syntax.walk import Visitor, walk

MUTATORS = (
    "append",
    "extend",
    "insert",
    "remove",
    "pop",
    "clear",
    "sort",
    "reverse",
    "add",
    "discard",
    "update",
    "setdefault",
    "popitem",
    "intersection_update",
    "difference_update",
    "symmetric_difference_update",
)
SAFE_CALLS = (
    "len",
    "print",
    "sorted",
    "sum",
    "min",
    "max",
    "any",
    "all",
    "list",
    "set",
    "tuple",
    "dict",
    "str",
    "repr",
    "enumerate",
    "reversed",
    "zip",
    "isinstance",
    "int",
    "float",
    "bool",
    "range",
)
SAFE_METHODS = ("join", "count", "index", "startswith", "endswith", "get", "keys", "values", "items", "copy")
V1_COPY = "copy"
COPY_KEYS = ("update", "deep")


def keyword_methods(tree: ast.Module) -> set[str]:
    keys = {*SPEC_KEYS, *COPY_KEYS}
    found = [n for n in walk(tree) if isinstance(n, ast.FunctionDef) and n.name in (*V1_DUMPS, V1_COPY)]
    return {n.name for n in found if parameter_names(n.args) & keys}


def copies_model(call: ast.Call, own: Container[str]) -> bool:
    if is_method(call, V1_COPY) and V1_COPY not in own:
        return any(kw.arg in (*COPY_KEYS, *SPEC_KEYS) for kw in call.keywords)
    return is_method(call, "model_copy")


def updated_with(call: ast.Call) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg == "update"), None)


def update_pairs(call: ast.Call) -> list[tuple[str, ast.expr]] | None:
    update = updated_with(call)
    if update is None or is_none(update):
        return []
    pairs: list[tuple[str, ast.expr]] = []
    if isinstance(update, ast.Dict):
        for key, value in zip(update.keys, update.values, strict=True):
            text = None if key is None else string_literal(key)
            if text is not None:
                pairs.append((text, value))
    if not isinstance(update, ast.Dict) or len(pairs) != len(update.keys):
        return None
    return pairs


def safe_callee(callee: str, decls: Container[str]) -> bool:
    if callee.startswith("."):
        return callee[1:] in SAFE_METHODS
    return callee in decls or callee in SAFE_CALLS


def reached(target: ast.expr) -> list[str]:
    found: list[str] = []
    node = target.value if isinstance(target, ast.Attribute) else target
    while isinstance(node, ast.Attribute | ast.Subscript):
        if isinstance(node, ast.Attribute):
            found.append(node.attr)
        node = node.value
    return found


def callee_of(func: ast.expr) -> str:
    if isinstance(func, ast.Attribute):
        return "." + func.attr
    if isinstance(func, ast.Subscript):
        return generic_name(func) or ""
    return func.id if isinstance(func, ast.Name) else ""


class Scan(Visitor):
    def __init__(self) -> None:
        self.used: set[str] = set()
        self.updates: set[str] = set()
        self.keywords: set[str] = set()
        self.mutated: set[str] = set()
        self.assigned: set[str] = set()
        self.passed: list[tuple[str, str]] = []

    def stored(self, targets: list[ast.expr]) -> None:
        for target in targets:
            for part in walk(target):
                if changes_part(part):
                    self.mutated.update(reached(part))

    def visit_Assign(self, node: ast.Assign) -> None:
        self.stored(node.targets)
        self.generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self.stored([node.target])
        if isinstance(node.target, ast.Attribute):
            self.mutated.add(node.target.attr)
        self.generic_visit(node)

    def visit_Delete(self, node: ast.Delete) -> None:
        self.stored(node.targets)
        self.generic_visit(node)

    def mutating(self, decls: Container[str]) -> set[str]:
        lent = {attr for attr, callee in self.passed if not safe_callee(callee, decls)}
        return self.mutated | lent

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.used.add(node.attr)
        if isinstance(node.ctx, ast.Store):
            self.assigned.add(node.attr)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        self.keywords |= {kw.arg for kw in node.keywords if kw.arg is not None}
        if any(kw.arg is None for kw in node.keywords):
            self.used |= {"model_validate"}
        if isinstance(node.func, ast.Attribute) and node.func.attr in MUTATORS:
            self.mutated.update(reached(node.func))
        self.passed += [(a.attr, callee_of(node.func)) for a in call_args(node) if isinstance(a, ast.Attribute)]
        if copies_model(node, ()):
            pairs = update_pairs(node)
            self.updates |= {key for key, _ in pairs or []}
            self.used |= {FILL_GIVEN} if pairs is None else set()
        self.generic_visit(node)
