import ast

from typethon.libraries.http import httpx_prelude, requests_prelude, sessions_prelude, uploads, urllib_prelude
from typethon.libraries.http.client import collect_http
from typethon.libraries.http.prelude import CALLS, NATIVES, WAITING
from typethon.libraries.json.forms import ANY
from typethon.libraries.json.support import WRITE
from typethon.libraries.ssl.library import CONTEXT
from typethon.libraries.ssl.library import LIBRARY as SSL
from typethon.middle.library import Expansion, Header, Library, Phase, Picked, Stage, Variant, internal_name
from typethon.middle.types import BYTES, COPY_PARTS, COPY_RAISES, ClassRules, ClassT

HEADERS = (httpx_prelude.HEADERS, requests_prelude.HEADERS)
JARS = (sessions_prelude.REQUESTS_COOKIES, sessions_prelude.HTTPX_COOKIES, sessions_prelude.SESSION_HEADERS)
OPEN = (httpx_prelude.CLIENT, httpx_prelude.ASYNC_CLIENT)
READ = (httpx_prelude.RESPONSE, httpx_prelude.TIMEOUT, requests_prelude.RESPONSE, sessions_prelude.COOKIE, *HEADERS)
TLS, DECODE, COOKIES = "client/http_tls.h", "client/http_decode.h", "client/http_cookies.h"
CLIENT = "client/http_client.h"
OPENER, ASKED = urllib_prelude.OPENER, ClassT(urllib_prelude.REQUEST)
SSL_CONTEXT = internal_name(SSL.name, CONTEXT)


def uploading() -> list[str]:
    raw = requests_prelude.RAW
    owners = (f"{requests_prelude.SESSION}.", requests_prelude.FUNCTION)
    sent = [owner + verb for owner in owners for verb in (requests_prelude.REQUEST, *requests_prelude.VERBS)]
    clients = (f"{httpx_prelude.CLIENT}.", f"{httpx_prelude.ASYNC_CLIENT}.", httpx_prelude.FUNCTION)
    others = [owner + verb for owner in clients for verb in ("request", "stream", *httpx_prelude.SENDING)]
    return [*sent, *(name + raw for name in sent), *others]


def raw_bodies() -> dict[str, tuple[Variant, ...]]:
    owners = (f"{requests_prelude.SESSION}.", requests_prelude.FUNCTION)
    names = {owner + verb: verb for owner in owners for verb in (requests_prelude.REQUEST, *requests_prelude.VERBS)}
    at = {verb: requests_prelude.POSITIONS.get(verb, requests_prelude.KEYWORD_ONLY) for verb in names.values()}
    return {
        name: (Variant(name + requests_prelude.RAW, at[verb], "data", Picked.TYPE, (BYTES,)),)
        for name, verb in names.items()
    }


def collect(tree: ast.Module, expansion: Expansion) -> None:
    if collect_http(tree, expansion.errors, expansion.executable):
        expansion.needs.add(ANY)


LIBRARY = Library(
    "http_client",
    NATIVES,
    variants={
        **{f"{name}.get": (Variant(f"{name}.get_or", 1, "default"),) for name in (*HEADERS, *JARS)},
        **raw_bodies(),
        **uploads.VARIANTS,
        f"{requests_prelude.RESPONSE}.iter_lines": (
            Variant(f"{requests_prelude.RESPONSE}.iter_texts", 0, "decode_unicode"),
        ),
        "$urlopen": (Variant("$urlopen_request", 0, "url", Picked.TYPE, (ASKED,)),),
        f"{OPENER}.open": (Variant(f"{OPENER}.open_request", 0, "fullurl", Picked.TYPE, (ASKED,)),),
        httpx_prelude.VERIFY: (
            Variant(f"{httpx_prelude.VERIFY}_context", 0, "verify", Picked.TYPE, (ClassT(SSL_CONTEXT),)),
        ),
    },
    otherwise=uploads.OTHERWISE,
    made_by=dict.fromkeys(uploading(), uploads.TAKEN),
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
        **dict.fromkeys((*READ, *JARS), ClassRules(handle=True)),
    },
    stages=(Stage(Phase.DECORATED, collect),),
    packages=(
        "httpx",
        "requests",
        *(f"requests.{name}" for name in ("exceptions", "auth", "sessions", "models")),
        "urllib.request",
        "urllib.error",
    ),
)
