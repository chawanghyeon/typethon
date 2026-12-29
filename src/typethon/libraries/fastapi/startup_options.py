import ast
from dataclasses import dataclass

from typethon.libraries.fastapi.gzip import DEFAULT_EXCLUDED
from typethon.libraries.fastapi.params import Literals, Unit, keywords
from typethon.libraries.fastapi.session import DEFAULT_AGE, EXPIRED
from typethon.middle.natives import built
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.names import stored_attributes
from typethon.syntax.new_nodes import loaded
from typethon.syntax.walk import walk

MADE = "$made"
KEPT = "allow_origin_regex"
ALL_METHODS = ("DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT", "QUERY")
SAFELISTED = ("Accept", "Accept-Language", "Content-Language", "Content-Type")
VARY = "Origin, Access-Control-Request-Method, Access-Control-Request-Headers, Access-Control-Request-Private-Network"
WILDCARD = "Domain wildcard patterns must be like '*.example.com'."

CORS_CLASS = f"""
class WebCors:
    def __init__(
        self,
        allow_origins: list[str],
        allow_methods: list[str],
        allow_headers: list[str],
        allow_credentials: bool,
        allow_private_network: bool,
        expose_headers: list[str],
        max_age: int,
    ) -> None:
        listed = {list(SAFELISTED)!r}
        for name in allow_headers:
            if name not in listed:
                listed.append(name)
        listed.sort()
        methods = [method for method in allow_methods]
        if "*" in methods:
            methods = {list(ALL_METHODS)!r}
        self.origins: list[str] = [origin for origin in allow_origins]
        self.all_origins: bool = "*" in allow_origins
        self.explicit: bool = "*" not in allow_origins or allow_credentials
        self.method_text: str = ", ".join(methods)
        self.methods: list[str] = methods
        self.all_headers: bool = "*" in allow_headers
        self.header_text: str = ", ".join(listed)
        self.known: list[str] = [name.lower() for name in listed]
        self.credentials: bool = allow_credentials
        self.private: bool = allow_private_network
        self.exposed: str = ", ".join(expose_headers)
        self.age: str = str(max_age)
"""

CORS_FUNCTIONS = f"""

def ttw__cors_preflight(cors: WebCors, headers: WebHeaders, matched: bool) -> WebResponse:
    answer = WebHeaders()
    answer["vary"] = {VARY!r}
    if not cors.explicit:
        answer["access-control-allow-origin"] = "*"
    answer["access-control-allow-methods"] = cors.method_text
    answer["access-control-max-age"] = cors.age
    if not cors.all_headers:
        answer["access-control-allow-headers"] = cors.header_text
    if cors.credentials:
        answer["access-control-allow-credentials"] = "true"
    asked = headers["origin"]
    failures: list[str] = []
    if cors.all_origins or matched or asked in cors.origins:
        if cors.explicit:
            answer["access-control-allow-origin"] = asked
    else:
        failures.append("origin")
    if headers["access-control-request-method"] not in cors.methods:
        failures.append("method")
    wanted = headers.get("access-control-request-headers")
    if wanted is not None:
        if cors.all_headers:
            answer["access-control-allow-headers"] = wanted
        elif any(item.lower().strip() not in cors.known for item in wanted.split(",")):
            failures.append("headers")
    if headers.get("access-control-request-private-network") is not None:
        if cors.private:
            answer["access-control-allow-private-network"] = "true"
        else:
            failures.append("private-network")
    text = "OK" if len(failures) == 0 else "Disallowed CORS " + ", ".join(failures)
    made = ttw__made_response(text.encode(), 200 if len(failures) == 0 else 400, "text/plain", None)
    for i in range(len(answer)):
        made.headers.append(answer.ttw__names[i], answer.ttw__values[i])
    return made


def ttw__cors_simple(cors: WebCors, response: inout[WebResponse], origin: str | None, matched: bool) -> None:
    if origin is not None:
        if cors.all_origins:
            response.headers["access-control-allow-origin"] = "*"
        if cors.credentials:
            response.headers["access-control-allow-credentials"] = "true"
        if cors.exposed != "":
            response.headers["access-control-expose-headers"] = cors.exposed
        allowed = cors.credentials if cors.all_origins else matched or origin in cors.origins
        if allowed:
            response.headers["access-control-allow-origin"] = origin
    vary = response.headers.getlist("vary")
    vary.append("Origin")
    response.headers["vary"] = ", ".join(vary)
"""

HOSTS_CLASS = f"""
class WebHosts:
    def __init__(self, allowed_hosts: list[str], www_redirect: bool) -> None:
        for pattern in allowed_hosts:
            assert "*" not in pattern[1:], {WILDCARD!r}
            assert pattern == "*" or not pattern.startswith("*") or pattern.startswith("*."), {WILDCARD!r}
        self.anyone: bool = "*" in allowed_hosts
        self.hosts: list[str] = [pattern.lower() for pattern in allowed_hosts]
        self.redirect: bool = www_redirect
"""

SESSIONS_CLASS = f"""
class WebSessions:
    def __init__(
        self,
        secret_key: str,
        session_cookie: str,
        max_age: int | None,
        path: str,
        same_site: str,
        https_only: bool,
        domain: str | None,
        partitioned: bool,
    ) -> None:
        flags = f"httponly; samesite={{same_site}}"
        if https_only:
            flags += "; secure"
        if domain is not None:
            flags += f"; domain={{domain}}"
        if partitioned:
            flags += "; partitioned"
        age = "" if max_age is None else f"Max-Age={{max_age}}; "
        self.key: bytes = ttw__session_key(secret_key)
        self.cookie: str = session_cookie
        self.limited: bool = max_age is not None
        self.age: int = 0 if max_age is None else max_age
        self.prefix: str = f"{{session_cookie}}="
        self.suffix: str = f"; path={{path}}; {{age}}{{flags}}"
        self.cleared: str = f"{{session_cookie}}=null; path={{path}}; {EXPIRED}; {{flags}}"
"""

