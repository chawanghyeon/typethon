import ast
from collections.abc import Callable
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.fastapi.params import Literals, Unit, keywords
from typethon.libraries.fastapi.web_model import SecurityScheme
from typethon.middle.natives import built
from typethon.syntax.astutil import placed
from typethon.syntax.calls import starred
from typethon.syntax.expressions import named
from typethon.syntax.statements import after_imports, assigned_call, assigned_target, bare_constant, replaced_in
from typethon.syntax.walk import Transformer, copied, walk

ALIASES = {
    "ttsec_Request": "fastapi.Request",
    "ttsec_HTTPException": "fastapi.HTTPException",
    "ttsec_StarletteHTTPException": "starlette.exceptions.HTTPException",
    "ttsec_Form": "fastapi.Form",
    "ttsec_Annotated": "typing.Annotated",
}
WEB_ROOTS = ("fastapi", "starlette")
OVERRIDE = "ttsec_override"
OVERRIDDEN = "make_not_authenticated_error"
SCHEME_VARIABLE = "ttsec_scheme{}"
EXCEPTIONS = ("HTTPException", "StarletteHTTPException")


@dataclass(frozen=True)
class Signature:
    names: tuple[str, ...]
    positional: int
    required: tuple[str, ...]


OAUTH2 = ("scheme_name", "scopes", "description", "auto_error")
SIGNATURES = {
    "OAuth2PasswordBearer": Signature(("tokenUrl", *OAUTH2, "refreshUrl"), 6, ("tokenUrl",)),
    "OAuth2AuthorizationCodeBearer": Signature(
        ("authorizationUrl", "tokenUrl", "refreshUrl", *OAUTH2), 7, ("authorizationUrl", "tokenUrl")
    ),
    "HTTPBase": Signature(("scheme", "scheme_name", "description", "auto_error"), 0, ("scheme",)),
    "OpenIdConnect": Signature(
        ("openIdConnectUrl", "scheme_name", "description", "auto_error"), 0, ("openIdConnectUrl",)
    ),
    "HTTPBasic": Signature(("scheme_name", "realm", "description", "auto_error"), 0, ()),
    "HTTPBearer": Signature(("bearerFormat", "scheme_name", "description", "auto_error"), 0, ()),
    "HTTPDigest": Signature(("scheme_name", "description", "auto_error"), 0, ()),
    **{
        f"APIKey{place}": Signature(("name", "scheme_name", "description", "auto_error"), 0, ("name",))
        for place in ("Header", "Query", "Cookie")
    },
}
PLACES = {"APIKeyHeader": "header", "APIKeyQuery": "query", "APIKeyCookie": "cookie"}
STARLETTE_KINDS = (*PLACES, "OpenIdConnect")
REQUIRED_TEXT = ("tokenUrl", "authorizationUrl", "name", "scheme", "openIdConnectUrl")

