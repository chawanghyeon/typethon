import ast
import http.server
import inspect
import re

from typethon.diagnostics.errors import Applicability, Fix, replaced
from typethon.libraries.filesystem.library import SOCKETS
from typethon.libraries.http.names import HTTP
from typethon.libraries.http_server.forms import CONNECTION, MODULE, lower_handlers, unpack_parameters
from typethon.libraries.mimetypes.library import LIBRARY as MIMETYPES
from typethon.middle.library import Header, Library, Phase, Picked, Refusal, Stage, Variant, internal_name
from typethon.middle.natives import Signatures, native_table
from typethon.middle.types import BOOL, BYTES, COPY_RAISES, FLOAT, INT, NONE, STR, ClassRules
from typethon.syntax.walk import walk

HEADER = "server/blocking.h"
SIGNATURES: Signatures = {
    "httpd_listen": ((STR, INT, INT), INT),
    "httpd_host": ((INT,), STR),
    "httpd_port": ((INT,), INT),
    "httpd_accept": ((INT,), INT),
    "httpd_peer_host": ((INT,), STR),
    "httpd_peer_port": ((INT,), INT),
    "httpd_patience": ((INT, FLOAT), NONE),
    "httpd_read": ((INT, INT, BOOL), BYTES),
    "httpd_write": ((INT, BYTES), NONE),
    "httpd_hang_up": ((INT,), NONE),
    "httpd_close": ((INT,), NONE),
}
HANDLES = (CONNECTION, "SocketReader", "SocketWriter", "HTTPServer")
MESSAGE = internal_name(MODULE, "HTTPMessage")
LISTING = inspect.getsource(http.server.SimpleHTTPRequestHandler.list_directory)
STYLE = re.search(r"'(<style.*?)'", LISTING)
HANDLER = http.server.BaseHTTPRequestHandler
PARSING = inspect.getsource(HANDLER.parse_request)
THREADED = "ThreadingHTTPServer"


def one_at_a_time(tree: ast.Module, stmt: ast.ImportFrom) -> Fix | None:
    if any(a.name == THREADED and a.asname for a in stmt.names):
        return None
    names = dict.fromkeys(a.name.replace(THREADED, "HTTPServer") for a in stmt.names)
    uses = [n for n in walk(tree) if isinstance(n, ast.Name) and n.id == THREADED]
    line = replaced(stmt, f"from {stmt.module} import {', '.join(names)}")
    edits = (line, *(replaced(n, "HTTPServer") for n in uses))
    return Fix("use `HTTPServer`", Applicability.UNSAFE, edits)


THREADS = Refusal("`HTTPServer` of typethon answers one request at a time", "use `HTTPServer`", one_at_a_time)

LIBRARY = Library(
    MODULE,
    sources={MODULE: "http_server/definitions.py"},
    natives=native_table(SIGNATURES, (HEADER,)),
    headers=(Header(HEADER, needs=(SOCKETS,)),),
    host={
        **HTTP.host,
        **MIMETYPES.host,
        "ERROR_PAGE": HANDLER.error_message_format,
        "LISTING_STYLE": "" if STYLE is None else STYLE[1].replace("\\n", "\n"),
        "LISTING_CUTS_QUERY": int("split('?'" in LISTING),
        "HEADS_BAD_REQUESTS": int("self.headers = {}" in PARSING),
        "SYSTEM": HANDLER.sys_version,
        "SERVER": HANDLER.server_version,
    },
    class_rules={internal_name(MODULE, name): ClassRules(handle=True, uncopied=COPY_RAISES) for name in HANDLES},
    variants={
        f"{MESSAGE}.get": (
            Variant(f"{MESSAGE}.get__text", 1, "failobj", Picked.TEXT),
            Variant(f"{MESSAGE}.get__number", 1, "failobj", Picked.TYPE, (INT,)),
        )
    },
    refused={f"{MODULE}.ThreadingHTTPServer": THREADS},
    stages=(
        Stage(Phase.NAMED, lambda tree, given: lower_handlers(tree)),
        Stage(Phase.INCLUDED, lambda tree, given: unpack_parameters(tree, given.errors)),
    ),
)