ZIPPING_CLASS = """
class WebZipping:
    def __init__(
        self, minimum_size: int, compresslevel: int, thread_minimum_size: int, exclude_content_types: list[str]
    ) -> None:
        if compresslevel < -1 or compresslevel > 9:
            raise ValueError("Invalid initialization option")
        self.minimum: int = minimum_size
        self.level: int = compresslevel
        self.excluded: list[str] = [kind.partition(";")[0].strip().lower() for kind in exclude_content_types]
"""


@dataclass(frozen=True)
class Options:
    holder: str
    source: str
    defaults: dict[str, object]
    required: str = ""


OPTIONS = {
    "CORSMiddleware": Options(
        "WebCors",
        CORS_CLASS + CORS_FUNCTIONS,
        {
            "allow_origins": [],
            "allow_methods": ["GET"],
            "allow_headers": [],
            "allow_credentials": False,
            "allow_private_network": False,
            "expose_headers": [],
            "max_age": 600,
        },
    ),
    "TrustedHostMiddleware": Options("WebHosts", HOSTS_CLASS, {"allowed_hosts": ["*"], "www_redirect": True}),
    "SessionMiddleware": Options(
        "WebSessions",
        SESSIONS_CLASS,
        {
            "secret_key": None,
            "session_cookie": "session",
            "max_age": DEFAULT_AGE,
            "path": "/",
            "same_site": "lax",
            "https_only": False,
            "domain": None,
            "partitioned": False,
        },
        "secret_key",
    ),
    "GZipMiddleware": Options(
        "WebZipping",
        ZIPPING_CLASS,
        {
            "minimum_size": 500,
            "compresslevel": 9,
            "thread_minimum_size": 131072,
            "exclude_content_types": DEFAULT_EXCLUDED,
        },
    ),
}
HOLDERS = {options.holder: options.source for options in OPTIONS.values()}


def is_path(e: ast.expr) -> bool:
    return isinstance(e, ast.Name) or (isinstance(e, ast.Attribute) and is_path(e.value))


def changed_later(tree: ast.Module) -> set[str]:
    functions = [n for n in walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
    fields = {a.attr for f in functions if f.name != "__init__" for a in stored_attributes(f)}
    return fields | {name for f in functions for n in walk(f) if isinstance(n, ast.Global) for name in n.names}


class StartupOptions:
    def __init__(self, unit: Unit, literals: Literals, needs: set[str]) -> None:
        self.unit = unit
        self.needs = needs
        self.literals = literals
        self.changing: set[str] = set()
        self.names: dict[str, str] = {}
        self.statements: list[ast.stmt] = []

    def taken(self) -> list[ast.stmt]:
        found, self.statements = self.statements, []
        return found

    def value(self, text: str, shown: str, at: ast.AST) -> ast.Assign:
        name = f"WEB_OPTIONS{len(self.names)}"
        self.names[name] = shown
        [made] = built(f"{name} = {text}", at)
        assert isinstance(made, ast.Assign)
        self.statements.append(made)
        return made

    def settled(self, call: ast.Call) -> ast.Call:
        given = keywords(call)
        if len(call.args) != 1 or all(self.literals.known(e) for name, e in given.items() if name != KEPT):
            return call
        kind = self.unit.imports.web_name(call.args[0])
        if kind in OPTIONS:
            return self.held(call, given, str(kind), OPTIONS[str(kind)])
        if isinstance(self.unit.defined(call.args[0]), ast.ClassDef):
            return self.recall(call, [placed(ast.keyword(k, self.argument(e)), e) for k, e in given.items()])
        return call

    def recall(self, call: ast.Call, options: list[ast.keyword]) -> ast.Call:
        return placed(ast.Call(call.func, call.args, options), call)

    def argument(self, e: ast.expr) -> ast.expr:
        if self.literals.known(e) or (is_path(e) and not self.changes(e)):
            return e
        made = self.value("None", source_text(e), e)
        made.value = e
        return self.read(made, e)

    def changes(self, e: ast.expr) -> bool:
        if isinstance(e, ast.Attribute):
            return e.attr in self.changing or self.changes(e.value)
        return isinstance(e, ast.Name) and e.id in self.changing

    def read(self, made: ast.Assign, at: ast.AST) -> ast.expr:
        [target] = made.targets
        assert isinstance(target, ast.Name)
        return loaded(target.id, at)

    def held(self, call: ast.Call, given: dict[str, ast.expr], kind: str, options: Options) -> ast.Call:
        apart = [placed(ast.keyword(KEPT, given.pop(KEPT)), call)] if KEPT in given and kind == "CORSMiddleware" else []
        if any(name not in options.defaults for name in given) or (options.required and options.required not in given):
            return call
        order = [*given, *(name for name in options.defaults if name not in given)]
        text = ", ".join(f"{name}={self.constant(given, name, options)}" for name in order)
        self.needs.add(options.holder)
        self.names[options.holder] = kind
        made = self.value(f"{options.holder}({text})", kind, call)
        assert isinstance(made.value, ast.Call)
        for keyword in made.value.keywords:
            written = given.get(str(keyword.arg))
            if written is not None and not self.literals.known(written):
                keyword.value = written
        return self.recall(call, [placed(ast.keyword(MADE, self.read(made, call)), call), *apart])

    def constant(self, given: dict[str, ast.expr], name: str, options: Options) -> str:
        if name not in given:
            return repr(options.defaults[name])
        return repr(self.literals.value(given[name])) if self.literals.known(given[name]) else "None"
