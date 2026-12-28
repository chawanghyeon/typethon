import ast
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from http import HTTPStatus

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    error_at,
    help_only,
    replaced,
    written_result,
)
from typethon.libraries.http import httpx_prelude, requests_prelude, uploads, urllib_prelude
from typethon.libraries.http.digest_prelude import DIGEST_SOURCE, PREPARED, REQUESTS_AUTH, STATE
from typethon.libraries.http.editions import EDITIONS, HTTPX, HTTPX2, Edition
from typethon.libraries.http.prelude import ASYNC_CORE, CORE, IMPORTS, decoding
from typethon.libraries.http.sessions_prelude import (
    COOKIE,
    COOKIE_CLASS,
    HEADER_PUT,
    HTTPX_HEADERS,
    SESSION_HEADERS,
    session_headers_class,
)
from typethon.middle.contracts import missing_result
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.expressions import dotted_name, is_none, named, string_literal
from typethon.syntax.import_forms import local_name
from typethon.syntax.imports import imports_in
from typethon.syntax.names import attributes_in
from typethon.syntax.new_nodes import called
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, walk

CODES = {
    "ok": 200,
    "found": 302,
    "server_error": 500,
    "unavailable": 503,
    "too_many": 429,
    **{status.name.lower(): status.value for status in HTTPStatus},
}
MODULES: dict[str, Mapping[str, str | int]] = {
    "httpx": httpx_prelude.NAMES,
    "httpx2": httpx_prelude.NEWER_NAMES,
    "requests": requests_prelude.NAMES,
    "requests.exceptions": requests_prelude.ERROR_NAMES,
    "requests.sessions": {"Session": requests_prelude.SESSION},
    "requests.models": {"Response": requests_prelude.RESPONSE, "PreparedRequest": PREPARED},
    "requests.auth": REQUESTS_AUTH,
    "requests.codes": CODES,
    "urllib.request": urllib_prelude.NAMES,
    "urllib.error": {"URLError": urllib_prelude.URL_ERROR, "HTTPError": urllib_prelude.HTTP_ERROR},
}
SHOWN = {
    **httpx_prelude.SHOWN,
    "requests": requests_prelude.SHOWN,
    "urllib": urllib_prelude.SHOWN,
}
SHARED = {COOKIE: "http.cookiejar.Cookie", SESSION_HEADERS: "Headers", HTTPX_HEADERS: "Headers"}
HIDDEN = ("HttpRaw", "HttpPrepared", "HttpPart", "RequestsAsk", STATE)
ISINSTANCE_ARGUMENTS = 2
BASIC, HISTORY, ADDS_TYPES = httpx_prelude.BASIC_AUTH, "history", "add_type"
HOOK = re.compile(r"(http|https|ftp|file|data|unknown|default|do|proxy)_(open|request|response|error.*)")
HOOK_ADVICE = "override `redirect_request`, or catch the `HTTPError` that `open` raises"
HTTPX_MADE = frozenset(httpx_prelude.NEWER_NAMES.values())
VERIFYING = (*HTTPX_MADE, *requests_prelude.NAMES.values())
TRUSTED = "leave `verify` out, and add the certificate to those of the system"
REDIRECT, FOLLOWED = "redirect_request", "Request | None"
MESSAGE = "email.message"
BESIDE_MESSAGE = (MESSAGE, "email.utils")
OWN_LINKS = (
    "take the parameter out: a client of typethon always opens its connections itself, and a test starts a server"
)
EVENTS = (
    "read the lines of the answer with `r.iter_lines()`: typethon reads an answer whole, "
    "so its events come after it ended"
)
CLIENT_ADVICE = {
    **dict.fromkeys(
        ("BaseTransport", "AsyncBaseTransport", "MockTransport", "HTTPTransport", "AsyncHTTPTransport"),
        OWN_LINKS,
    ),
    "Auth": "pass the headers that `auth_flow` sets as `headers=` of the request or the client, "
    "or `auth=` a pair or `{0}.DigestAuth(username, password)`",
}
ADVICE = {
    **{f"{library}.{name}": advice.format(library) for library in EDITIONS for name, advice in CLIENT_ADVICE.items()},
    **dict.fromkeys(("httpx2.EventSource", "httpx2.ServerSentEvent", "httpx2.SSEError"), EVENTS),
    "httpx2.websocket": "typethon has no WebSocket client: a program of typethon opens a WebSocket only as a server",
    "httpx2.alias_httpx": "import `httpx2` where the program imports `httpx`, and take the call out",
    "urllib.request.getproxies": 'read the proxy of the environment as `os.environ.get("https_proxy")`; '
    "`getproxies` also reads the settings of the system, which typethon does not",
}
KEPT_MODULE = "`{0}` is a module, and a module is no value: only `{0}.NAME`, what it holds, can be used"
ALIAS_FIX = help_only(
    "import the module at the top of the file and write its name where it is used, in place of the variable, "
    "parameter or function that gives the module"
)
ONE_LOGIN = "`{0}.BasicAuth` and `{0}.DigestAuth` are one class here, which `isinstance` cannot tell apart"
LOGIN_ADVICE = "keep which of the two it is in a variable of its own"
BOTH = "`httpx` and `httpx2` are two versions of one client, and a program uses one of them"
ONE_OF_THEM = help_only("import `httpx2` in both places: it has every name of `httpx` that typethon knows")


