from typethon.codegen.headers import header
from typethon.libraries.fastapi.answers import EMITTERS
from typethon.libraries.fastapi.calls import check_of, encode
from typethon.libraries.fastapi.files import mime_function
from typethon.libraries.fastapi.handlers import HANDLER
from typethon.libraries.fastapi.main import web_main
from typethon.libraries.fastapi.natives import NATIVES
from typethon.libraries.fastapi.web_model import WebServer
from typethon.middle.library import Derived, Emitted, Library, Support, Variant
from typethon.middle.natives import PREFIX

HTTP = ("server/url.h", "server/http_request.h", "server/proxy.h", "server/http.h", "server/stream.h")
WEB = ("server/form.h", "server/web.h", "server/websocket.h", "server/webstream.h", "server/sse.h", "server/web_main.h")
SEND = "server/send.h"


def support(emitted: Emitted) -> Support:
    server = emitted.kept
    if not isinstance(server, WebServer):
        return Support()
    files = [header(SEND), mime_function()] if server.files else []
    return Support([*map(header, (*HTTP, *WEB)), *files])


LIBRARY = Library(
    "fastapi",
    natives=NATIVES,
    derived={f"web_{kind}": Derived(emit, check_of(kind), runs=True) for kind, emit in EMITTERS.items()},
    functions={f"{PREFIX}web_encode": encode},
    variants={"WebHeaders.get": (Variant("WebHeaders.get_or", 1, "default"),)},
    calls_into=(HANDLER, "FastAPI"),
    support=support,
    entry=web_main,
)