CLASSES = {
    "HTTPBasicCredentials": """
class HTTPBasicCredentials:
    def __init__(self, username: str, password: str) -> None:
        self.username: str = username
        self.password: str = password
""",
    "HTTPAuthorizationCredentials": """
class HTTPAuthorizationCredentials:
    def __init__(self, scheme: str, credentials: str) -> None:
        self.scheme: str = scheme
        self.credentials: str = credentials
""",
    "SecurityScopes": """
class SecurityScopes:
    def __init__(self, scope_str: str) -> None:
        self.scope_str: str = scope_str
        self.scopes: list[str] = scope_str.split()
""",
    "OAuth2PasswordRequestForm": """
class OAuth2PasswordRequestForm:
    def __init__(
        self,
        *,
        grant_type: ttsec_Annotated[str | None, ttsec_Form(pattern="^password$")] = None,
        username: ttsec_Annotated[str, ttsec_Form()],
        password: ttsec_Annotated[str, ttsec_Form(json_schema_extra={"format": "password"})],
        scope: ttsec_Annotated[str, ttsec_Form()] = "",
        client_id: ttsec_Annotated[str | None, ttsec_Form()] = None,
        client_secret: ttsec_Annotated[str | None, ttsec_Form(json_schema_extra={"format": "password"})] = None,
    ) -> None:
        self.grant_type: str | None = grant_type
        self.username: str = username
        self.password: str = password
        self.scopes: list[str] = scope.split()
        self.client_id: str | None = client_id
        self.client_secret: str | None = client_secret
""",
    "OAuth2PasswordRequestFormStrict": """
class OAuth2PasswordRequestFormStrict:
    def __init__(
        self,
        grant_type: ttsec_Annotated[str, ttsec_Form(pattern="^password$")],
        username: ttsec_Annotated[str, ttsec_Form()],
        password: ttsec_Annotated[str, ttsec_Form()],
        scope: ttsec_Annotated[str, ttsec_Form()] = "",
        client_id: ttsec_Annotated[str | None, ttsec_Form()] = None,
        client_secret: ttsec_Annotated[str | None, ttsec_Form()] = None,
    ) -> None:
        self.grant_type: str = grant_type
        self.username: str = username
        self.password: str = password
        self.scopes: list[str] = scope.split()
        self.client_id: str | None = client_id
        self.client_secret: str | None = client_secret
""",
}
RESULTS = {
    "HTTPBase": "HTTPAuthorizationCredentials",
    "HTTPBasic": "HTTPBasicCredentials",
    "HTTPBearer": "HTTPAuthorizationCredentials",
    "HTTPDigest": "HTTPAuthorizationCredentials",
}
AUTHORIZATION = (
    '    authorization = ttw__sec_header(request, "authorization")\n    parts = authorization.partition(" ")\n'
)


@dataclass(frozen=True)
class Subclass:
    kind: str
    name: str
    override: ast.expr | None


@dataclass(frozen=True)
class Scheme:
    kind: str
    variable: str
    options: dict[str, object]
    named: str | None = None
    override: ast.expr | None = None

    @property
    def title(self) -> str:
        return str(self.options.get("scheme_name") or self.named or self.kind)

    @property
    def refuses(self) -> bool:
        return self.options.get("auto_error", True) is True

    @property
    def result(self) -> str:
        return RESULTS.get(self.kind, "str")

    @property
    def returns(self) -> str:
        return self.result if self.refuses else f"{self.result} | None"


def bound(call: ast.Call, signature: Signature, kind: str) -> dict[str, ast.expr]:
    if len(call.args) > signature.positional or starred(call.args):
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{kind}` takes {signature.positional} arguments by position")
    given = dict(zip(signature.names, call.args, strict=False))
    for key, value in keywords(call).items():
        if key not in signature.names:
            raise error_at(value, Code.UNSUPPORTED_SYNTAX, f"`{kind}({key}=...)` is not supported")
        if key in given:
            raise error_at(value, Code.INVALID_ARGUMENTS, f"`{kind}` is given `{key}` twice")
        given[key] = value
    missing = [name for name in signature.required if name not in given]
    if missing:
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{kind}` needs `{missing[0]}`")
    return given


def checked(key: str, expr: ast.expr, value: object) -> object:
    texts = isinstance(value, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in value.items())
    fits = {
        "auto_error": isinstance(value, bool),
        "scopes": texts,
    }.get(key, isinstance(value, str) or (value is None and key not in REQUIRED_TEXT))
    if not fits:
        words = {"auto_error": "`True` or `False`", "scopes": "a dict of texts written out"}
        raise error_at(expr, Code.INVALID_ARGUMENT_TYPE, f"`{key}` is {words.get(key, 'a literal text')}")
    return value


def scheme_named(e: ast.expr, unit: Unit, subs: dict[str, Subclass]) -> Subclass | None:
    if named(e, subs):
        return subs[e.id]
    kind = unit.imports.web_name(e)
    return Subclass(kind, kind, None) if kind is not None and kind in SIGNATURES else None