@dataclass
class Bindings:
    modules: dict[str, str] = field(default_factory=dict)
    members: dict[str, tuple[str, str]] = field(default_factory=dict)
    nodes: list[ast.stmt] = field(default_factory=list)
    used: set[str] = field(default_factory=set)


def known(module: str | None) -> bool:
    return module in MODULES


def supported(module: str, name: str) -> Fix:
    advice = ADVICE.get(f"{module}.{name}")
    return help_only(advice or f"it has {', '.join(sorted(MODULES[module]))}")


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
    inner = [alias for alias in node.names if known(f"{module}.{alias.name}")]
    if node.level or not (known(module) or inner):
        return
    bindings.nodes.append(node)
    for alias in node.names:
        if alias in inner:
            aliased(bindings, local_name(alias), f"{module}.{alias.name}")
        elif alias.name not in MODULES[module]:
            with errors.within():
                message = f"`{module}.{alias.name}` is not supported"
                raise error_at(node, Code.UNRESOLVED_IMPORT, message, supported(module, alias.name))
        else:
            bindings.members[local_name(alias)] = (module, alias.name)


def collected(tree: ast.Module, errors: Diagnostics) -> Bindings:
    bindings = Bindings()
    for node in tree.body:
        before = families_of(bindings)
        if isinstance(node, ast.Import):
            plain_import(node, bindings)
        elif isinstance(node, ast.ImportFrom):
            from_import(node, bindings, errors)
        one_edition(node, before, bindings, errors)
    return bindings


def families_of(bindings: Bindings) -> set[str]:
    modules = {*bindings.modules.values(), *(module for module, _ in bindings.members.values())}
    return {m.partition(".")[0] for m in modules}


def edition_of(families: set[str]) -> Edition:
    return HTTPX2 if HTTPX2.library in families else HTTPX


def one_edition(node: ast.stmt, before: set[str], bindings: Bindings, errors: Diagnostics) -> None:
    if set(EDITIONS) <= families_of(bindings) and not set(EDITIONS) <= before:
        with errors.within():
            raise error_at(node, Code.UNRESOLVED_IMPORT, BOTH, ONE_OF_THEM)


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


def hooks(cls: ast.ClassDef) -> Iterator[tuple[ast.stmt, str]]:
    for item in cls.body:
        targets = item.targets if isinstance(item, ast.Assign) else []
        names = [item.name] if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef) else map(dotted_name, targets)
        yield from ((item, name) for name in names if name is not None and HOOK.fullmatch(name))


def unanswered(cls: ast.ClassDef) -> list[ast.FunctionDef]:
    given = [m for m in cls.body if isinstance(m, ast.FunctionDef) and m.name == REDIRECT]
    return [m for m in given if m.returns is None or is_none(m.returns)]


