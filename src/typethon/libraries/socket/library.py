import socket

from typethon.middle.library import Library, Refusal, defined_in

MODULE = "socket"
BLOCKS = Refusal("a socket call blocks the event loop", "use `asyncio.open_connection` and `asyncio.start_server`")
SOCKETS = ("SOCK_DGRAM", "SOCK_STREAM", "create_connection", "create_server", "socket")
SAME_ERROR = Refusal("`socket.error` is another name of `OSError`", "write `OSError`")


def refusal_of_short() -> str:
    try:
        return socket.inet_ntoa(b"")
    except OSError as e:
        return str(e)


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={"AF_INET": int(socket.AF_INET), "AF_INET6": int(socket.AF_INET6), "WRONG_LENGTH": refusal_of_short()},
    refused={**{f"{MODULE}.{name}": BLOCKS for name in SOCKETS}, f"{MODULE}.error": SAME_ERROR},
)
