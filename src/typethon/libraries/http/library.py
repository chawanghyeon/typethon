import ast
from itertools import product

from typethon.libraries.http import httpx_prelude, requests_prelude, sessions_prelude, uploads, urllib_prelude
from typethon.libraries.http.client import collect_http
from typethon.libraries.http.digest_prelude import HTTPX_AUTH, HTTPX_MAKER, KEPT, PREPARED, REQUESTS_MAKER, STATE
from typethon.libraries.http.logins import LOGIN_CALLS
from typethon.libraries.http.prelude import CALLS, NATIVES, WAITING
from typethon.libraries.json.forms import ANY, DECODE_ERROR
from typethon.libraries.json.support import WRITE
from typethon.libraries.socket.library import TLS
from typethon.libraries.ssl.library import SSL_CONTEXT
from typethon.middle.library import Errors, Expansion, Header, Library, Phase, Picked, Stage, Variant, sibling_name
from typethon.middle.special import SETTER
from typethon.middle.types import BYTES, COPY_PARTS, COPY_RAISES, JSONV, OUTSIDE, STR, ClassRules, ClassT, OptT, TupleT

HEADERS = (httpx_prelude.HEADERS, requests_prelude.HEADERS)
JARS = (
    sessions_prelude.REQUESTS_COOKIES,
    sessions_prelude.HTTPX_COOKIES,
    sessions_prelude.SESSION_HEADERS,
    sessions_prelude.HTTPX_HEADERS,
)
OPEN = (httpx_prelude.CLIENT, httpx_prelude.ASYNC_CLIENT)
READ = (httpx_prelude.TIMEOUT, sessions_prelude.COOKIE, *HEADERS)
DECODE, COOKIES = "client/http_decode.h", "client/http_cookies.h"
CLIENT = "client/http_client.h"
URLS = "client/http_url.h"
OPENER, ASKED = urllib_prelude.OPENER, ClassT(urllib_prelude.REQUEST)
PAIRS = tuple(TupleT(pair) for pair in product((STR, OptT(STR), JSONV), repeat=2))
LOGINS = (*PAIRS, *(OptT(pair) for pair in PAIRS), JSONV)

MADE = {
    requests_prelude.RESPONSE: ClassRules(handle=True, outside=requests_prelude.OUTSIDE_RESPONSE),
    httpx_prelude.RESPONSE: ClassRules(handle=True, outside=httpx_prelude.OUTSIDE_RESPONSE),
    urllib_prelude.HTTP_ERROR: ClassRules(outside=urllib_prelude.OUTSIDE_ERROR),
}


def made_by() -> dict[str, dict[str, tuple[str, ...]]]:
    owners = (f"{requests_prelude.SESSION}.", requests_prelude.FUNCTION)
    sent = [owner + verb for owner in owners for verb in (requests_prelude.REQUEST, *requests_prelude.VERBS)]
    clients = (httpx_prelude.CLIENT, httpx_prelude.ASYNC_CLIENT)
    callers = (*(f"{name}." for name in clients), httpx_prelude.FUNCTION)
    others = [owner + verb for owner in callers for verb in ("request", "stream", *httpx_prelude.NEWER_VERBS)]
    raw = [sibling_name(name, requests_prelude.RAW) for name in sent]
    made = [name + method for name in clients for method in ("", ".__init__")]
    return {
        name: {**uploads.TAKEN, "auth": (maker,)}
        for names, maker in (((*sent, *raw), REQUESTS_MAKER), ((*others, *made), HTTPX_MAKER))
        for name in names
    }


def raw_bodies() -> dict[str, tuple[Variant, ...]]:
    owners = (f"{requests_prelude.SESSION}.", requests_prelude.FUNCTION)
    names = {owner + verb: verb for owner in owners for verb in (requests_prelude.REQUEST, *requests_prelude.VERBS)}
    at = {verb: requests_prelude.POSITIONS.get(verb, requests_prelude.KEYWORD_ONLY) for verb in names.values()}
    return {
        name: (Variant(sibling_name(name, requests_prelude.RAW), at[verb], "data", Picked.TYPE, (BYTES,)),)
        for name, verb in names.items()
    }


def collect(tree: ast.Module, expansion: Expansion) -> None:
    if collect_http(tree, expansion.errors):
        expansion.needs.add(ANY)
        expansion.called |= KEPT if expansion.executable else {*KEPT, *(f"{name}.{OUTSIDE}" for name in MADE)}


SESSION_HEADER_CLASSES = (sessions_prelude.SESSION_HEADERS, sessions_prelude.HTTPX_HEADERS)
JSON_ERROR = {requests_prelude.ERROR_NAMES[DECODE_ERROR]: DECODE_ERROR}
LIBRARY = Library(
    "http_client",
    NATIVES,
    derived=LOGIN_CALLS,
    variants={
        **{f"{name}.get": (Variant(f"{name}.$get_or", 1, "default"),) for name in (*HEADERS, *JARS)},
        **{
            f"{name}.pop": (
                Variant(f"{name}.$pop_or", 1, "default"),
                Variant(f"{name}.$pop_given", 1, "default", Picked.GIVEN),
            )
            for name in SESSION_HEADER_CLASSES
        },
        **raw_bodies(),
        **uploads.VARIANTS,
        f"{requests_prelude.SESSION}.{SETTER}auth": (
            Variant(f"{requests_prelude.SESSION}.$keep_login", 0, "value", Picked.TYPE, LOGINS),
        ),
        f"{requests_prelude.RESPONSE}.iter_lines": (
            Variant(f"{requests_prelude.RESPONSE}.$iter_texts", 1, "decode_unicode"),
        ),
        "$urlopen": (Variant("$urlopen_request", 0, "url", Picked.TYPE, (ASKED,)),),
        f"{OPENER}.open": (Variant(f"{OPENER}.$open_request", 0, "fullurl", Picked.TYPE, (ASKED,)),),
        httpx_prelude.VERIFY: (
            Variant(f"{httpx_prelude.VERIFY}_context", 0, "verify", Picked.TYPE, (ClassT(SSL_CONTEXT),)),
        ),
    },
    errors=Errors({}, read_like=JSON_ERROR),
    otherwise=uploads.OTHERWISE,
    made_by=made_by(),
    headers=(
        Header(TLS, link=("-ldl",), late=True),
        Header(DECODE, link=("-lz",), late=True),
        Header(COOKIES, needs=(DECODE,), late=True),
        Header(URLS, needs=(DECODE,), late=True),
        Header(CLIENT, needs=(TLS, DECODE, COOKIES, URLS), late=True),
        Header(CALLS, needs=(CLIENT, WRITE), late=True),
        Header(WAITING, needs=(CALLS,), late=True, on_loop=True),
    ),
    class_rules={
        **dict.fromkeys(OPEN, ClassRules(handle=True, uncopied=COPY_RAISES)),
        requests_prelude.SESSION: ClassRules(handle=True, uncopied=COPY_PARTS),
        **dict.fromkeys((*READ, *JARS, STATE, PREPARED, HTTPX_AUTH), ClassRules(handle=True)),
        **MADE,
    },
    stages=(Stage(Phase.DECORATED, collect),),
    packages=(
        "httpx",
        "httpx2",
        "requests",
        *(f"requests.{name}" for name in ("exceptions", "auth", "sessions", "models")),
        "urllib.request",
        "urllib.error",
    ),
    writes=("Http*", "Requests*", "Url*"),
)
