import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at
from typethon.libraries.pydantic.support import VALIDATION_ERROR
from typethon.libraries.pydantic.url_types import (
    BASES,
    CONSTRAINTS,
    DERIVED,
    NAMES,
    WEB_URL,
    UrlRule,
    base_of,
    derived_name,
    rule_of,
)
from typethon.middle.limits import AS_INT
from typethon.middle.natives import Native, built, native
from typethon.middle.types import BOOL, STR
from typethon.syntax.annotation_parts import is_annotated, named_base, subscripts
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.expressions import named
from typethon.syntax.imports import taken_names
from typethon.syntax.statements import insert_at
from typethon.syntax.walk import Transformer, walk

MODULES = ("pydantic", "pydantic.networks")
NATIVES = {
    "url_new": (Native((STR, STR), STR, "tt_url_new", (WEB_URL,)),),
    "url_part": (native((STR, STR, AS_INT), STR, "tt_url_part", (WEB_URL,)),),
    "url_has": (native((STR, STR, AS_INT), BOOL, "tt_url_has", (WEB_URL,)),),
}
CHECKED = """
def ttw__url_checked(spec: str, url: str) -> str:
    try:
        return ttw__native_url_new(spec, url)
    except ValueError as caught:
        raise ValidationError(str(caught))
"""
LIMITS = {"max_length": int, "default_host": str, "default_port": int, "default_path": str, "host_required": bool}
OPTIONAL = (("username", 1), ("password", 2), ("path", 5), ("query", 6), ("fragment", 7))
SHARED = (("path", 5), ("query", 6), ("fragment", 7))


def take_names(tree: ast.Module) -> bool:
    return bool(taken_names(tree, MODULES, NAMES))


def constraint_changes(call: ast.Call) -> dict[str, object]:
    if call.args:
        raise error_at(call, Code.UNSUPPORTED_SYNTAX, "`UrlConstraints` takes its settings by keyword")
    changes: dict[str, object] = {}
    for kw in call.keywords:
        try:
            value = ast.literal_eval(kw.value)
        except ValueError:
            value = ...
        schemes = (
            kw.arg == "allowed_schemes" and isinstance(value, list | tuple) and all(isinstance(v, str) for v in value)
        )
        if kw.arg == "preserve_empty_path" and value in (False, None):
            continue
        if value is None:
            continue
        if schemes:
            changes["schemes"] = tuple(value)
        elif kw.arg in LIMITS and isinstance(value, LIMITS[kw.arg]):
            changes[kw.arg] = value
        else:
            message = (
                f"`UrlConstraints({kw.arg}=...)` takes a literal of the kind pydantic expects; this is not supported"
            )
            raise error_at(kw.value, Code.UNSUPPORTED_SYNTAX, message)
    return changes


class Constrained(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        parts = subscripts(node)
        constraints = [p for p in parts[1:] if isinstance(p, ast.Call) and named(p.func, (CONSTRAINTS,))]
        first = parts[0]
        if not is_annotated(node) or not constraints or not isinstance(first, ast.Name):
            return node
        base = base_of(first.id)
        if base is None:
            return node
        with self.errors.within():
            return self.constrained(node, first, base, constraints)
        return node

    def constrained(self, node: ast.Subscript, first: ast.Name, base: str, calls: list[ast.Call]) -> ast.expr:
        rule = rule_of(first.id)
        for call in calls:
            rule = replace(rule, **constraint_changes(call))
        name = placed(ast.Name(derived_name(base, rule), ast.Load()), first)
        rest = [p for p in subscripts(node)[1:] if not any(p is c for c in calls)]
        if not rest:
            return placed(name, node)
        return placed(ast.Subscript(node.value, placed(ast.Tuple([name, *rest], ast.Load()), node), node.ctx), node)


def property_source(name: str, kind: int, spec: str, text: bool = False) -> str:
    part = f"ttw__native_url_part({spec}, self.ttw__href, {kind})"
    if text:
        return f"    @property\n    def {name}(self) -> str:\n        return {part}\n"
    return (
        f"    @property\n    def {name}(self) -> str | None:\n"
        f"        if ttw__native_url_has({spec}, self.ttw__href, {kind}):\n"
        f"            return {part}\n        return None\n"
    )


def single_source(rule: UrlRule, spec: str) -> str:
    port = f"ttw__native_url_part({spec}, self.ttw__href, 4)"
    host = property_source("host", 3, spec, rule.host_text)
    optional = "".join(property_source(n, k, spec) for n, k in OPTIONAL)
    unicode_host = (
        f"    def unicode_host(self) -> str | None:\n        if ttw__native_url_has({spec}, self.ttw__href, 3):\n"
        f"            return ttw__native_url_part({spec}, self.ttw__href, 8)\n        return None\n"
    )
    ports = (
        "    @property\n    def port(self) -> int | None:\n"
        f"        if ttw__native_url_has({spec}, self.ttw__href, 4):\n"
        f"            return int({port})\n        return None\n"
    )
    return host + ports + optional + unicode_host


def class_source(name: str, base: str, rule: UrlRule) -> str:
    spec = repr(rule.spec())
    scheme = property_source("scheme", 0, spec, True)
    shared = "".join(property_source(n, k, spec) for n, k in SHARED)
    parts = scheme + (shared if rule.multi else single_source(rule, spec))
    unicode_string = "self.ttw__href" if rule.multi else f"ttw__native_url_part({spec}, self.ttw__href, 9)"
    return (
        f"class {name}:\n    def __init__(self, url: str) -> None:\n"
        f"        self.ttw__href: str = ttw__url_checked({spec}, url)\n\n"
        f"{parts}\n"
        f"    def unicode_string(self) -> str:\n        return {unicode_string}\n\n"
        "    def encoded_string(self) -> str:\n        return self.ttw__href\n\n"
        "    def __str__(self) -> str:\n        return self.ttw__href\n\n"
        f'    def __repr__(self) -> str:\n        return "{base}(" + repr(self.ttw__href) + ")"\n\n'
        "    def __eq__(self, other: object) -> bool:\n"
        f"        return isinstance(other, {name}) and self.ttw__href == other.ttw__href\n\n"
        "    def __len__(self) -> int:\n        return len(self.ttw__href)\n"
    )


def used_names(tree: ast.Module) -> list[str]:
    names = dict.fromkeys(n.id for n in walk(tree) if isinstance(n, ast.Name))
    return [n for n in names if n in BASES or n in DERIVED]


def has_models(tree: ast.Module) -> bool:
    return any(isinstance(n, ast.ClassDef) and any(named_base(b) == "BaseModel" for b in n.bases) for n in tree.body)


def lower_urls(tree: ast.Module, errors: Diagnostics) -> None:
    if not take_names(tree):
        return
    Constrained(errors).visit(tree)
    used = used_names(tree)
    if not used or not tree.body:
        return
    made = [CHECKED]
    declared = any(isinstance(n, ast.ClassDef) and n.name == "ValidationError" for n in tree.body)
    if not has_models(tree) and not declared:
        made = [VALIDATION_ERROR, *made]
    for name in used:
        base = base_of(name)
        assert base is not None
        made.append(class_source(name, base, rule_of(name)))
    start = insert_at(tree)
    tree.body[start:start] = built("\n".join(made), anchor_of(tree.body[start:] or tree.body[-1:]))
