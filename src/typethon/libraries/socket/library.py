import ast
import errno
import socket
from collections.abc import Callable
from dataclasses import replace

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
from typethon.middle.limits import AS_INT, AS_SIGNED, AS_SYSTEM, AS_WORD, C_INT, Limited, Waits, port_of
from typethon.middle.natives import Signatures, native_table
from typethon.middle.types import BOOL, BYTES, COPY_RAISES, FLOAT, INT, NONE, STR, ClassRules, TupleT
from typethon.syntax.calls import keyword_values
from typethon.syntax.expressions import dotted_name

TLS = "client/http_tls.h"
HEADER = "client/connection.h"
NO_BUFFER = "a bytes-like object is required, not 'int'"
OPTION = Limited(INT, replace(C_INT, below=NO_BUFFER, above=NO_BUFFER, error="TypeError"))
SIGNATURES: Signatures = {
    "socket_open": ((AS_INT, AS_INT, AS_INT), INT),
    "socket_dial": ((AS_SYSTEM, INT, FLOAT), Waits(INT)),
    "socket_connect": ((INT, AS_SYSTEM, port_of("connect"), AS_WORD, AS_WORD), Waits(INT)),
    "socket_fail": ((AS_INT,), NONE),
    "socket_refused": ((AS_INT, STR), NONE),
    "socket_bind": ((INT, AS_SYSTEM, port_of("bind"), AS_WORD, AS_WORD), Waits(INT)),
    "socket_listen": ((INT, AS_SIGNED), NONE),
    "socket_accept": ((INT,), Waits(INT)),
    "socket_where": ((INT, BOOL), NONE),
    "socket_host": ((INT,), STR),
    "socket_port": ((INT,), INT),
    "socket_recv": ((INT, INT, AS_SIGNED), Waits(BYTES)),
    "socket_take": ((INT, INT, BOOL), Waits(BYTES)),
    "socket_send": ((INT, BYTES, AS_SIGNED, BOOL), Waits(INT)),
    "socket_post": ((INT, BYTES, AS_SIGNED, AS_SYSTEM, port_of("sendto")), Waits(INT)),
    "socket_limit": ((INT, FLOAT), NONE),
    "socket_patience": ((INT,), FLOAT),
    "socket_option": ((INT, AS_SIGNED, AS_SIGNED, OPTION), NONE),
    "socket_option_of": ((INT, AS_SIGNED, AS_SIGNED), INT),
    "socket_shut": ((INT, AS_INT), NONE),
    "socket_trait": ((INT, INT), INT),
    "socket_fd": ((INT,), INT),
    "socket_share": ((INT,), INT),
    "socket_close": ((INT,), NONE),
    "socket_secure": ((INT, AS_SYSTEM, BOOL, BOOL), Waits(STR)),
    "socket_lookup": ((AS_SYSTEM, BOOL, AS_SYSTEM, AS_SIGNED, AS_SIGNED, AS_SIGNED, AS_SIGNED), Waits(STR)),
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
    return Variant(f"{SOCKET}.${method}__{form}", position, parameter, picked, takes)


VARIANTS = {
    f"{SOCKET}.connect": (variant("connect", "path", 0, "address"), variant("connect", "four", 0, "address", FOUR)),
    f"{SOCKET}.connect_ex": (variant("connect_ex", "path", 0, "address"),),
    f"{SOCKET}.bind": (variant("bind", "path", 0, "address"), variant("bind", "four", 0, "address", FOUR)),
    f"{SOCKET}.setsockopt": (Variant(f"{SOCKET}.$setsockopt__flag", 2, "value", Picked.TYPE, (BOOL,)),),
    f"{SOCKET}.sendto": (
        Variant(f"{SOCKET}.$sendto__flags", 1, "flags", Picked.TYPE, (INT,)),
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
