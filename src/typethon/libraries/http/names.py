from http import HTTPStatus

from typethon.middle.library import Library, Picked, Variant, internal_name
from typethon.middle.types import COPY_RAISES, INT, ClassRules

DEFINITIONS = "http/definitions.py"
STATUS, CLIENT = "http", "http.client"
CLIENT_NAMES = (
    "BadStatusLine",
    "CannotSendRequest",
    "HTTPException",
    "HTTPMessage",
    "HTTPResponse",
    "ImproperConnectionState",
    "InvalidURL",
    "NotConnected",
    "RemoteDisconnected",
    "ResponseNotReady",
    "UnknownProtocol",
    "responses",
)
MESSAGE, ANSWER = internal_name(CLIENT, "HTTPMessage"), internal_name(CLIENT, "HTTPResponse")
HOST = {"TEXTS": "\n".join(f"{s.value}\t{s.phrase}\t{s.description}" for s in HTTPStatus)}
HTTP = Library(STATUS, sources={STATUS: DEFINITIONS}, host=HOST, imported_from=dict.fromkeys(CLIENT_NAMES, CLIENT))
HTTP_CLIENT = Library(
    CLIENT,
    sources={CLIENT: DEFINITIONS},
    host=HOST,
    imported_from={"HTTPStatus": STATUS},
    class_rules={
        MESSAGE: ClassRules(handle=True),
        ANSWER: ClassRules(handle=True, uncopied=COPY_RAISES),
    },
    variants={
        f"{MESSAGE}.get": (
            Variant(f"{MESSAGE}.get__text", 1, "failobj", Picked.TEXT),
            Variant(f"{MESSAGE}.get__number", 1, "failobj", Picked.TYPE, (INT,)),
        ),
        f"{MESSAGE}.get_all": (Variant(f"{MESSAGE}.get_all__list", 1, "failobj"),),
        f"{MESSAGE}.get_content_charset": (Variant(f"{MESSAGE}.get_content_charset__text", 0, "failobj", Picked.TEXT),),
        f"{ANSWER}.getheader": (Variant(f"{ANSWER}.getheader__text", 1, "default", Picked.TEXT),),
    },
)
