import ast
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, Fix, error_at, help_only
from typethon.libraries.http.httpx_prelude import ASYNC_NAMES, CLASS_NAMES, SUPPORTED
from typethon.libraries.http.httpx_prelude import NAMES as HTTPX_NAMES
from typethon.libraries.http.httpx_prelude import source as httpx_source
from typethon.libraries.http.prelude import ASYNC_CORE, CORE, IMPORTS, decoding
from typethon.libraries.http.requests_prelude import (
    BESIDE,
    EXCEPTION_NAMES,
    REQUESTS_CLASSES,
    REQUESTS_NAMES,
    SHOWN,
    URLLIB_CLASSES,
    URLLIB_REQUEST,
    URLLIB_SHOWN,
    requests_source,
    urllib_source,
)
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.expressions import dotted_name, named
from typethon.syntax.import_forms import defined_names, local_name
from typethon.syntax.names import plain_names
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer

MODULES: dict[str, dict[str, str]] = {
    "httpx": HTTPX_NAMES,
    "requests": REQUESTS_NAMES,
    "requests.exceptions": EXCEPTION_NAMES,
    "urllib.request": {"urlopen": "$urlopen", "Request": URLLIB_REQUEST},
    "urllib.error": {"URLError": "URLError", "HTTPError": "HTTPError"},
}
FAMILIES = {
    "httpx": "httpx",
    "requests": "requests",
    "requests.exceptions": "requests",
    "urllib.request": "urllib",
    "urllib.error": "urllib",
}
CLASSES = {
    "httpx": (*CLASS_NAMES, "HttpRaw", "HttpPrepared"),
    "requests": (*REQUESTS_CLASSES, "HttpRaw", "HttpPrepared"),
    "urllib": (*URLLIB_CLASSES, "HttpRaw", "HttpPrepared"),
}
SUPPORTED_NAMES = {
    "httpx": SUPPORTED,
    "requests": ", ".join(sorted(REQUESTS_NAMES)),
    "requests.exceptions": ", ".join(sorted(EXCEPTION_NAMES)),
    "urllib.request": "Request, urlopen",
    "urllib.error": "URLError, HTTPError",
}
ONLY_ONE = (
    "a program uses one of `httpx`, `requests` and `urllib.request`, because they share the names of their errors"
)
ISINSTANCE_ARGUMENTS = 2
ALIAS_FIX = help_only("write `import httpx` and use `httpx.NAME`, or `from httpx import NAME`")


@dataclass
class Bindings:
    modules: dict[str, str] = field(default_factory=dict)
    members: dict[str, tuple[str, str]] = field(default_factory=dict)
    nodes: list[ast.stmt] = field(default_factory=list)
    used: set[str] = field(default_factory=set)


def known(module: str | None) -> bool:
    return module in MODULES


def aliased(bindings: Bindings, local: str, module: str) -> None:
    bindings.modules[local] = module
    for sub in MODULES:
        if sub.startswith(module + "."):
            bindings.modules[local + sub[len(module) :]] = sub


def plain_import(node: ast.Import, bindings: Bindings) -> None:
    for alias in node.names:
        if known(alias.name):
            bindings.nodes.append(node)
            aliased(bindings, alias.asname or alias.name, alias.name)


def from_import(node: ast.ImportFrom, bindings: Bindings, errors: Diagnostics) -> None:
    module = node.module or ""
    if node.level or not known(module):
        return
    bindings.nodes.append(node)
    for alias in node.names:
        if alias.name not in MODULES[module]:
            with errors.within():
                message = f"`{module}.{alias.name}` is not supported"
                raise error_at(node, Code.UNRESOLVED_IMPORT, message, help_only(f"it has {SUPPORTED_NAMES[module]}"))
        else:
            bindings.members[local_name(alias)] = (module, alias.name)


def collected(tree: ast.Module, errors: Diagnostics) -> Bindings:
    bindings = Bindings()
    for node in tree.body:
        if isinstance(node, ast.Import):
            plain_import(node, bindings)
        elif isinstance(node, ast.ImportFrom):
            from_import(node, bindings, errors)
    return bindings


def families_of(bindings: Bindings) -> set[str]:
    modules = {*bindings.modules.values(), *(module for module, _ in bindings.members.values())}
    return {FAMILIES[m] for m in modules}


def without_imports(tree: ast.Module, bindings: Bindings) -> None:
    kept: list[ast.stmt] = []
    for node in tree.body:
        if node in bindings.nodes and isinstance(node, ast.Import):
            node.names = [a for a in node.names if not known(a.name)]
            if node.names:
                kept.append(node)
        elif node not in bindings.nodes:
            kept.append(node)
    tree.body = kept


