import ast

from typethon.astutil import (
    called_method,
    loaded,
    method_call,
    placed,
    source_text,
    starred,
    string_literal,
    subscripted,
)
from typethon.codes import Code
from typethon.errors import Diagnostics, error_at, help_only
from typethon.exception_classes import base_initializer
from typethon.natives import made_name
from typethon.web_handlers import JsonText, intrinsic_call
from typethon.web_lower import WebProgram
from typethon.web_names import CANONICAL, CHANGED, V
from typethon.web_params import Function, Unit, keywords, leaf, rewrite_signature, signature

RESPONSE_PARAMS = {
    "Response": ("content", "status_code", "headers", "media_type", "background"),
    "JSONResponse": ("content", "status_code", "headers", "media_type", "background"),
    "HTMLResponse": ("content", "status_code", "headers", "media_type", "background"),
    "PlainTextResponse": ("content", "status_code", "headers", "media_type", "background"),
    "RedirectResponse": ("url", "status_code", "headers", "background"),
    "StreamingResponse": ("content", "status_code", "headers", "media_type", "background"),
    "FileResponse": (
        "path",
        "status_code",
        "headers",
        "media_type",
        "background",
        "filename",
        "stat_result",
        "content_disposition_type",
    ),
}
HTTP_ERRORS = ("HTTPException", "StarletteHTTPException")
SOCKET_JSON = ("receive_json", "send_json")
SOCKET_ITERS = {"iter_text": "receive_text", "iter_bytes": "receive_bytes"}
DEFAULT_STATUS = {"RedirectResponse": 307}
SCOPE_KEYS = ("root_path", "path", "method", "type", "scheme")
MEDIA = {
    "HTMLResponse": "text/html",
    "PlainTextResponse": "text/plain",
    "JSONResponse": "application/json",
    "Response": None,
    "RedirectResponse": None,
    "StreamingResponse": None,
    "FileResponse": None,
}
REQUEST = "$request"


def json_read(e: ast.expr) -> ast.Attribute | None:
    if not isinstance(e, ast.Await) or not isinstance(e.value, ast.Call):
        return None
    call = e.value
    if call.args or call.keywords or not isinstance(call.func, ast.Attribute):
        return None
    return call.func if call.func.attr == "json" else None


def method_name(e: ast.expr) -> str:
    found = method_call(e)
    return "" if found is None else found[1].attr


def socket_mode(call: ast.Call, taken: int) -> str:
    modes = [*call.args[taken:], *(k.value for k in call.keywords if k.arg == "mode")]
    text = string_literal(modes[0]) if len(modes) == 1 else None
    stray = [k for k in call.keywords if k.arg != "mode"]
    if len(call.args) < taken or stray or len(modes) > 1 or (modes and text not in ("text", "binary")):
        raise error_at(call, Code.INVALID_ARGUMENTS, '`mode` is the text "text" or "binary"')
    return text or "text"


def named_methods(body: list[ast.stmt]) -> set[str]:
    found: set[str] = set()
    for stmt in body:
        found |= {n.name for n in ast.walk(stmt) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)}
    return found


