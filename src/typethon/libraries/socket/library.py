import socket
from collections.abc import Callable

from typethon.libraries.socket.forms import MODULE, name_errors
from typethon.middle.library import Library, Phase, Refusal, Stage, defined_in

BLOCKS = Refusal("a socket call blocks the event loop", "use `asyncio.open_connection` and `asyncio.start_server`")
SOCKETS = ("SOCK_DGRAM", "SOCK_STREAM", "create_connection", "create_server", "socket")
ADDRESSES = Refusal(
    "typethon has no `socket.getaddrinfo`, whose addresses are tuples of several shapes",
    "write `socket.gethostbyname_ex(name)[2]` for the IPv4 addresses of a name",
)


def refusal_of(call: Callable[[], object]) -> str:
    try:
        call()
    except (OSError, OverflowError) as e:
        return str(e)
    return ""


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={
        "AF_INET": int(socket.AF_INET),
        "AF_INET6": int(socket.AF_INET6),
        "WRONG_LENGTH": refusal_of(lambda: socket.inet_ntoa(b"")),
        "TOO_LONG": refusal_of(lambda: socket.setdefaulttimeout(float("inf"))),
    },
    refused={**{f"{MODULE}.{name}": BLOCKS for name in SOCKETS}, f"{MODULE}.getaddrinfo": ADDRESSES},
    stages=(Stage(Phase.DECORATED, name_errors),),
)
