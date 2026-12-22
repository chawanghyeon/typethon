V = "ttw__"

INTRINSICS = {
    "match": "(request) -> int: the number of the route that answers, 0 when a page did, below 0 for 404 or 405",
    "scope": "(request) -> int: the number of the app, served or mounted, whose routes decided the request",
    "allowed": "(request, matched) -> str: the methods the matched path takes, empty when no path matched",
    "body": "(request, form) -> bool: parses the body once; an unreadable JSON body is a validation error",
    "count": "(request) -> int: how many validation errors the request has so far",
    "errors": "(request) -> str: those errors as JSON",
    "body_json": "(request) -> str: the body as JSON, `null` when there is none and the text when it is not JSON",
    "given": "(request, k) -> bool: whether the request holds the value of parameter `k`",
    "read": "(request, k) -> T: parameter `k` as the type of the variable it is assigned to, an error when it is unfit",
    "unset": "() -> T: a value that is only dropped, never read",
    "copy": "(value) -> T: a deep copy",
    "respond": "(request, value, annotation, k, model, lenient): answers route `k`, reshaped to `model` if `lenient`",
    "text": "(request, text, k, model, lenient): answers route `k` with JSON text",
    "empty": "(request, k, model, lenient): answers route `k`, which returns None",
    "refused": "(request) -> str: why the body is unreadable, as JSON",
    "answered": "(request) -> bool: whether the request has its answer",
    "started": "(): says the part of the lifespan before its `yield` is done",
    "send": "(request, response): answers with a response an exception handler made",
    "merge": "(request, response, k): adds the status and headers a handler set on its `Response` parameter",
    "invalid": "(request): the 422 answer of FastAPI's default handler",
    "http_response": "(request, status, detail, headers): the answer of FastAPI's default handler to an HTTPException",
    "server_error": "(request, text): starlette's 500 answer",
    "part": "(request, k) -> str: the method, path, query, host header, client host or body",
    "port": "(request) -> int: the port of the client",
    "pairs": "(request, kind) -> int: how many headers, query items, cookies or path parameters there are",
    "pair": "(request, kind, i, value) -> str: the name or the value of one of them",
    "request_json": "(request) -> T: the body read as the type of the variable it is assigned to",
    "phrase": "(status) -> str: the reason phrase of a status as JSON",
    "plain": "(json) -> str: the text of a JSON string, or any other JSON as it is",
    "size": "(json) -> int: how many items a JSON list or object holds",
    "json": "(value) -> str: a value as the JSON that JSONResponse writes",
    "dump": "(value, annotation) -> str: a value as the JSON pydantic writes for a response model",
    "date": "(seconds) -> str: the time that many seconds from now, as a cookie writes it",
    "encoded": "(content) -> bytes: the body a text or bytes makes",
    "quote_text": "(url) -> str: a url as RedirectResponse escapes it",
    "item": "(json, key) -> str: `json[key]` of a JSON list, object or string, as JSON, raising as CPython does",
    "has": "(json, key) -> bool: `key in json` of a JSON list, object or string",
    "get": "(json, key, fallback) -> str: the member `key` of a JSON object as JSON, or `fallback`",
    "key": "(json, i) -> str: the name of member `i` of a JSON object",
    "value": "(json, i) -> str: member `i` of a JSON object or list, as JSON",
    "alike": "(a, b) -> bool: whether two JSON values are equal as Python's `==` says",
    "less": "(a, b) -> bool: whether `a < b` for two JSON numbers, strings or lists",
    "truthy": "(json) -> bool: whether Python finds a JSON value true",
    "repr": "(json) -> str: a JSON value as Python prints it",
    "joined": "(a, b, name) -> str: the members of two JSON objects, as `name(**a, **b)` merges them",
    "dumps": "(json, indent, ascii, sort) -> str: a JSON value as `json.dumps` writes it, indent -1 for none",
    "native": "(value) -> JsonValue: a dict, list, str, int, float or bool as the JSON value `json.dumps` writes",
    "loads": "(text) -> str: the JSON that `json.loads` reads from text, with its error",
}
CANONICAL = {
    "Request": "WebRequest",
    "Response": "WebResponse",
    "JSONResponse": "WebResponse",
    "HTMLResponse": "WebResponse",
    "PlainTextResponse": "WebResponse",
    "RedirectResponse": "WebResponse",
    "HTTPException": "HTTPException",
    "StarletteHTTPException": "HTTPException",
    "RequestValidationError": "RequestValidationError",
    "UploadFile": "UploadFile",
    "http_exception_handler": "$http_exception_handler",
    "request_validation_exception_handler": "$request_validation_exception_handler",
    "SecurityScopes": "SecurityScopes",
    "HTTPBasicCredentials": "HTTPBasicCredentials",
    "HTTPAuthorizationCredentials": "HTTPAuthorizationCredentials",
    "OAuth2PasswordRequestForm": "OAuth2PasswordRequestForm",
    "OAuth2PasswordRequestFormStrict": "OAuth2PasswordRequestFormStrict",
}
CHANGED = ("Response",)
ENTRY = "web_entry"


def w(name: str) -> str:
    assert name in INTRINSICS, name
    return f"{V}web_{name}"


def made(name: str) -> str:
    return w(name).replace(V, "$", 1)
