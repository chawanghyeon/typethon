import ast
from dataclasses import dataclass, replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.natives import built, made_name
from typethon.middle.web_model import WebApp
from typethon.syntax.astutil import (
    called_name,
    functions_by_name,
    is_moded,
    order_of,
    parents_in,
    placed,
    read_as,
    source_text,
    subscripted,
)
from typethon.syntax.walk import Transformer, copied, walk
from typethon.web.gzip import DEFAULT_EXCLUDED, gzip_lines
from typethon.web.names import V
from typethon.web.origin import OPTION, ORIGIN
from typethon.web.params import Function, Literals, Unit, changed_places, keywords, root_of, texts_in
from typethon.web.session import DEFAULT_AGE, SessionPlan, cookie_flags, held_session, session_lines, session_plan
from typethon.web.startup_options import ALL_METHODS, MADE, SAFELISTED, VARY, WILDCARD

CALL = f"{V}call"
REQUEST = "request"
SESSION = "SessionMiddleware"
BUILT_IN = ("CORSMiddleware", "TrustedHostMiddleware", "HTTPSRedirectMiddleware", "GZipMiddleware", SESSION)
SESSION_OPTIONS = (
    "secret_key",
    "session_cookie",
    "max_age",
    "path",
    "same_site",
    "https_only",
    "domain",
    "partitioned",
)
GZIP_OPTIONS = ("minimum_size", "compresslevel", "thread_minimum_size", "exclude_content_types")
ASKED = 'origin is not None and request.method == "OPTIONS" and "access-control-request-method" in headers'
CORS_OPTIONS = (
    "allow_origins",
    "allow_methods",
    "allow_headers",
    "allow_credentials",
    "allow_origin_regex",
    "allow_private_network",
    "expose_headers",
    "max_age",
)


@dataclass
class Entry:
    kind: str
    target: str
    options: dict[str, ast.expr]
    at: ast.AST
    relayed: bool = False
    changes: bool = False


def layer_name(index: int) -> str:
    return f"{V}layer{index}"


def request_type(changes: bool) -> str:
    return "inout[WebRequest]" if changes else "WebRequest"


def layer_head(entry: Entry, index: int) -> str:
    return f"async def {layer_name(index)}(request: {request_type(entry.changes)}) -> WebResponse:"


def entry_of(call: ast.Call, unit: Unit) -> Entry:
    if isinstance(call.func, ast.Call):
        target = call.args[0]
        assert isinstance(target, ast.Name)
        return Entry("function", target.id, {}, call)
    if len(call.args) != 1:
        raise error_at(
            call, Code.INVALID_ARGUMENTS, "`add_middleware` takes the middleware class, then options by name"
        )
    target, options = call.args[0], keywords(call)
    kind = unit.imports.web_name(target)
    if kind == "BaseHTTPMiddleware":
        return dispatched(call, options)
    if kind in BUILT_IN:
        assert kind is not None
        return Entry(kind, "", options, call)
    if isinstance(target, ast.Name) and isinstance(unit.defs.get(target.id), ast.ClassDef):
        return Entry("class", target.id, options, call)
    raise error_at(
        target,
        Code.UNSUPPORTED_SYNTAX,
        f"`{source_text(target)}` is not a middleware typethon provides: use `CORSMiddleware`, "
        "`TrustedHostMiddleware`, `HTTPSRedirectMiddleware`, a class based on `BaseHTTPMiddleware` or "
        '`@app.middleware("http")`',
    )


def dispatched(call: ast.Call, options: dict[str, ast.expr]) -> Entry:
    named = options.get("dispatch")
    if len(options) != 1 or not isinstance(named, ast.Name):
        raise error_at(
            call, Code.INVALID_ARGUMENTS, "`BaseHTTPMiddleware` is added as `BaseHTTPMiddleware, dispatch=function`"
        )
    return Entry("function", named.id, {}, call)


def entries(app: WebApp, unit: Unit) -> list[Entry]:
    found = [entry_of(call, unit) for call in reversed(app.middleware)]
    seen: set[str] = set()
    for entry in found:
        if entry.target and entry.target in seen:
            raise error_at(
                entry.at,
                Code.NAME_CONFLICT,
                f"`{entry.target}` is a middleware once: its `call_next` leads to one place",
            )
        seen.add(entry.target)
    return found


def installs(app: WebApp, unit: Unit, kind: str) -> bool:
    return any(
        not isinstance(call.func, ast.Call) and len(call.args) == 1 and unit.imports.web_name(call.args[0]) == kind
        for call in app.middleware
    )