class Rewriter(Transformer):
    def __init__(self, bindings: Bindings, errors: Diagnostics) -> None:
        self.bindings = bindings
        self.errors = errors
        self.family = "".join(families_of(bindings))

    def refuse(self, node: ast.AST, message: str, fix: Fix = ALIAS_FIX) -> ast.expr:
        self.errors.unresolved(node, message, fix)
        return placed(ast.Name("None", ast.Load()), node)

    def target(self, node: ast.expr, module: str, name: str) -> ast.expr:
        names = MODULES[module]
        if name not in names:
            return self.refuse(
                node, f"`{module}.{name}` is not supported", help_only(f"it has {SUPPORTED_NAMES[module]}")
            )
        self.bindings.used.add(names[name])
        return placed(ast.Name(names[name], ast.Load()), node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        owner = dotted_name(node.value)
        if owner is not None and owner in self.bindings.modules:
            return self.target(node, self.bindings.modules[owner], node.attr)
        whole = dotted_name(node)
        if whole is not None and whole in self.bindings.modules:
            return self.refuse(node, f"`{whole}` is a module; name what it holds")
        self.generic_visit(node)
        return node

    def widened(self, node: ast.expr) -> list[ast.expr]:
        names = node.elts if isinstance(node, ast.Tuple) else [node]
        held = plain_names(names)
        found = [name for n in held for name in BESIDE.get(n, ()) if name not in held]
        if self.family != "requests" or not found:
            return [node]
        return [*names, *(placed(ast.Name(name, ast.Load()), node) for name in found)]

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.ExceptHandler:
        self.generic_visit(node)
        kinds = [] if node.type is None else self.widened(node.type)
        if len(kinds) > 1:
            node.type = placed(ast.Tuple(kinds, ast.Load()), kinds[0])
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if not named(node.func, ("isinstance",)) or len(node.args) != ISINSTANCE_ARGUMENTS:
            return node
        value, kind = node.args
        kinds = self.widened(kind)
        if len(kinds) == 1 or not isinstance(value, ast.Name):
            return node
        tests: list[ast.expr] = [placed(ast.Call(node.func, [value, k], []), node) for k in kinds]
        return placed(ast.BoolOp(ast.Or(), tests), node)

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id in self.bindings.members and isinstance(node.ctx, ast.Load):
            module, name = self.bindings.members[node.id]
            return self.target(node, module, name)
        if node.id in self.bindings.modules and isinstance(node.ctx, ast.Load):
            return self.refuse(node, f"`{node.id}` is a module; name what it holds, `{node.id}.NAME`")
        return node


def check_names(tree: ast.Module, errors: Diagnostics, family: str, node: ast.AST) -> None:
    for name in sorted(defined_names(tree) & set(CLASSES[family])):
        with errors.within():
            message = f"`{name}` is a name that the {family} module gives this program"
            raise error_at(node, Code.NAME_CONFLICT, message, help_only("choose another name"))


def prelude(family: str, asynchronous: bool) -> str:
    sources = {"httpx": httpx_source(asynchronous), "requests": requests_source(), "urllib": urllib_source()}
    shared = "" if family == "urllib" else decoding()
    return IMPORTS + CORE + (ASYNC_CORE if asynchronous else "") + shared + sources[family]


def usable(tree: ast.Module, errors: Diagnostics, executable: bool) -> Bindings:
    known, bindings = len(errors.found), collected(tree, errors)
    first = bindings.nodes[0] if bindings.nodes else tree
    families = families_of(bindings)
    if bindings.nodes and not executable:
        message = "an HTTP client is not available in an extension module"
        errors.record(error_at(first, Code.UNRESOLVED_IMPORT, message))
    if len(families) > 1:
        errors.record(error_at(first, Code.UNRESOLVED_IMPORT, ONLY_ONE))
    for family in families if len(families) == 1 else ():
        check_names(tree, errors, family, first)
    if len(errors.found) == known:
        return bindings
    errors.settle(tree)
    return usable(tree, errors, executable)


def collect_http(tree: ast.Module, errors: Diagnostics, executable: bool) -> bool:
    bindings = usable(tree, errors, executable)
    if not bindings.nodes:
        return False
    first = bindings.nodes[0]
    (family,) = families_of(bindings)
    if family == "requests":
        errors.shown |= {made: f"requests.{name}" for made, name in SHOWN.items()}
    if family == "urllib":
        errors.shown |= URLLIB_SHOWN
    without_imports(tree, bindings)
    Rewriter(bindings, errors).visit(tree)
    errors.settle(tree)
    at = after_imports(tree.body)
    tree.body[at:at] = built(prelude(family, bool(bindings.used & set(ASYNC_NAMES))), anchor_of([first]))
    return True
