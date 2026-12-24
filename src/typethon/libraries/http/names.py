from http import HTTPStatus

from typethon.middle.library import Library

DEFINITIONS = "http/definitions.py"
STATUS, CLIENT = "http", "http.client"
CLIENT_NAMES = (
    "BadStatusLine",
    "CannotSendRequest",
    "HTTPException",
    "ImproperConnectionState",
    "InvalidURL",
    "NotConnected",
    "ResponseNotReady",
    "UnknownProtocol",
    "responses",
)
HOST = {"TEXTS": "\n".join(f"{s.value}\t{s.phrase}\t{s.description}" for s in HTTPStatus)}
HTTP = Library(STATUS, sources={STATUS: DEFINITIONS}, host=HOST, imported_from=dict.fromkeys(CLIENT_NAMES, CLIENT))
HTTP_CLIENT = Library(CLIENT, sources={CLIENT: DEFINITIONS}, host=HOST, imported_from={"HTTPStatus": STATUS})