def dispatcher(entry: Entry, unit: Unit) -> Function | None:
    node = unit.defs.get(entry.target)
    if isinstance(node, ast.ClassDef):
        node = functions_by_name(node.body).get("dispatch")
    return node if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) else None


def inside_loop(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    while node in parents:
        node = parents[node]
        if isinstance(node, ast.For | ast.AsyncFor | ast.While):
            return True
    return False


def uses_request_later(node: Function) -> bool:
    names = [a.arg for a in node.args.args][-2:]
    if len(names) != 2:
        return False
    request, call_next = names
    parents = parents_in(node)
    calls = [n for n in walk(node) if isinstance(n, ast.Call) and called_name(n) == call_next]
    first = min((order_of(c) for c in calls), default=None)
    looped = any(inside_loop(c, parents) for c in calls)
    for n in read_as(walk(node), request):
        parent = parents.get(n)
        if isinstance(parent, ast.Call) and parent in calls:
            continue
        reads = isinstance(parent, ast.Attribute) and parent.value is n
        if looped or not reads or first is None or not order_of(n) < first:
            return True
    return False


def streams_live(app: WebApp, unit: Unit, request_state: bool) -> bool:
    if not app.middleware or not request_state:
        return True
    try:
        found = entries(app, unit)
    except CompileError:
        return False
    nodes = [dispatcher(e, unit) for e in found if e.kind in ("function", "class")]
    return not any(node is not None and uses_request_later(node) for node in nodes)


def replaced_by_layers(app: WebApp, unit: Unit) -> set[str]:
    return {e.target for e in entries(app, unit) if e.kind == "function"}


class Forwarding(Transformer):
    def __init__(self, request: str, call_next: str, following: str) -> None:
        self.request = request
        self.call_next = call_next
        self.following = made_name(following)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if not (isinstance(node.func, ast.Name) and node.func.id == self.call_next):
            self.generic_visit(node)
            return node
        first = node.args[0] if node.args else None
        if len(node.args) != 1 or node.keywords or not isinstance(first, ast.Name) or first.id != self.request:
            raise error_at(
                node,
                Code.INVALID_ARGUMENTS,
                f"`{self.call_next}` is called as `await {self.call_next}({self.request})`, "
                "with the request the function took",
            )
        node.func = placed(ast.Name(self.following, ast.Load()), node.func)
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id == self.call_next:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{node.id}` is only called, as `await {node.id}(request)`")
        return node


def lifted(node: Function, following: str, name: str, receiver: bool, changes: bool) -> Function:
    a = node.args
    count = 3 if receiver else 2
    if not isinstance(node, ast.AsyncFunctionDef):
        raise error_at(node, Code.INVALID_ASYNC, f"`{node.name}` is a middleware, so it is `async def`")
    if len(a.args) != count or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults:
        raise error_at(
            node, Code.INVALID_ARGUMENTS, f"`{node.name}` takes the request and `call_next`, and nothing else"
        )
    request, call_next = a.args[count - 2].arg, a.args[count - 1].arg
    Forwarding(request, call_next, following).visit(node)
    a.args = a.args[: count - 1]
    given = a.args[-1]
    if changes and given.annotation is not None and not is_moded(given.annotation):
        given.annotation = subscripted("inout", given.annotation)
    node.name = name
    node.decorator_list = []
    node.returns = placed(ast.Name("WebResponse", ast.Load()), node)
    return node


def function_layer(entry: Entry, index: int, following: str, unit: Unit, anchor: ast.AST) -> list[ast.stmt]:
    node = unit.defs.get(entry.target)
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        raise error_at(entry.at, Code.UNRESOLVED_REFERENCE, f"`{entry.target}` is not a function of the program")
    name = made_name(layer_name(index))
    layer: list[ast.stmt] = [lifted(copied(node), following, name, False, entry.changes)]
    return layer


def changes_self(n: ast.AST) -> bool:
    return any(isinstance(e, ast.Attribute | ast.Subscript) and root_of(e) == "self" for e in changed_places(n))


def keeps_state(method: Function) -> ast.AST | None:
    return next((n for n in walk(method) if changes_self(n)), None)


def not_dispatching(node: ast.ClassDef) -> CompileError:
    pure = any(isinstance(m, ast.AsyncFunctionDef) and m.name == "__call__" for m in node.body)
    what = "a pure ASGI middleware (`__call__(self, scope, receive, send)`)" if pure else "not a `BaseHTTPMiddleware`"
    return error_at(
        node,
        Code.INVALID_CLASS_DEFINITION,
        f"`{node.name}` is {what}, and typethon runs only classes based on `BaseHTTPMiddleware`",
        help_only("write `async def dispatch(self, request, call_next)` in a `BaseHTTPMiddleware` class"),
    )


def class_layer(entry: Entry, index: int, following: str, unit: Unit, anchor: ast.AST) -> list[ast.stmt]:
    node = unit.defs[entry.target]
    assert isinstance(node, ast.ClassDef)
    if not any(unit.imports.web_name(b) == "BaseHTTPMiddleware" for b in node.bases):
        raise not_dispatching(node)
    methods = [m for m in node.body if isinstance(m, ast.FunctionDef | ast.AsyncFunctionDef)]
    for method in methods:
        found = None if method.name == "__init__" else keeps_state(method)
        if found is not None:
            raise error_at(
                found,
                Code.UNSUPPORTED_SYNTAX,
                "a middleware class is made again for each request, so it keeps nothing in `self`",
                help_only("keep state in a module value"),
            )
    dispatch = next((m for m in methods if m.name == "dispatch"), None)
    if dispatch is None:
        raise error_at(
            node, Code.INVALID_CLASS_DEFINITION, f"`{node.name}` defines `dispatch(self, request, call_next)`"
        )
    lifted(dispatch, following, "dispatch", True, entry.changes)
    arguments = "".join(f", {name}=None" for name in entry.options)
    text = (
        f"{layer_head(entry, index)}\n"
        f"    {V}m: {node.name} = {node.name}(0{arguments})\n"
        f"    return await {V}m.dispatch(request)\n"
    )
    layer = built(text, anchor)
    for keyword in (n for n in walk(layer[0]) if isinstance(n, ast.keyword)):
        keyword.value = copied(entry.options[str(keyword.arg)])
    return layer


def held_options(entry: Entry) -> str | None:
    made = entry.options.get(MADE)
    return made.id if isinstance(made, ast.Name) else None


def literal_option(entry: Entry, name: str, literals: Literals, default: object) -> object:
    given = entry.options.get(name)
    return default if given is None else literals.value(given)


def text_list(entry: Entry, name: str, literals: Literals, default: list[str]) -> list[str]:
    texts = texts_in(literal_option(entry, name, literals, default))
    if texts is None:
        raise error_at(entry.options[name], Code.INVALID_ARGUMENT_TYPE, f"`{name}` is a list of texts")
    return texts


def flag_option(entry: Entry, name: str, literals: Literals, default: bool) -> bool:
    value = literal_option(entry, name, literals, default)
    if not isinstance(value, bool):
        raise error_at(entry.options[name], Code.INVALID_ARGUMENT_TYPE, f"`{name}` is `True` or `False`")
    return value


@dataclass
class Cors:
    origins: list[str]
    methods: list[str]
    headers: list[str]
    credentials: bool
    private: bool
    expose: list[str]
    max_age: int
    pattern: str | None = None

    @property
    def all_origins(self) -> bool:
        return "*" in self.origins

    @property
    def explicit(self) -> bool:
        return not self.all_origins or self.credentials

    @property
    def listed(self) -> list[str]:
        return sorted({*SAFELISTED, *self.headers})


def cors_plan(entry: Entry, unit: Unit) -> Cors:
    literals = Literals(unit)
    for name, value in entry.options.items():
        if name not in CORS_OPTIONS:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{name}=...` is not supported in `CORSMiddleware` yet")
    methods = text_list(entry, "allow_methods", literals, ["GET"])
    age = literal_option(entry, "max_age", literals, 600)
    if isinstance(age, bool) or not isinstance(age, int):
        raise error_at(entry.options["max_age"], Code.INVALID_ARGUMENT_TYPE, "`max_age` is a whole number")
    return Cors(
        text_list(entry, "allow_origins", literals, []),
        list(ALL_METHODS) if "*" in methods else methods,
        text_list(entry, "allow_headers", literals, []),
        flag_option(entry, "allow_credentials", literals, False),
        flag_option(entry, "allow_private_network", literals, False),
        text_list(entry, "expose_headers", literals, []),
        age,
        origin_pattern(entry),
    )


def origin_pattern(entry: Entry) -> str | None:
    regex = entry.options.get(OPTION)
    if regex is None:
        return None
    if not (isinstance(regex, ast.Name) and regex.id.startswith(f"${ORIGIN}")):
        raise error_at(regex, Code.INVALID_ARGUMENT_TYPE, f"`{OPTION}` is a text written out")
    return f"{V}{regex.id[1:]}"


def contains(name: str, items: list[str]) -> str:
    return f"{name} in {items!r}" if items else "False"


def allowed_origin(c: Cors, name: str) -> str:
    listed = contains(name, c.origins)
    return listed if c.pattern is None else f"{c.pattern}({name}) or {listed}"


def setting(target: str, name: str, value: str) -> str:
    return f"{target}[{name!r}] = {value}"


def preflight_pairs(c: Cors) -> list[tuple[str, str]]:
    pairs = [("vary", VARY), *([] if c.explicit else [("access-control-allow-origin", "*")])]
    pairs += [("access-control-allow-methods", ", ".join(c.methods)), ("access-control-max-age", str(c.max_age))]
    pairs += [] if "*" in c.headers else [("access-control-allow-headers", ", ".join(c.listed))]
    return [*pairs, *([("access-control-allow-credentials", "true")] if c.credentials else [])]


def simple_pairs(c: Cors) -> list[tuple[str, str]]:
    pairs = [("access-control-allow-origin", "*")] if c.all_origins else []
    pairs += [("access-control-allow-credentials", "true")] if c.credentials else []
    return [*pairs, *([("access-control-expose-headers", ", ".join(c.expose))] if c.expose else [])]


def origin_lines(c: Cors) -> list[str]:
    if not c.explicit:
        return []
    allowed = "True" if c.all_origins else allowed_origin(c, "asked")
    return [
        f"if {allowed}:",
        f"    {setting('answer', 'access-control-allow-origin', 'asked')}",
        "else:",
        "    failures.append('origin')",
    ]


def header_lines(c: Cors) -> list[str]:
    lines = ['wanted = headers.get("access-control-request-headers")', "if wanted is not None:"]
    if "*" in c.headers:
        return [*lines, f"    {setting('answer', 'access-control-allow-headers', 'wanted')}"]
    known = contains("item.lower().strip()", [h.lower() for h in c.listed])
    return [
        *lines,
        '    for item in wanted.split(","):',
        f"        if not ({known}):",
        "            failures.append('headers')",
        "            break",
    ]


def preflight_lines(c: Cors) -> list[str]:
    lines = ["answer = WebHeaders()", *(setting("answer", n, repr(v)) for n, v in preflight_pairs(c))]
    lines += [
        'asked = headers["origin"]',
        'method = headers["access-control-request-method"]',
        "failures: list[str] = []",
    ]
    lines += [*origin_lines(c), f"if not ({contains('method', c.methods)}):", "    failures.append('method')"]
    lines += header_lines(c)
    lines += ['if headers.get("access-control-request-private-network") is not None:']
    private = setting("    answer", "access-control-allow-private-network", "'true'")
    lines += [private if c.private else "    failures.append('private-network')"]
    lines += ["text = 'OK'", "status = 200", "if len(failures) > 0:"]
    lines += ["    text = 'Disallowed CORS ' + ', '.join(failures)", "    status = 400"]
    lines += ['made = ttw__made_response(text.encode(), status, "text/plain", None)', "for i in range(len(answer)):"]
    return [*lines, "    made.headers.append(answer.names[i], answer.values[i])", "return made"]


def simple_lines(c: Cors) -> list[str]:
    allowed = "True" if c.all_origins and c.credentials else "False" if c.all_origins else allowed_origin(c, "given")
    lines = ['given = origin if origin is not None else ""', "allowed = False", "if origin is not None:"]
    lines += [f"    {setting('response.headers', n, repr(v))}" for n, v in simple_pairs(c)]
    lines += [f"    allowed = {allowed}", "if allowed:"]
    lines += [f"    {setting('response.headers', 'access-control-allow-origin', 'given')}"]
    return [
        *lines,
        'vary = response.headers.getlist("vary")',
        'vary.append("Origin")',
        'response.headers["vary"] = ", ".join(vary)',
    ]


def indented(lines: list[str], depth: int) -> list[str]:
    return ["    " * depth + line for line in lines]


def held_cors_lines(entry: Entry, following: str, held: str) -> list[str]:
    pattern = origin_pattern(entry)
    matched = "False" if pattern is None else f"{pattern}(origin) if origin is not None else False"
    return [
        f"    matched: bool = {matched}",
        f"    if {ASKED}:",
        f"        return {V}cors_preflight({held}, headers, matched)",
        f"    response = await {following}(request)",
        f"    {V}cors_simple({held}, response, origin, matched)",
        "    return response",
    ]


def cors_lines(c: Cors, following: str) -> list[str]:
    lines = [f"    if {ASKED}:", *indented(preflight_lines(c), 2)]
    lines += [f"    response = await {following}(request)", *indented(simple_lines(c), 1)]
    return [*lines, "    return response"]


def cors_layer(entry: Entry, index: int, following: str, unit: Unit, anchor: ast.AST) -> list[ast.stmt]:
    held = held_options(entry)
    lines = [layer_head(entry, index), "    headers = request.headers", '    origin = headers.get("origin")']
    lines += cors_lines(cors_plan(entry, unit), following) if held is None else held_cors_lines(entry, following, held)
    return built("\n".join(lines) + "\n", anchor)


def trusted_plan(entry: Entry, unit: Unit) -> tuple[list[str], bool]:
    literals = Literals(unit)
    for name, value in entry.options.items():
        if name not in ("allowed_hosts", "www_redirect"):
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{name}=...` is not supported in `TrustedHostMiddleware`")
    hosts = text_list(entry, "allowed_hosts", literals, ["*"])
    for pattern in hosts:
        if "*" in pattern[1:] or (pattern.startswith("*") and pattern != "*" and not pattern.startswith("*.")):
            raise error_at(entry.at, Code.INVALID_ARGUMENTS, WILDCARD)
    return [p.lower() for p in hosts], flag_option(entry, "www_redirect", literals, True)


def trusted_verdict(entry: Entry, unit: Unit, request: str) -> str | None:
    held = held_options(entry)
    if held is not None:
        return f"0 if {held}.anyone else {V}host_verdict({request}, {held}.hosts, {held}.redirect)"
    hosts, redirect = trusted_plan(entry, unit)
    return None if "*" in hosts else f"{V}host_verdict({request}, {hosts!r}, {redirect})"


def secure_verdict(entry: Entry, unit: Unit, request: str) -> str | None:
    for value in entry.options.values():
        raise error_at(value, Code.UNSUPPORTED_SYNTAX, "`HTTPSRedirectMiddleware` takes no options")
    return f"{V}secure_verdict({request})"


VERDICTS = {"TrustedHostMiddleware": trusted_verdict, "HTTPSRedirectMiddleware": secure_verdict}


def host_layer(entry: Entry, index: int, following: str, unit: Unit, anchor: ast.AST) -> list[ast.stmt]:
    verdict = VERDICTS[entry.kind](entry, unit, REQUEST)
    lines = [layer_head(entry, index), f"    verdict = {verdict}", "    if verdict == 0:"]
    lines += [f"        return await {following}({REQUEST})", f"    return {V}host_answer({REQUEST}, verdict)"]
    if verdict is None:
        lines = [layer_head(entry, index), f"    return await {following}({REQUEST})"]
    return built("\n".join(lines) + "\n", anchor)


def socket_verdicts(app: WebApp, unit: Unit, request: str) -> list[str]:
    found = [VERDICTS[e.kind](e, unit, request) for e in entries(app, unit) if e.kind in VERDICTS]
    return [verdict for verdict in found if verdict is not None]


def not_text(entry: Entry, name: str) -> CompileError:
    return error_at(entry.options[name], Code.INVALID_ARGUMENT_TYPE, f"`{name}` is a text")


def text_option(entry: Entry, name: str, literals: Literals, default: str | None) -> str | None:
    value = literal_option(entry, name, literals, default)
    if value is None or isinstance(value, str):
        return value
    raise not_text(entry, name)


def whole_option(entry: Entry, name: str, literals: Literals, default: int | None) -> int | None:
    value = literal_option(entry, name, literals, default)
    if value is None or (isinstance(value, int) and not isinstance(value, bool)):
        return value
    raise error_at(entry.options[name], Code.INVALID_ARGUMENT_TYPE, f"`{name}` is a whole number")


def known_options(entry: Entry, allowed: tuple[str, ...], kind: str) -> None:
    for name, value in entry.options.items():
        if name not in allowed:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{name}=...` is not supported in `{kind}`")


def required_text(entry: Entry, name: str, literals: Literals, default: str) -> str:
    value = text_option(entry, name, literals, default)
    if value is None:
        raise not_text(entry, name)
    return value


def session_options(entry: Entry, unit: Unit) -> SessionPlan:
    known_options(entry, SESSION_OPTIONS, "SessionMiddleware")
    if "secret_key" not in entry.options:
        raise error_at(entry.at, Code.INVALID_ARGUMENTS, "`SessionMiddleware` needs `secret_key`")
    literals = Literals(unit)
    cookie = required_text(entry, "session_cookie", literals, "session")
    path = required_text(entry, "path", literals, "/")
    same_site = required_text(entry, "same_site", literals, "lax")
    flags = cookie_flags(
        same_site,
        flag_option(entry, "https_only", literals, False),
        text_option(entry, "domain", literals, None),
        flag_option(entry, "partitioned", literals, False),
    )
    secret = f"{V}session_key({required_text(entry, 'secret_key', literals, '')!r})"
    return session_plan(secret, cookie, whole_option(entry, "max_age", literals, DEFAULT_AGE), path, flags)


def session_layer(entry: Entry, index: int, following: str, unit: Unit, anchor: ast.AST) -> list[ast.stmt]:
    held = held_options(entry)
    plan = session_options(entry, unit) if held is None else held_session(held)
    return built("\n".join(session_lines(layer_head(entry, index), following, plan)) + "\n", anchor)


def gzip_options(entry: Entry, unit: Unit) -> tuple[str, str, str]:
    known_options(entry, GZIP_OPTIONS, "GZipMiddleware")
    literals = Literals(unit)
    minimum = whole_option(entry, "minimum_size", literals, 500)
    level = whole_option(entry, "compresslevel", literals, 9)
    whole_option(entry, "thread_minimum_size", literals, 131072)
    if minimum is None or level is None or not -1 <= level <= 9:
        message = "`minimum_size` is a whole number and `compresslevel` is a whole number from -1 to 9"
        raise error_at(entry.at, Code.INVALID_ARGUMENTS, message)
    given = text_list(entry, "exclude_content_types", literals, DEFAULT_EXCLUDED)
    return str(minimum), str(level), repr([text.partition(";")[0].strip().lower() for text in given])


def gzip_layer(entry: Entry, index: int, following: str, unit: Unit, anchor: ast.AST) -> list[ast.stmt]:
    held = held_options(entry)
    given = gzip_options(entry, unit) if held is None else (f"{held}.minimum", f"{held}.level", f"{held}.excluded")
    return built("\n".join(gzip_lines(layer_head(entry, index), following, given, entry.relayed)) + "\n", anchor)


LAYERS = {
    "function": function_layer,
    "class": class_layer,
    "CORSMiddleware": cors_layer,
    "TrustedHostMiddleware": host_layer,
    "HTTPSRedirectMiddleware": host_layer,
    "GZipMiddleware": gzip_layer,
    "SessionMiddleware": session_layer,
}


def call_name(app: int) -> str:
    return CALL if app == 0 else f"{V}a{app}call"


def changes_request(app: WebApp, unit: Unit) -> bool:
    return installs(app, unit, SESSION)


def changes_mounted(apps: list[WebApp], unit: Unit) -> bool:
    return any(changes_request(app, unit) for app in apps[1:])


def changing(found: list[Entry], inside: bool) -> list[Entry]:
    kinds = [entry.kind for entry in found]
    return [replace(entry, changes=inside or SESSION in kinds[i:]) for i, entry in enumerate(found)]


def layer_statements(found: list[Entry], unit: Unit, anchor: ast.AST, first: int, call: str) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for i, entry in enumerate(found):
        following = layer_name(first + i + 1) if i + 1 < len(found) else call
        relayed = any(inner.kind in ("function", "class") for inner in found[i + 1 :])
        out += LAYERS[entry.kind](replace(entry, relayed=relayed), first + i, following, unit, anchor)
    return out


def stacked_layers(apps: list[WebApp], unit: Unit, anchor: ast.AST) -> tuple[list[ast.stmt], set[str], dict[int, int]]:
    out: list[ast.stmt] = []
    replaced: set[str] = set()
    firsts: dict[int, int] = {}
    classes: dict[str, WebApp] = {}
    first = 0
    mounted = changes_mounted(apps, unit)
    for app in (a for a in apps if a.middleware):
        found = changing(entries(app, unit), mounted and app.index == 0)
        for entry in (e for e in found if e.kind == "class"):
            if classes.setdefault(entry.target, app) is not app:
                raise error_at(
                    entry.at,
                    Code.NAME_CONFLICT,
                    f"`{entry.target}` is a middleware of two apps: its `call_next` leads to one place",
                )
        firsts[app.index] = first
        out += layer_statements(found, unit, anchor, first, call_name(app.index))
        replaced |= replaced_by_layers(app, unit)
        first += len(found)
    return out, replaced, firsts
