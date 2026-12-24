import ast

from typethon.codegen.headers import header
from typethon.libraries.http import httpx_prelude, requests_prelude
from typethon.libraries.http.client import collect_http
from typethon.libraries.http.prelude import NATIVES
from typethon.libraries.json.forms import ANY
from typethon.middle.library import Emitted, Expansion, Library, Phase, Stage, Support, Variant
from typethon.middle.types import ClassRules

PREFIX = "tt_net_"
NET = (
    "client/http_tls.h",
    "client/http_decode.h",
    "client/http_cookies.h",
    "client/http_client.h",
    "client/http_calls.h",
)
NET_ASYNC = "client/http_async.h"
HEADERS = (httpx_prelude.HEADERS, requests_prelude.HEADERS)
HANDLES = (
    *(httpx_prelude.CLIENT, httpx_prelude.ASYNC_CLIENT, httpx_prelude.RESPONSE),
    *(requests_prelude.SESSION, requests_prelude.RESPONSE, requests_prelude.URLLIB_RESPONSE),
    *HEADERS,
)


def support(emitted: Emitted) -> Support:
    if PREFIX not in emitted.text:
        return Support()
    return Support([*map(header, NET), *([header(NET_ASYNC)] if emitted.asynchronous else [])])


def collect(tree: ast.Module, expansion: Expansion) -> None:
    if collect_http(tree, expansion.errors, expansion.executable):
        expansion.needs.add(ANY)


LIBRARY = Library(
    "http_client",
    NATIVES,
    variants={f"{name}.get": (Variant(f"{name}.get_or", 1, "default"),) for name in HEADERS},
    support=support,
    class_rules=dict.fromkeys(HANDLES, ClassRules(handle=True)),
    stages=(Stage(Phase.DECORATED, collect),),
    packages=("httpx", "requests", "urllib.request"),
)
