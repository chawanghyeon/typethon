import ast

from typethon.libraries.http import httpx_prelude, requests_prelude
from typethon.libraries.http.client import collect_http
from typethon.libraries.http.prelude import CALLS, NATIVES, WAITING
from typethon.libraries.json.forms import ANY
from typethon.libraries.json.support import WRITE
from typethon.middle.library import Expansion, Header, Library, Phase, Picked, Stage, Variant
from typethon.middle.types import COPY_PARTS, COPY_RAISES, ClassRules, ClassT

HEADERS = (httpx_prelude.HEADERS, requests_prelude.HEADERS)
OPEN = (httpx_prelude.CLIENT, httpx_prelude.ASYNC_CLIENT, requests_prelude.URLLIB_RESPONSE)
READ = (httpx_prelude.RESPONSE, requests_prelude.RESPONSE, *HEADERS)
TLS, DECODE, COOKIES = "client/http_tls.h", "client/http_decode.h", "client/http_cookies.h"
CLIENT = "client/http_client.h"


def collect(tree: ast.Module, expansion: Expansion) -> None:
    if collect_http(tree, expansion.errors, expansion.executable):
        expansion.needs.add(ANY)


LIBRARY = Library(
    "http_client",
    NATIVES,
    variants={
        **{f"{name}.get": (Variant(f"{name}.get_or", 1, "default"),) for name in HEADERS},
        "$urlopen": (Variant("$urlopen_request", 0, "url", Picked.TYPE, (ClassT(requests_prelude.URLLIB_REQUEST),)),),
    },
    headers=(
        Header(TLS, link=("-ldl",), late=True),
        Header(DECODE, link=("-lz",), late=True),
        Header(COOKIES, needs=(DECODE,), late=True),
        Header(CLIENT, needs=(TLS, DECODE, COOKIES), late=True),
        Header(CALLS, needs=(CLIENT, WRITE), late=True),
        Header(WAITING, needs=(CALLS,), late=True, on_loop=True),
    ),
    class_rules={
        **dict.fromkeys(OPEN, ClassRules(handle=True, uncopied=COPY_RAISES)),
        requests_prelude.SESSION: ClassRules(handle=True, uncopied=COPY_PARTS),
        **dict.fromkeys(READ, ClassRules(handle=True)),
    },
    stages=(Stage(Phase.DECORATED, collect),),
    packages=("httpx", "requests", "urllib.request"),
)
