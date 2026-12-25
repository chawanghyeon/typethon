import ast
import errno
import socket
from collections.abc import Callable

from typethon.libraries.filesystem.library import SOCKETS
from typethon.libraries.socket.forms import MODULE, name_errors
from typethon.middle.library import (
    Header,
    Library,
    Phase,
    Picked,
    Refusal,
    Stage,
    Variant,
    defined_in,
    internal_name,
)
from typethon.middle.natives import Signatures, native_table
from typethon.middle.types import BOOL, BYTES, COPY_RAISES, FLOAT, INT, NONE, STR, ClassRules, TupleT
from typethon.syntax.calls import keyword_values
from typethon.syntax.expressions import dotted_name

TLS = "client/http_tls.h"
HEADER = "client/connection.h"
SIGNATURES: Signatures = {
    "socket_open": ((INT, INT, INT), INT),
    "socket_dial": ((STR, INT, FLOAT), INT),
    "socket_connect": ((INT, STR, INT, INT, INT), INT),
    "socket_fail": ((INT,), NONE),
    "socket_refused": ((INT, STR), NONE),
    "socket_bind": ((INT, STR, INT, INT, INT), INT),
    "socket_listen": ((INT, INT), NONE),
    "socket_accept": ((INT,), INT),
    "socket_where": ((INT, BOOL), NONE),
    "socket_host": ((INT,), STR),
    "socket_port": ((INT,), INT),
    "socket_recv": ((INT, INT, INT), BYTES),
    "socket_take": ((INT, INT, BOOL), BYTES),
    "socket_send": ((INT, BYTES, INT, BOOL), INT),
    "socket_post": ((INT, BYTES, INT, STR, INT), INT),
    "socket_limit": ((INT, FLOAT), NONE),
    "socket_patience": ((INT,), FLOAT),
    "socket_option": ((INT, INT, INT, INT), NONE),
    "socket_option_of": ((INT, INT, INT), INT),
    "socket_shut": ((INT, INT), NONE),
    "socket_trait": ((INT, INT), INT),
    "socket_fd": ((INT,), INT),
    "socket_share": ((INT,), INT),
    "socket_close": ((INT,), NONE),
    "socket_secure": ((INT, STR, BOOL, BOOL), STR),
    "socket_lookup": ((STR, BOOL, STR, INT, INT, INT, INT), STR),
}
SOCKET = internal_name(MODULE, "socket")
FOUR = TupleT((STR, INT, INT, INT))
LOOKUP = "getaddrinfo"
FAMILIES = {"AF_INET": "pairs_of", "AF_INET6": "fours_of"}
WAITS = Refusal("a socket call blocks the event loop", "use `asyncio.open_connection` and `asyncio.start_server`")
WAITING = ("accept", "connect", "connect_ex", "recv", "recvfrom", "send", "sendall", "sendto")


def refusal_of(call: Callable[[], object]) -> str:
    try:
        call()
    except (OSError, OverflowError) as e:
        return str(e)
    return ""


def asks_for(family: str) -> Callable[[ast.Call], bool]:
    def asked(call: ast.Call) -> bool:
        given = call.args[2] if len(call.args) > 2 else keyword_values(call).get("family")
        named = None if given is None else dotted_name(given)
        return named is not None and named.rpartition(".")[2] == family

    return asked


def variant(method: str, form: str, position: int, parameter: str, *takes: TupleT) -> Variant:
    picked = Picked.TYPE if takes else Picked.TEXT
    return Variant(f"{SOCKET}.{method}__{form}", position, parameter, picked, takes)


VARIANTS = {
    f"{SOCKET}.connect": (variant("connect", "path", 0, "address"), variant("connect", "four", 0, "address", FOUR)),
    f"{SOCKET}.connect_ex": (variant("connect_ex", "path", 0, "address"),),
    f"{SOCKET}.bind": (variant("bind", "path", 0, "address"), variant("bind", "four", 0, "address", FOUR)),
    f"{SOCKET}.setsockopt": (Variant(f"{SOCKET}.setsockopt__flag", 2, "value", Picked.TYPE, (BOOL,)),),
    f"{SOCKET}.sendto": (
        Variant(f"{SOCKET}.sendto__flags", 1, "flags", Picked.TYPE, (INT,)),
        variant("sendto", "path", 1, "address"),
    ),
}
CALLS = [f"{SOCKET}.{method}" for method in WAITING]
FORMS = [other.name for call in CALLS for other in VARIANTS.get(call, ())]

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    natives=native_table(SIGNATURES, (HEADER,)),
    headers=(Header(HEADER, needs=(SOCKETS, TLS), late=True),),
    host={
        **{name: int(value) for name, value in vars(socket).items() if name.isupper() and isinstance(value, int)},
        "AddressFamily.AF_INET6": int(socket.AF_INET6),
        "BACKLOG": min(socket.SOMAXCONN, 128),
        "WAITING": errno.EAGAIN,
        "WRONG_LENGTH": refusal_of(lambda: socket.inet_ntoa(b"")),
        "TOO_LONG": refusal_of(lambda: socket.setdefaulttimeout(float("inf"))),
    },
    overloads={LOOKUP: tuple((made, asks_for(family)) for family, made in FAMILIES.items())},
    only_as={
        LOOKUP: "as a call that names its family, as `socket.getaddrinfo(host, port, socket.AF_INET)`, "
        "because an address of `AF_INET` has two parts and one of `AF_INET6` four"
    },
    variants=VARIANTS,
    class_rules={SOCKET: ClassRules(uncopied=COPY_RAISES)},
    blocking=dict.fromkeys((*CALLS, *FORMS, internal_name(MODULE, "create_connection")), WAITS),
    stages=(Stage(Phase.DECORATED, name_errors),),
)
