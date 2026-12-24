import ast

from typethon.libraries.http import httpx_prelude, requests_prelude
from typethon.libraries.http.client import collect_http
from typethon.libraries.http.prelude import CALLS, NATIVES, WAITING
from typethon.libraries.json.forms import ANY
from typethon.middle.library import Expansion, Header, Library, Phase, Stage, Variant
from typethon.middle.types import ClassRules

HEADERS = (httpx_prelude.HEADERS, requests_prelude.HEADERS)
HANDLES = (
    *(httpx_prelude.CLIENT, httpx_prelude.ASYNC_CLIENT, httpx_prelude.RESPONSE),
    *(requests_prelude.SESSION, requests_prelude.RESPONSE, requests_prelude.URLLIB_RESPONSE),
    *HEADERS,
)
TLS, DECODE, COOKIES = "client/http_tls.h", "client/http_decode.h", "client/http_cookies.h"
CLIENT = "client/http_client.h"


def collect(tree: ast.Module, expansion: Expansion) -> None:
    if collect_http(tree, expansion.errors, expansion.executable):
        expansion.needs.add(ANY)


LIBRARY = Library(
    "http_client",
    NATIVES,
    variants={f"{name}.get": (Variant(f"{name}.get_or", 1, "default"),) for name in HEADERS},
    headers=(
        Header(TLS, link=("-ldl",), late=True),
        Header(DECODE, link=("-lz",), late=True),
        Header(COOKIES, needs=(DECODE,), late=True),
        Header(CLIENT, needs=(TLS, DECODE, COOKIES), late=True),
        Header(CALLS, needs=(CLIENT, "json/json.h"), late=True),
        Header(WAITING, needs=(CALLS,), late=True, on_loop=True),
    ),
    class_rules=dict.fromkeys(HANDLES, ClassRules(handle=True)),
    stages=(Stage(Phase.DECORATED, collect),),
    packages=("httpx", "requests", "urllib.request"),
)