def scheme_in(node: ast.stmt, unit: Unit, subs: dict[str, Subclass]) -> Scheme | None:
    call = assigned_call(node)
    if call is None:
        return None
    assert isinstance(node, ast.Assign | ast.AnnAssign)
    target = assigned_target(node)
    found = scheme_named(call.func, unit, subs)
    if found is None or not isinstance(target, ast.Name):
        return None
    literals = Literals(unit)
    given = bound(call, SIGNATURES[found.kind], found.name)
    options = {k: checked(k, e, literals.value(e)) for k, e in given.items()}
    return Scheme(found.kind, target.id, options, found.name, found.override)


def oauth2_flow(scheme: Scheme) -> dict[str, object]:
    options = scheme.options
    flow: dict[str, object] = {"refreshUrl": options.get("refreshUrl"), "scopes": options.get("scopes") or {}}
    if scheme.kind == "OAuth2AuthorizationCodeBearer":
        flow |= {"authorizationUrl": options["authorizationUrl"]}
    return {"tokenUrl": options["tokenUrl"], **flow}


def oauth2_definition(scheme: Scheme) -> dict[str, object]:
    flow = "password" if scheme.kind == "OAuth2PasswordBearer" else "authorizationCode"
    return {"type": "oauth2", "flows": {flow: oauth2_flow(scheme)}}


def http_definition(scheme: Scheme) -> dict[str, object]:
    word = {"HTTPBasic": "basic", "HTTPBearer": "bearer", "HTTPDigest": "digest"}.get(scheme.kind)
    word = word or str(scheme.options["scheme"])
    return {"type": "http", "scheme": word, "bearerFormat": scheme.options.get("bearerFormat")}


def connect_definition(scheme: Scheme) -> dict[str, object]:
    return {"type": "openIdConnect", "openIdConnectUrl": scheme.options["openIdConnectUrl"]}


def key_definition(scheme: Scheme) -> dict[str, object]:
    return {"type": "apiKey", "in": PLACES[scheme.kind], "name": scheme.options["name"]}


DEFINITIONS: dict[str, Callable[[Scheme], dict[str, object]]] = {
    "OAuth2PasswordBearer": oauth2_definition,
    "OAuth2AuthorizationCodeBearer": oauth2_definition,
    "HTTPBase": http_definition,
    "HTTPBasic": http_definition,
    "HTTPBearer": http_definition,
    "HTTPDigest": http_definition,
    "OpenIdConnect": connect_definition,
    **dict.fromkeys(PLACES, key_definition),
}


def security_scheme(scheme: Scheme) -> SecurityScheme:
    definition = DEFINITIONS[scheme.kind](scheme)
    return SecurityScheme(scheme.title, {**definition, "description": scheme.options.get("description")})


def challenge(scheme: Scheme) -> str:
    realm = scheme.options.get("realm")
    if scheme.kind == "HTTPBasic":
        return f'Basic realm="{realm}"' if realm else "Basic"
    if scheme.kind == "HTTPBase":
        return str(scheme.options["scheme"]).title()
    return {"HTTPDigest": "Digest", **dict.fromkeys(PLACES, "APIKey")}.get(scheme.kind, "Bearer")


def failure(scheme: Scheme) -> str:
    if scheme.override is not None:
        return f"{OVERRIDE}()"
    headers = f'{{"WWW-Authenticate": {challenge(scheme)!r}}}'
    raised = "ttsec_StarletteHTTPException" if scheme.kind in STARLETTE_KINDS else "ttsec_HTTPException"
    return f'{raised}(status_code=401, detail="Not authenticated", headers={headers})'


def refusal(scheme: Scheme) -> str:
    return f"raise {failure(scheme)}" if scheme.refuses else "return None"


def bearer_body(scheme: Scheme) -> str:
    test = 'authorization == "" or parts[0].lower() != "bearer"'
    return f"    if {test}:\n        {refusal(scheme)}\n    return parts[2].strip()\n"


