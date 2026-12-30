SOCKET_PRELUDE = """
class WebSocketDisconnect(Exception):
    def __init__(self, code: int = 1000, reason: str = "") -> None:
        self.code: int = code
        self.reason: str = reason


class WebSocketException(Exception):
    def __init__(self, code: int, reason: str = "") -> None:
        self.code: int = code
        self.reason: str = reason


class WebSocketRequestValidationError(Exception):
    def __init__(self, *, ttw__errors_json: str) -> None:
        super().__init__(ttw__errors_json)
        self.ttw__errors_json: str = ttw__errors_json

    def errors(self) -> JsonValue:
        return ttw__json_errors(self.ttw__errors_json)


def ttw__ws_request(handle: int) -> WebRequest:
    return WebRequest(ttw__handle=ttw__native_web_ws_ctx(handle))


def ttw__ws_sent(code: int) -> None:
    if code == 3:
        raise RuntimeError('Expected ASGI message "websocket.accept" or "websocket.close", but got "websocket.send".')
    if code == 2:
        raise RuntimeError('Cannot call "send" once a close message has been sent.')
    if code == 1:
        raise WebSocketDisconnect(1006, "")


def ttw__ws_closed(code: int) -> None:
    if code == 3:
        raise RuntimeError("a close code is 1000 to 1003, 1007 to 1014 or 3000 to 4999, a reason has 123 bytes at most")
    ttw__ws_sent(code)


async def ttw__ws_event(handle: int) -> int:
    if ttw__native_web_ws_state(handle) != 1:
        raise RuntimeError('WebSocket is not connected. Need to call "accept" first.')
    if ttw__native_web_ws_ended(handle):
        raise RuntimeError('Cannot call "receive" once a disconnect message has been received.')
    await ttw__native_web_ws_wait(handle)
    return ttw__native_web_ws_take(handle)


class WebSocket:
    def __init__(self, *, ttw__handle: int) -> None:
        self.ttw__handle: int = ttw__handle

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, WebSocket):
            return NotImplemented
        return self.ttw__handle == other.ttw__handle

    @property
    def url(self) -> WebURL:
        found = ttw__ws_request(self.ttw__handle)
        return found.url

    @property
    def client(self) -> WebAddress:
        found = ttw__ws_request(self.ttw__handle)
        return WebAddress(ttw__native_web_part(found, 4), ttw__native_web_port(found))

    @property
    def headers(self) -> WebHeaders:
        return ttw__ws_request(self.ttw__handle).headers

    @property
    def query_params(self) -> dict[str, str]:
        return ttw__pairs(ttw__ws_request(self.ttw__handle), 1)

    def ttw__multi_items(self) -> list[tuple[str, str]]:
        return ttw__ws_request(self.ttw__handle).ttw__multi_items()

    def ttw__getlist(self, key: str) -> list[str]:
        return ttw__ws_request(self.ttw__handle).ttw__getlist(key)

    @property
    def cookies(self) -> dict[str, str]:
        return ttw__pairs(ttw__ws_request(self.ttw__handle), 2)

    @property
    def path_params(self) -> dict[str, str]:
        return ttw__pairs(ttw__ws_request(self.ttw__handle), 3)

    async def accept(
        self, subprotocol: str | None = None, headers: list[tuple[bytes, bytes]] | None = None
    ) -> None:
        state = ttw__native_web_ws_state(self.ttw__handle)
        if state == 1:
            raise RuntimeError(
                'Expected ASGI message "websocket.send" or "websocket.close", but got "websocket.accept".'
            )
        if state == 2:
            ttw__ws_sent(2)
        if headers is not None:
            for name, value in headers:
                ttw__native_web_ws_header(self.ttw__handle, name, value)
        chosen = ""
        if subprotocol is not None:
            chosen = subprotocol
        if ttw__native_web_ws_accept(self.ttw__handle, chosen) == 1:
            raise WebSocketDisconnect(1006, "")

    async def receive_text(self) -> str:
        kind = await ttw__ws_event(self.ttw__handle)
        if kind == 3:
            code = ttw__native_web_ws_code(self.ttw__handle)
            raise WebSocketDisconnect(code, ttw__native_web_ws_reason(self.ttw__handle))
        if kind != 1:
            raise KeyError("text")
        return ttw__native_web_ws_text(self.ttw__handle)

    async def receive_bytes(self) -> bytes:
        kind = await ttw__ws_event(self.ttw__handle)
        if kind == 3:
            code = ttw__native_web_ws_code(self.ttw__handle)
            raise WebSocketDisconnect(code, ttw__native_web_ws_reason(self.ttw__handle))
        if kind != 2:
            raise KeyError("bytes")
        return ttw__native_web_ws_bytes(self.ttw__handle)

    async def send_text(self, data: str) -> None:
        ttw__ws_sent(ttw__native_web_ws_send_text(self.ttw__handle, data))

    async def send_bytes(self, data: bytes) -> None:
        ttw__ws_sent(ttw__native_web_ws_send_bytes(self.ttw__handle, data))

    async def close(self, code: int = 1000, reason: str | None = None) -> None:
        shown = ""
        if reason is not None:
            shown = reason
        ttw__ws_closed(ttw__native_web_ws_close(self.ttw__handle, code, shown))
"""
