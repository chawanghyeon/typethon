from typethon.middle.limits import AS_INT, AS_SYSTEM, Waits
from typethon.middle.natives import Natives, Signatures, native_table
from typethon.middle.types import BOOL, BYTES, EXCEPTION, INT, NONE, SLEEP, STR, ClassT, CoroT

REQUEST = ClassT("WebRequest")
STREAM = CoroT("$future_stream", NONE, native="Astream")
INNER = CoroT("$future_inner", NONE, native="Astream", framed=True)
SOCKET = CoroT("$future_ws", NONE, native="Awebsocket")
WEB, WEB_FORMS, WEBSOCKET = "server/web.h", "server/web_forms.h", "server/websocket.h"
WEB_STREAM = "server/webstream.h"
EVENTS, SEND = "server/sse.h", "server/send.h"
SIGNATURES: dict[str, Signatures] = {
    WEB: {
        "match": ((REQUEST,), INT),
        "scope": ((REQUEST,), INT),
        "allowed": ((REQUEST, INT), STR),
        "body": ((REQUEST, INT), BOOL),
        "limits": ((REQUEST, INT, INT, INT, INT, BOOL), BOOL),
        "refusal": ((REQUEST,), INT),
        "refused": ((REQUEST,), STR),
        "count": ((REQUEST,), INT),
        "errors": ((REQUEST,), STR),
        "invalid": ((REQUEST,), NONE),
        "http_response": ((REQUEST, AS_INT, STR, STR), NONE),
        "server_error": ((REQUEST, EXCEPTION), NONE),
        "part": ((REQUEST, INT), STR),
        "raw_body": ((REQUEST,), BYTES),
        "port": ((REQUEST,), INT),
        "pairs": ((REQUEST, INT), INT),
        "pair": ((REQUEST, INT, INT, BOOL), STR),
        "phrase": ((AS_INT,), STR),
        "answered": ((REQUEST,), BOOL),
        "touch": ((ClassT("WebSession"),), NONE),
        "touched": ((REQUEST,), BOOL),
        "served": ((), SLEEP),
        "date": ((INT,), STR),
        "quote_text": ((STR,), STR),
        "reply_status": ((REQUEST,), INT),
        "reply_body": ((REQUEST,), BYTES),
        "reply_clear": ((REQUEST,), NONE),
    },
    WEB_FORMS: {
        "body_json": ((REQUEST, BOOL), STR),
    },
    WEBSOCKET: {
        "ws_open": ((REQUEST,), INT),
        "ws_state": ((INT,), INT),
        "ws_ended": ((INT,), BOOL),
        "ws_wait": ((INT,), SOCKET),
        "ws_take": ((INT,), INT),
        "ws_text": ((INT,), STR),
        "ws_bytes": ((INT,), BYTES),
        "ws_code": ((INT,), INT),
        "ws_reason": ((INT,), STR),
        "ws_header": ((INT, BYTES, BYTES), NONE),
        "ws_accept": ((INT, STR), INT),
        "ws_send_text": ((INT, STR), INT),
        "ws_send_bytes": ((INT, BYTES), INT),
        "ws_close": ((INT, INT, STR), INT),
        "ws_abort": ((REQUEST, INT, STR), NONE),
        "ws_ctx": ((INT,), INT),
        "ws_is": ((REQUEST,), BOOL),
        "ws_refuse": ((REQUEST, STR), NONE),
        "ws_reply": ((REQUEST,), BOOL),
        "ws_fail": ((REQUEST, EXCEPTION), NONE),
    },
    WEB_STREAM: {
        "stream_open": ((REQUEST,), STREAM),
        "stream_put": ((REQUEST, BYTES), STREAM),
        "stream_end": ((REQUEST,), STREAM),
        "is_gone": ((REQUEST,), BOOL),
        "run_inner": ((REQUEST,), INNER),
        "ran": ((REQUEST,), BOOL),
        "waiting": ((REQUEST,), BOOL),
        "settled": ((REQUEST,), STREAM),
        "deliver": ((REQUEST,), NONE),
        "sent": ((REQUEST,), BOOL),
    },
    EVENTS: {
        "stream_ping": ((REQUEST, INT), NONE),
    },
    SEND: {
        "quote_path": ((STR,), STR),
        "file_size": ((AS_SYSTEM,), INT),
        "file_etag": ((AS_SYSTEM,), STR),
        "file_date": ((AS_SYSTEM,), STR),
        "file_range": ((AS_SYSTEM, INT, INT), Waits(BYTES)),
        "mime_of": ((STR,), STR),
        "random_hex": ((INT,), STR),
        "static_lookup": ((STR, STR, BOOL), STR),
        "http_seconds": ((STR,), INT),
    },
}

NATIVES: Natives = {
    name: native
    for file, signatures in SIGNATURES.items()
    for name, native in native_table({f"web_{n}": given for n, given in signatures.items()}, (file,)).items()
}