def credentials_body(scheme: Scheme) -> str:
    word = "digest" if scheme.kind == "HTTPDigest" else "bearer"
    test = 'authorization == "" or parts[0] == "" or credentials == ""'
    test += "" if scheme.kind == "HTTPBase" else f" or parts[0].lower() != {word!r}"
    return (
        f"    credentials = parts[2].strip()\n    if {test}:\n        {refusal(scheme)}\n"
        "    return HTTPAuthorizationCredentials(parts[0], credentials)\n"
    )


def basic_body(scheme: Scheme) -> str:
    return (
        f'    if authorization == "" or parts[0].lower() != "basic":\n        {refusal(scheme)}\n'
        '    data = ""\n    try:\n'
        '        raw = ttw__native_b64_decode(parts[2].strip(), b"+/", False)\n'
        '        data = raw.decode("ascii")\n'
        f"    except ValueError:\n        raise {failure(scheme)}\n"
        f'    pair = data.partition(":")\n    if pair[1] == "":\n        raise {failure(scheme)}\n'
        "    return HTTPBasicCredentials(pair[0], pair[2])\n"
    )


def connect_body(scheme: Scheme) -> str:
    return f'    if authorization == "":\n        {refusal(scheme)}\n    return authorization\n'


def key_body(scheme: Scheme) -> str:
    name = str(scheme.options["name"])
    read = {
        "APIKeyHeader": f"ttw__sec_header(request, {name.lower()!r})",
        "APIKeyQuery": f"ttw__sec_pair(request, 1, {name!r})",
        "APIKeyCookie": f"ttw__sec_pair(request, 2, {name!r})",
    }[scheme.kind]
    return f'    key = {read}\n    if key == "":\n        {refusal(scheme)}\n    return key\n'


BODIES = {
    "OAuth2PasswordBearer": bearer_body,
    "OAuth2AuthorizationCodeBearer": bearer_body,
    "HTTPBase": credentials_body,
    "HTTPBasic": basic_body,
    "OpenIdConnect": connect_body,
    "HTTPBearer": credentials_body,
    "HTTPDigest": credentials_body,
    **dict.fromkeys(PLACES, key_body),
}


def source(scheme: Scheme) -> str:
    head = f"def {scheme.variable}(request: ttsec_Request) -> {scheme.returns}:\n"
    return head + ("" if scheme.kind in PLACES else AUTHORIZATION) + BODIES[scheme.kind](scheme)


def wanted_classes(unit: Unit) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for alias, qualified in unit.imports.names.items():
        name = qualified.rsplit(".", 1)[-1]
        if qualified.split(".")[0] in WEB_ROOTS and name in CLASSES and name not in unit.defs:
            found.setdefault(name, []).append(alias)
    return found


def declare_classes(body: list[ast.stmt], unit: Unit) -> None:
    for name, aliases in wanted_classes(unit).items():
        start = after_imports(body)
        [node] = built(CLASSES[name], body[start] if start < len(body) else body[-1])
        assert isinstance(node, ast.ClassDef)
        node.name = name
        for alias in {name, *aliases}:
            unit.defs[alias] = node
        body.insert(start, node)


class Hoisting(Transformer):
    def __init__(self, unit: Unit, subs: dict[str, Subclass], own: ast.Call | None) -> None:
        self.unit = unit
        self.subs = subs
        self.own = own
        self.made: list[ast.stmt] = []

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if node is self.own or scheme_named(node.func, self.unit, self.subs) is None:
            self.generic_visit(node)
            return node
        variable = SCHEME_VARIABLE.format(len(self.subs) + len(self.unit.schemes) + len(self.made))
        target = placed(ast.Name(variable, ast.Store()), node)
        self.made.append(placed(ast.Assign(targets=[target], value=node, type_comment=None), node))
        return placed(ast.Name(variable, ast.Load()), node)