class Names(ast.NodeTransformer):
    def __init__(self, unit: Unit, routes: set[str], needs: set[str], own: set[str]) -> None:
        self.unit = unit
        self.routes = routes
        self.needs = needs
        self.current: str | None = None
        self.http_error = False
        self.http_errors: set[str] = set()
        self.own = own

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        return self.within(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.stmt:
        return self.within(node)

    def within(self, node: Function) -> Function:
        outer = self.current
        self.current = outer or node.name
        self.generic_visit(node)
        self.current = outer
        return node

    def web_leaf(self, node: ast.expr) -> str | None:
        return self.unit.imports.web_name(node)

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id.startswith(V):
            return placed(ast.Name(made_name(node.id), node.ctx), node)
        leaf = self.web_leaf(node)
        return node if leaf is None else self.canonical(node, leaf)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        status = self.unit.imports.status(node)
        if status is not None:
            return placed(ast.Constant(status), node)
        leaf = self.web_leaf(node)
        if leaf is None:
            self.generic_visit(node)
            return node
        return self.canonical(node, leaf)

    def canonical(self, node: ast.expr, leaf: str) -> ast.expr:
        if leaf not in CANONICAL:
            raise error_at(
                node, Code.UNSUPPORTED_SYNTAX, f"`{source_text(node)}` is written only as a parameter of a route"
            )
        return placed(ast.Name(CANONICAL[leaf], ast.Load()), node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        value = node.value
        if isinstance(value, ast.Attribute) and value.attr == "scope" and string_literal(node.slice) not in SCOPE_KEYS:
            keys = ", ".join(f"`{key}`" for key in SCOPE_KEYS)
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`request.scope[...]` has the keys {keys} here")
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        leaf = self.web_leaf(node.func)
        if leaf in HTTP_ERRORS:
            return self.http_exception(node)
        if leaf == "jsonable_encoder":
            return self.encoded_value(node)
        if self.http_error and base_initializer(node):
            node.args, node.keywords = self.http_arguments(node), []
            return node
        if leaf not in RESPONSE_PARAMS:
            self.generic_visit(node)
            return node
        assert leaf is not None
        return self.response_call(node, leaf)

    def encoded_value(self, node: ast.Call) -> ast.expr:
        given = dict(zip(("obj",), node.args, strict=False)) | keywords(node)
        if "obj" not in given or len(node.args) > 1 or len(given) > 1:
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                "`jsonable_encoder` takes the value alone here: its options change what is written",
            )
        value = self.visit(given["obj"])
        if isinstance(value, ast.Name | ast.Attribute | ast.Subscript):
            return intrinsic_call("copy", [value], value)
        return value

    def http_exception(self, node: ast.Call) -> ast.expr:
        return placed(ast.Call(loaded("HTTPException", node), self.http_arguments(node), []), node)

    def http_arguments(self, node: ast.Call) -> list[ast.expr]:
        names = ("status_code", "detail", "headers")
        given = dict(zip(names, node.args, strict=False)) | keywords(node)
        unknown = [name for name in given if name not in names]
        if unknown or "status_code" not in given:
            raise error_at(node, Code.INVALID_ARGUMENTS, "`HTTPException` takes `status_code`, `detail` and `headers`")
        none = placed(ast.Constant(None), node)
        detail = self.json_text(self.visit(given.get("detail", none)))
        return [self.visit(given["status_code"]), detail, self.visit(given.get("headers", none))]

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        outer = self.http_error
        based = {leaf(base) for base in node.bases}
        self.http_error = any(self.web_leaf(base) in HTTP_ERRORS for base in node.bases) or bool(
            based & self.http_errors
        )
        self.http_errors |= {node.name} if self.http_error else set()
        self.generic_visit(node)
        self.http_error = outer
        return node

    def json_text(self, e: ast.expr) -> ast.expr:
        return JsonText(None, True).text(e)

    def visit_Await(self, node: ast.Await) -> ast.expr:
        reader = json_read(node)
        if reader is not None:
            return intrinsic_call("request_json", [self.visit(reader.value)], node)
        name = method_name(node.value)
        if isinstance(node.value, ast.Call) and name in SOCKET_JSON and name not in self.own:
            return self.socket_json(node, node.value)
        self.generic_visit(node)
        return node

    def awaited_call(self, socket: ast.expr, method: str, args: list[ast.expr], at: ast.AST) -> ast.Await:
        return placed(ast.Await(called_method(socket, method, args, at)), at)

    def socket_json(self, node: ast.Await, call: ast.Call) -> ast.expr:
        assert isinstance(call.func, ast.Attribute)
        socket = self.visit(call.func.value)
        if call.func.attr == "send_json":
            return self.send_json(node, call, socket)
        binary = socket_mode(call, 0) == "binary"
        received = self.awaited_call(socket, "receive_bytes" if binary else "receive_text", [], node)
        text: ast.expr = received
        if binary:
            text = called_method(received, "decode", [], node)
        return intrinsic_call("ws_json", [text], node)

    def send_json(self, node: ast.Await, call: ast.Call, socket: ast.expr) -> ast.expr:
        if not call.args:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`send_json` takes the value to send")
        binary = socket_mode(call, 1) == "binary"
        data = self.json_text(self.visit(call.args[0]))
        if binary:
            data = encoded(data)
        return self.awaited_call(socket, "send_bytes" if binary else "send_text", [data], node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> ast.stmt:
        name = method_name(node.iter)
        if name == "iter_json":
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                "`iter_json` is not supported yet",
                help_only("loop with `while True:` and `data: T = await websocket.receive_json()`"),
            )
        self.generic_visit(node)
        call = node.iter
        if name not in SOCKET_ITERS or not isinstance(call, ast.Call) or call.args or call.keywords or node.orelse:
            return node
        socket = call.func.value if isinstance(call.func, ast.Attribute) else None
        if not isinstance(node.target, ast.Name) or not isinstance(socket, ast.Name):
            return node
        return self.receiving(node, socket, SOCKET_ITERS[name])

    def receiving(self, node: ast.AsyncFor, socket: ast.Name, method: str) -> ast.stmt:
        assert isinstance(node.target, ast.Name)
        target = placed(ast.Name(node.target.id, ast.Store()), node.target)
        received = self.awaited_call(loaded(socket.id, socket), method, [], node)
        leave = placed(ast.ExceptHandler(loaded("WebSocketDisconnect", node), None, [placed(ast.Break(), node)]), node)
        guard = placed(ast.Try([placed(ast.Assign([target], received), node)], [leave], [], []), node)
        return placed(ast.While(placed(ast.Constant(True), node), [guard, *node.body], []), node)

    def arguments(self, node: ast.Call, name: str) -> dict[str, ast.expr]:
        names = RESPONSE_PARAMS[name]
        found = dict(zip(names, node.args, strict=False))
        if len(node.args) > len(names) or starred(node.args):
            raise error_at(node, Code.INVALID_ARGUMENTS, f"`{name}` takes at most {len(names)} arguments")
        for key, value in keywords(node).items():
            if key not in names or key in found:
                raise error_at(value, Code.INVALID_ARGUMENTS, f"`{name}` has no parameter `{key}` to give here")
            found[key] = value
        if "background" in found:
            raise error_at(found["background"], Code.UNSUPPORTED_SYNTAX, "background tasks are not supported yet")
        if "stat_result" in found:
            raise error_at(found["stat_result"], Code.UNSUPPORTED_SYNTAX, "`stat_result` is read from the file itself")
        return {key: self.visit(value) for key, value in found.items()}

    def response_call(self, node: ast.Call, name: str) -> ast.expr:
        args = self.arguments(node, name)
        first = RESPONSE_PARAMS[name][0]
        if first not in args and name in ("JSONResponse", "RedirectResponse", "StreamingResponse", "FileResponse"):
            raise error_at(node, Code.INVALID_ARGUMENTS, f"`{name}` needs `{first}`")
        content = args.get(first, placed(ast.Constant(None), node))
        status = args.get("status_code", placed(ast.Constant(DEFAULT_STATUS.get(name, 200)), node))
        headers = args.get("headers", placed(ast.Constant(None), node))
        media = args.get("media_type", placed(ast.Constant(MEDIA[name]), node))
        if name == "RedirectResponse":
            target = intrinsic_call("quote_text", [content], node)
            return self.made_response([target, status, headers], "redirect_response", node)
        if name == "StreamingResponse":
            return self.streamed(content, [status, media, headers], node)
        if name == "FileResponse":
            return self.file_response(args, status, headers, node)
        if name == "JSONResponse":
            content = self.json_text(content)
        return self.made_response([encoded(content), status, media, headers], "made_response", node)

    def streamed(self, content: ast.expr, rest: list[ast.expr], node: ast.Call) -> ast.expr:
        self.needs.add("stream")
        chunk = placed(ast.Name("$chunk", ast.Store()), node)
        part = intrinsic_call("encoded", [loaded("$chunk", node)], node)
        items = placed(ast.ListComp(part, [ast.comprehension(chunk, content, [], 0)]), node)
        join = placed(ast.Attribute(placed(ast.Constant(b""), node), "join", ast.Load()), node)
        body = placed(ast.Call(join, [items], []), node)
        return self.made_response([body, *rest], "stream_response", node)

    def file_response(self, args: dict[str, ast.expr], status: ast.expr, headers: ast.expr, node: ast.Call) -> ast.expr:
        if self.current not in self.routes:
            raise error_at(
                node,
                Code.UNSUPPORTED_SYNTAX,
                "`FileResponse` reads the Range header of its request, so write it in the route function",
            )
        self.needs.add("files")
        none = placed(ast.Constant(None), node)
        kind = args.get("content_disposition_type", placed(ast.Constant("attachment"), node))
        given = [args["path"], status, args.get("media_type", none), args.get("filename", none), kind, headers]
        return self.made_response([loaded(REQUEST, node), *given], "file_response", node)

    def made_response(self, args: list[ast.expr], function: str, node: ast.Call) -> ast.expr:
        return placed(ast.Call(loaded(f"${function}", node), args, []), node)


def encoded(content: ast.expr) -> ast.expr:
    if isinstance(content, ast.Constant):
        value = content.value
        data = value.encode() if isinstance(value, str) else b"" if value is None else value
        return placed(ast.Constant(data), content)
    return intrinsic_call("encoded", [content], content)


def functions_of(node: ast.stmt) -> list[tuple[Function, bool]]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return [(node, False)]
    if isinstance(node, ast.ClassDef):
        return [(m, True) for m in node.body if isinstance(m, ast.FunctionDef | ast.AsyncFunctionDef)]
    return []


def rewrite_changed(function: Function, unit: Unit) -> None:
    for arg, _ in signature(function):
        if arg.annotation is not None and unit.imports.web_name(arg.annotation) in CHANGED:
            arg.annotation = subscripted("inout", arg.annotation)


def rewrite_program(program: WebProgram, errors: Diagnostics) -> None:
    routes = {r.func for app in program.apps for r in app.routes}
    names = Names(program.unit, routes, program.needs, named_methods(program.body))
    for node in program.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name == program.app.lifespan:
            node.args.args = []
        with errors.within():
            for function, receiver in functions_of(node):
                rewrite_signature(function, program.unit, receiver)
                program.scheduled.lower(function)
                rewrite_changed(function, program.unit)
            names.visit(node)
    program.server.files = "files" in program.needs
