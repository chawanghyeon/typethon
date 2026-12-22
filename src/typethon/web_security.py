import ast
from collections.abc import Callable
from dataclasses import dataclass

from typethon.astutil import after_imports, assigned_call, assigned_target, starred
from typethon.codes import Code
from typethon.errors import error_at
from typethon.natives import built
from typethon.web_model import SecurityScheme
from typethon.web_params import Literals, Unit, keywords

ALIASES = {
    "ttsec_Request": "fastapi.Request",
    "ttsec_HTTPException": "fastapi.HTTPException",
    "ttsec_Form": "fastapi.Form",
    "ttsec_Annotated": "typing.Annotated",
}
WEB_ROOTS = ("fastapi", "starlette")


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
REQUIRED_TEXT = ("tokenUrl", "authorizationUrl", "name", "scheme", "openIdConnectUrl")

CLASSES = {
    "HTTPBasicCredentials": """
class HTTPBasicCredentials:
    def __init__(self, username: str, password: str) -> None:
        self.username = username
        self.password = password
""",
    "HTTPAuthorizationCredentials": """
class HTTPAuthorizationCredentials:
    def __init__(self, scheme: str, credentials: str) -> None:
        self.scheme = scheme
        self.credentials = credentials
""",
    "SecurityScopes": """
class SecurityScopes:
    def __init__(self, scope_str: str) -> None:
        self.scope_str = scope_str
        self.scopes = scope_str.split()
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
        self.grant_type = grant_type
        self.username = username
        self.password = password
        self.scopes = scope.split()
        self.client_id = client_id
        self.client_secret = client_secret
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
        self.grant_type = grant_type
        self.username = username
        self.password = password
        self.scopes = scope.split()
        self.client_id = client_id
        self.client_secret = client_secret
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
class Scheme:
    kind: str
    variable: str
    options: dict[str, object]

    @property
    def title(self) -> str:
        return str(self.options.get("scheme_name") or self.kind)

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


def scheme_in(node: ast.stmt, unit: Unit) -> Scheme | None:
    call = assigned_call(node)
    if call is None:
        return None
    assert isinstance(node, ast.Assign | ast.AnnAssign)
    target = assigned_target(node)
    kind = unit.imports.web_name(call.func)
    if kind is None or not isinstance(target, ast.Name) or kind not in SIGNATURES:
        return None
    literals = Literals(unit)
    given = bound(call, SIGNATURES[kind], kind)
    return Scheme(kind, target.id, {k: checked(k, e, literals.value(e)) for k, e in given.items()})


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
    headers = f'{{"WWW-Authenticate": {challenge(scheme)!r}}}'
    return f'ttsec_HTTPException(status_code=401, detail="Not authenticated", headers={headers})'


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


def declare_security(tree: ast.Module, unit: Unit) -> None:
    unit.imports.names.update(ALIASES)
    body: list[ast.stmt] = []
    for node in tree.body:
        scheme = scheme_in(node, unit)
        if scheme is None:
            body.append(node)
            continue
        [function] = built(source(scheme), node)
        assert isinstance(function, ast.FunctionDef)
        unit.schemes[scheme.variable] = security_scheme(scheme)
        unit.defs[scheme.variable] = function
        if scheme.kind in RESULTS:
            unit.imports.names.setdefault(scheme.result, f"fastapi.security.{scheme.result}")
        body.append(function)
    declare_classes(body, unit)
    tree.body = body