def hoisted(node: ast.stmt, unit: Unit, subs: dict[str, Subclass]) -> list[ast.stmt]:
    hoisting = Hoisting(unit, subs, assigned_call(node))
    if isinstance(node, ast.Assign):
        node.value = hoisting.visit(node.value)
    elif isinstance(node, ast.AnnAssign) and node.value is not None:
        node.value = hoisting.visit(node.value)
    else:
        hoisting.generic_visit(node)
    return hoisting.made


class Overriding(Transformer):
    def __init__(self, written: ast.expr) -> None:
        self.written = written

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if isinstance(node.func, ast.Name) and node.func.id == OVERRIDE:
            return copied(self.written)
        self.generic_visit(node)
        return node


def refused_subclass(at: ast.AST, why: str) -> CompileError:
    return error_at(
        at,
        Code.UNSUPPORTED_SYNTAX,
        f"a subclass of a security scheme {why}",
        help_only(f"write only `def {OVERRIDDEN}(self) -> HTTPException: return HTTPException(...)`"),
    )


def written_override(node: ast.ClassDef, unit: Unit) -> ast.expr | None:
    found: ast.expr | None = None
    for item in node.body:
        if bare_constant(item) or isinstance(item, ast.Pass):
            continue
        if not isinstance(item, ast.FunctionDef) or item.name != OVERRIDDEN or found is not None:
            raise refused_subclass(item, f"may only define `{OVERRIDDEN}`")
        found = override_value(item, unit)
    return found


def override_value(node: ast.FunctionDef, unit: Unit) -> ast.expr:
    steps = [n for n in node.body if not bare_constant(n)]
    names = [a.arg for a in node.args.args]
    plain = len(names) == 1 and not (node.decorator_list or node.args.kwonlyargs or node.args.vararg)
    value = steps[0].value if len(steps) == 1 and isinstance(steps[0], ast.Return) else None
    if not plain or not isinstance(value, ast.Call) or unit.imports.web_name(value.func) not in EXCEPTIONS:
        raise refused_subclass(node, f"returns, from `{OVERRIDDEN}(self)`, one `HTTPException(...)` it writes out")
    if any(isinstance(n, ast.Name) and n.id == names[0] for n in walk(value)):
        raise refused_subclass(node, f"does not read `{names[0]}` in the `HTTPException` it returns")
    return value


def declares_subclass(node: ast.stmt, unit: Unit, subs: dict[str, Subclass]) -> bool:
    if not isinstance(node, ast.ClassDef):
        return False
    parents = [p for b in node.bases if (p := scheme_named(b, unit, subs)) is not None]
    if not parents:
        return False
    if len(node.bases) != 1 or node.keywords or node.decorator_list:
        raise refused_subclass(node, "takes no other base, keyword or decorator")
    subs[node.name] = Subclass(parents[0].kind, node.name, written_override(node, unit) or parents[0].override)
    unit.defs.pop(node.name, None)
    return True


def declared(node: ast.stmt, unit: Unit, subs: dict[str, Subclass]) -> ast.stmt:
    scheme = scheme_in(node, unit, subs)
    if scheme is None:
        return node
    [function] = built(source(scheme), node)
    assert isinstance(function, ast.FunctionDef)
    if scheme.override is not None:
        function.body = replaced_in(function.body, Overriding(scheme.override))
    unit.schemes[scheme.variable] = security_scheme(scheme)
    unit.defs[scheme.variable] = function
    if scheme.kind in RESULTS:
        unit.imports.names.setdefault(scheme.result, f"fastapi.security.{scheme.result}")
    return function


def declare_security(tree: ast.Module, unit: Unit) -> None:
    unit.imports.names.update(ALIASES)
    subs: dict[str, Subclass] = {}
    body: list[ast.stmt] = []
    for node in tree.body:
        if declares_subclass(node, unit, subs):
            continue
        body += [declared(made, unit, subs) for made in [*hoisted(node, unit, subs), node]]
    declare_classes(body, unit)
    tree.body = body
