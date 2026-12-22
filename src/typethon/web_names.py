V = "ttw__"

INTRINSICS = {
    "match": "(request) -> int: the number of the route that answers, 0 when a page did, below 0 for 404 or 405",
    "allowed": "(request, matched) -> str: the methods the matched path takes, empty when no path matched",
    "body": "(request, form) -> bool: parses the body once; an unreadable JSON body is a validation error",
    "count": "(request) -> int: how many validation errors the request has so far",
    "errors": "(request) -> str: those errors as JSON",
    "given": "(request, k) -> bool: whether the request holds the value of parameter `k`",
    "read": "(request, k) -> T: parameter `k` as the type of the variable it is assigned to, an error when it is unfit",
    "unset": "() -> T: a value that is only dropped, never read",
    "copy": "(value) -> T: a deep copy",
    "respond": "(request, value, annotation, k, model): answers route `k` with a value the annotation describes",
    "text": "(request, text, k, model): answers route `k` with JSON text",
    "empty": "(request, k, model): answers route `k`, which returns None",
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
}
CHANGED = ("Response",)
ENTRY = "web_entry"


def w(name: str) -> str:
    assert name in INTRINSICS, name
    return f"{V}web_{name}"


def made(name: str) -> str:
    return w(name).replace(V, "$", 1)
