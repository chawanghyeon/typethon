from typethon.middle.library import Library, Refusal, defined_in

MODULE = "socket"
BLOCKS = Refusal("a socket call blocks the event loop", "use `asyncio.open_connection` and `asyncio.start_server`")
SOCKETS = ("AF_INET", "SOCK_DGRAM", "SOCK_STREAM", "create_connection", "create_server", "socket")

LIBRARY = Library(MODULE, sources=defined_in(MODULE), refused={f"{MODULE}.{name}": BLOCKS for name in SOCKETS})
