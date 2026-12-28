import ast

from typethon.middle.natives import HIDDEN, PREFIX
from typethon.syntax.astutil import placed
from typethon.syntax.new_nodes import loaded

V = "ttw__"
SOLVED = "solved"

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
    "StreamingResponse": "WebResponse",
    "FileResponse": "WebResponse",
    "BaseHTTPMiddleware": "BaseHTTPMiddleware",
    "ASGIApp": "int",
    "RequestResponseEndpoint": "int",
    "WebSocket": "WebSocket",
    "WebSocketDisconnect": "WebSocketDisconnect",
    "WebSocketException": "WebSocketException",
    "WebSocketRequestValidationError": "WebSocketRequestValidationError",
}
CHANGED = ("Response",)
SHOWN = {f"Web{name}": name for name in ("Address", "CookieError", "Headers", "Request", "Response", "Session", "URL")}
ENTRY = "web_entry"


def w(name: str) -> str:
    return f"{HIDDEN}web_{name}"


def made(name: str) -> str:
    return f"{PREFIX}web_{name}"


def intrinsic_call(name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
    return placed(ast.Call(loaded(made(name), at), args, []), at)