def unfollowed(node: ast.FunctionDef) -> CompileError:
    edit = written_result(node, FOLLOWED) if node.returns is None else replaced(node.returns, FOLLOWED)
    message = f"`{REDIRECT}` gives the opener a `Request` to follow or `None`, and its result says so"
    fix = Fix(f"write `-> {FOLLOWED}`", Applicability.SAFE, (edit,), (("urllib.request", "Request"),))
    return missing_result(node, message, fix)


class Rewriter(Transformer):
    def __init__(self, tree: ast.Module, bindings: Bindings, errors: Diagnostics) -> None:
        self.bindings = bindings
        self.errors = errors
        families = families_of(bindings)
        self.widens = "requests" in families
        self.library = edition_of(families).library
        self.handlers = set(urllib_prelude.HANDLERS)
        self.classes = self.handlers | {s.name for s in tree.body if isinstance(s, ast.ClassDef)}

    def refuse(self, node: ast.AST, message: str, fix: Fix = ALIAS_FIX) -> ast.expr:
        self.errors.unresolved(node, message, fix)
        return placed(ast.Name("None", ast.Load()), node)

    def target(self, node: ast.expr, module: str, name: str) -> ast.expr:
        names = MODULES[module]
        if name not in names:
            return self.refuse(node, f"`{module}.{name}` is not supported", supported(module, name))
        held = names[name]
        if isinstance(held, int):
            return placed(ast.Constant(held), node)
        self.bindings.used.add(held)
        return placed(ast.Name(held, ast.Load()), node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        owner = dotted_name(node.value)
        if owner is not None and owner in self.bindings.modules:
            return self.target(node, self.bindings.modules[owner], node.attr)
        whole = dotted_name(node)
        if whole is not None and whole in self.bindings.modules:
            return self.refuse(node, KEPT_MODULE.format(whole))
        self.generic_visit(node)
        return node

    def widened(self, node: ast.expr) -> list[ast.expr]:
        names = node.elts if isinstance(node, ast.Tuple) else [node]
        held = [(dotted_name(name) or "").removeprefix("json.") for name in names]
        found = [name for n in held for name in requests_prelude.BESIDE.get(n, ()) if name not in held]
        if not self.widens or not found:
            return [node]
        return [*names, *(placed(ast.Name(name, ast.Load()), node) for name in found)]

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> ast.ExceptHandler:
        self.generic_visit(node)
        kinds = [] if node.type is None else self.widened(node.type)
        if len(kinds) > 1:
            node.type = placed(ast.Tuple(kinds, ast.Load()), kinds[0])
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        self.generic_visit(node)
        if any(named(base, self.handlers) for base in node.bases):
            self.handlers.add(node.name)
            for item, name in hooks(node):
                message = f"an opener of typethon calls only `redirect_request` of a handler, and never `{name}`"
                self.errors.unsupported(item, message, HOOK_ADVICE)
            for method in unanswered(node):
                self.errors.record(unfollowed(method))
        return node

    def gathered(self, node: ast.Call) -> ast.Call:
        made = [placed(ast.Call(a, [], []), a) if named(a, self.classes) else a for a in node.args]
        node.args = [placed(ast.List(made, ast.Load()), node)]
        return node

    def verified(self, node: ast.Call, checks: bool) -> ast.Call:
        for keyword in [k for k in node.keywords if k.arg == "verify"]:
            if string_literal(keyword.value) is not None:
                message = "typethon trusts the certificates of the system, and reads no other file of them"
                self.errors.unsupported(keyword.value, message, TRUSTED)
            elif checks:
                self.bindings.used.add(httpx_prelude.VERIFY)
                keyword.value = called(httpx_prelude.VERIFY, [keyword.value], keyword.value)
        return node

    def names_login(self, e: ast.AST, logins: tuple[str, ...]) -> bool:
        path = dotted_name(e) if isinstance(e, ast.Name | ast.Attribute) else None
        owner, _, name = (path or "").rpartition(".")
        module, held = (self.bindings.modules.get(owner), name) if owner else self.bindings.members.get(name, ("", ""))
        return module in EDITIONS and held in logins

    def visit_Call(self, node: ast.Call) -> ast.expr:
        tested = [n for part in node.args[1:] for n in walk(part)] if named(node.func, ("isinstance",)) else []
        if self.names_login(node.func, (BASIC,)):
            node.keywords.append(placed(ast.keyword("$basic", placed(ast.Constant(True), node)), node))
        elif any(self.names_login(n, (BASIC, "DigestAuth")) for n in tested):
            self.errors.unsupported(node, ONE_LOGIN.format(self.library), LOGIN_ADVICE)
        self.generic_visit(node)
        if named(node.func, (urllib_prelude.BUILD,)):
            return self.gathered(node)
        if named(node.func, VERIFYING):
            return self.verified(node, node.func.id in HTTPX_MADE)
        return self.tested(node)

    def tested(self, node: ast.Call) -> ast.expr:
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
            return self.refuse(node, KEPT_MODULE.format(node.id))
        return node


def prelude(families: set[str], used: set[str]) -> str:
    asynchronous = bool(used & set(httpx_prelude.ASYNC_NAMES))
    edition = edition_of(families)
    client = httpx_prelude.source(edition, asynchronous, httpx_prelude.VERIFY in used, ADDS_TYPES in used)
    sources = {
        **dict.fromkeys(EDITIONS, client),
        "requests": requests_prelude.requests_source(HISTORY in used),
        "urllib": urllib_prelude.urllib_source(used),
    }
    kept = [COOKIE_CLASS, HEADER_PUT, session_headers_class(SESSION_HEADERS)]
    shared = [*kept, ASYNC_CORE if asynchronous else "", decoding(), DIGEST_SOURCE]
    chosen = [sources[family] for family in sorted(families)]
    return "\n".join([IMPORTS + CORE, uploads.files_source(), *shared, *chosen])


def usable(tree: ast.Module, errors: Diagnostics) -> Bindings:
    known, bindings = len(errors.found), collected(tree, errors)
    if len(errors.found) == known:
        return bindings
    errors.settle(tree)
    return usable(tree, errors)


def reads_email(tree: ast.Module) -> bool:
    plain = [alias.name for s in tree.body if isinstance(s, ast.Import) for alias in s.names]
    given = [s.module or "" for s in tree.body if isinstance(s, ast.ImportFrom) and s.module not in BESIDE_MESSAGE]
    return any(name.partition(".")[0] == "email" for name in [*plain, *given])


def name_headers(tree: ast.Module) -> None:
    given = [s for s in tree.body if isinstance(s, ast.ImportFrom) and s.module == MESSAGE]
    aliases = [alias for s in given for alias in s.names]
    names = {local_name(alias) for alias in aliases}
    used = [n.func for n in walk(tree) if isinstance(n, ast.Call)]
    used += [base for n in walk(tree) if isinstance(n, ast.ClassDef) for base in n.bases]
    only_named = all(alias.name == "Message" for alias in aliases) and not any(named(e, names) for e in used)
    if not only_named or reads_email(tree):
        return
    for alias in aliases:
        alias.name, alias.asname = "HTTPMessage", local_name(alias)
    for statement in given:
        statement.module = "http.client"


def collect_http(tree: ast.Module, errors: Diagnostics) -> bool:
    bindings = usable(tree, errors)
    if not bindings.nodes:
        return False
    first, families = bindings.nodes[0], families_of(bindings)
    for family in sorted(families):
        errors.shown |= SHOWN[family]
    errors.shown |= SHARED | uploads.SHOWN | {httpx_prelude.VERIFY: "verify"}
    if "urllib" in families:
        name_headers(tree)
    without_imports(tree, bindings)
    uploads.read_uploads(tree)
    bindings.used |= {HISTORY, ADDS_TYPES} & (attributes_in(tree) | {i.alias.name for i in imports_in(tree)})
    Rewriter(tree, bindings, errors).visit(tree)
    errors.settle(tree)
    at = after_imports(tree.body)
    tree.body[at:at] = built(prelude(families, bindings.used), anchor_of([first]))
    return True
