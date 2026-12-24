from typethon.codegen.headers import NET, NET_ASYNC, header
from typethon.libraries.http.prelude import NATIVES
from typethon.middle.library import Emitted, Library, Support, Variant

PREFIX = "tt_net_"
HEADERS = ("HttpxHeaders", "RequestsHeaders")


def support(emitted: Emitted) -> Support:
    if PREFIX not in emitted.text:
        return Support()
    return Support([*map(header, NET), *([header(NET_ASYNC)] if emitted.asynchronous else [])])


LIBRARY = Library(
    "http_client",
    NATIVES,
    variants={f"{name}.get": (Variant(f"{name}.get_or", 1, "default"),) for name in HEADERS},
    support=support,
)
