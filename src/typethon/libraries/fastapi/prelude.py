REQUEST_INIT = "        self.ttw__handle: int = ttw__handle\n"
REQUEST_STATE = "        self.state: WebRequestState = WebRequestState()\n"
BASE_PATH = 'ttw__native_web_part(self, 3), "/", "")'
MAKE_REQUEST = """
def ttw__make_request(handle: int) -> WebRequest:
    return WebRequest(ttw__handle=handle)
"""
PRELUDE = """
def ttw__sendable(text: str) -> None:
    if not text.isascii():
        text.encode("latin-1")


class WebHeaders:
    def __init__(self) -> None:
        self.ttw__names: list[str] = []
        self.ttw__values: list[str] = []

    def ttw__place(self, key: str) -> int:
        name = key.lower()
        for i in range(len(self.ttw__names)):
            if self.ttw__names[i] == name:
                return i
        return -1

    def append(self: inout[Self], key: str, value: str) -> None:
        ttw__sendable(key)
        ttw__sendable(value)
        self.ttw__names.append(key.lower())
        self.ttw__values.append(value)

    def get(self, key: str, default: str | None = None) -> str | None:
        i = self.ttw__place(key)
        return self.ttw__values[i] if i >= 0 else default

    def ttw__get_or(self, key: str, default: str) -> str:
        i = self.ttw__place(key)
        return self.ttw__values[i] if i >= 0 else default
    def getlist(self, key: str) -> list[str]:
        name = key.lower()
        found: list[str] = []
        for i in range(len(self.ttw__names)):
            if self.ttw__names[i] == name:
                found.append(self.ttw__values[i])
        return found

    def __contains__(self, key: str) -> bool:
        return self.ttw__place(key) >= 0

    def update(self: inout[Self], other: dict[str, str]) -> None:
        for key, value in other.items():
            self[key] = value

    def setdefault(self: inout[Self], key: str, value: str) -> str:
        i = self.ttw__place(key)
        if i >= 0:
            return self.ttw__values[i]
        self.append(key, value)
        return value

    def __len__(self) -> int:
        return len(self.ttw__names)

    def __getitem__(self, key: str) -> str:
        i = self.ttw__place(key)
        if i < 0:
            raise KeyError(key)
        return self.ttw__values[i]

    def __delitem__(self: inout[Self], key: str) -> None:
        name = key.lower()
        for i in range(len(self.ttw__names) - 1, -1, -1):
            if self.ttw__names[i] == name:
                del self.ttw__names[i]
                del self.ttw__values[i]

    def __setitem__(self: inout[Self], key: str, value: str) -> None:
        i = self.ttw__place(key)
        if i < 0:
            self.append(key, value)
            return
        ttw__sendable(value)
        self.ttw__values[i] = value
        name = key.lower()
        for k in range(len(self.ttw__names) - 1, i, -1):
            if self.ttw__names[k] == name:
                del self.ttw__names[k]
                del self.ttw__values[k]


class WebURL:
    def __init__(self, scheme: str, netloc: str, path: str, query: str) -> None:
        self.scheme: str = scheme
        self.netloc: str = netloc
        self.path: str = path
        self.query: str = query

    @property
    def hostname(self) -> str:
        inside = self.netloc.partition("[")[2].partition("]")[0]
        name, percent, zone = (inside or self.netloc.partition(":")[0]).partition("%")
        return name.lower() + percent + zone

    def __str__(self) -> str:
        return f"{self.scheme}://{self.netloc}{self.path}" + (f"?{self.query}" if self.query != "" else "")


class WebAddress:
    def __init__(self, host: str, port: int) -> None:
        self.host: str = host
        self.port: int = port


class WebScope:
    def __init__(self, root_path: str, path: str, method: str, scheme: str) -> None:
        self.ttw__root_path: str = root_path
        self.ttw__path: str = path
        self.ttw__method: str = method
        self.ttw__scheme: str = scheme

    def __getitem__(self, key: str) -> str:
        if key == "root_path":
            return self.ttw__root_path
        if key == "path":
            return self.ttw__path
        if key == "method":
            return self.ttw__method
        if key == "scheme":
            return self.ttw__scheme
        if key == "type":
            return "http"
        raise KeyError(key)

    def get(self, key: str, default: str | None = None) -> str:
        return self[key]


class WebRequest:
    def __init__(self, *, ttw__handle: int) -> None:
        self.ttw__handle: int = ttw__handle

    @property
    def scope(self) -> WebScope:
        return WebScope(
            ttw__native_web_part(self, 6),
            ttw__native_web_part(self, 1),
            ttw__native_web_part(self, 0),
            ttw__native_web_part(self, 7),
        )

    @property
    def method(self) -> str:
        return ttw__native_web_part(self, 0)

    @property
    def url(self) -> WebURL:
        return WebURL(
            ttw__native_web_part(self, 7),
            ttw__native_web_part(self, 3),
            ttw__native_web_part(self, 8),
            ttw__native_web_part(self, 2),
        )

    @property
    def base_url(self) -> WebURL:
        return WebURL(ttw__native_web_part(self, 7), ttw__native_web_part(self, 3), "/", "")

    @property
    def client(self) -> WebAddress:
        return WebAddress(ttw__native_web_part(self, 4), ttw__native_web_port(self))

    @property
    def headers(self) -> WebHeaders:
        found = WebHeaders()
        for i in range(ttw__native_web_pairs(self, 0)):
            found.append(ttw__native_web_pair(self, 0, i, False), ttw__native_web_pair(self, 0, i, True))
        return found

    @property
    def query_params(self) -> dict[str, str]:
        return ttw__pairs(self, 1)

    def ttw__multi_items(self) -> list[tuple[str, str]]:
        return ttw__items(self, 1)

    def ttw__getlist(self, key: str) -> list[str]:
        return [value for name, value in ttw__items(self, 1) if name == key]

    @property
    def cookies(self) -> dict[str, str]:
        return ttw__pairs(self, 2)

    @property
    def path_params(self) -> dict[str, str]:
        return ttw__pairs(self, 3)

    async def body(self) -> bytes:
        return ttw__native_web_raw_body(self)

    async def is_disconnected(self) -> bool:
        return ttw__native_web_is_gone(self)


class UploadFile:
    def __init__(self, *, ttw__filename: str | None, ttw__content_type: str | None, ttw__data: own[bytes]) -> None:
        self.filename: str | None = ttw__filename
        self.content_type: str | None = ttw__content_type
        self.ttw__data: bytes = ttw__data
        self.ttw__at: int = 0
        self.ttw__closed: bool = False

    @property
    def size(self) -> int:
        return len(self.ttw__data)

    def ttw__open(self) -> None:
        if self.ttw__closed:
            raise ValueError("I/O operation on closed file.")

    async def read(self: inout[Self], size: int = -1) -> bytes:
        self.ttw__open()
        end = len(self.ttw__data) if size < 0 else min(self.ttw__at + size, len(self.ttw__data))
        part = self.ttw__data[self.ttw__at : end]
        self.ttw__at = max(self.ttw__at, end)
        return part

    async def seek(self: inout[Self], offset: int) -> None:
        self.ttw__open()
        if offset < 0:
            raise ValueError(f"negative seek value {offset}")
        self.ttw__at = offset

    async def close(self: inout[Self]) -> None:
        self.ttw__closed = True


def ttw__pairs(request: WebRequest, kind: int) -> dict[str, str]:
    found: dict[str, str] = {}
    for i in range(ttw__native_web_pairs(request, kind)):
        found[ttw__native_web_pair(request, kind, i, False)] = ttw__native_web_pair(request, kind, i, True)
    return found


def ttw__items(request: WebRequest, kind: int) -> list[tuple[str, str]]:
    return [
        (ttw__native_web_pair(request, kind, i, False), ttw__native_web_pair(request, kind, i, True))
        for i in range(ttw__native_web_pairs(request, kind))
    ]


class HTTPException(Exception):
    def __init__(
        self, status_code: int, detail_json: str, headers: own[dict[str, str] | None], starlette: bool = False
    ) -> None:
        shown = ttw__native_web_phrase(status_code) if detail_json == "null" else detail_json
        super().__init__(f"{status_code}: {ttw__native_json_plain(ttw__native_json_tree(shown))}")
        self.status_code: int = status_code
        self.ttw__detail_json: str = shown
        self.headers: dict[str, str] | None = headers
        self.ttw__starlette: bool = starlette

    @property
    def detail(self) -> JsonValue:
        return ttw__json_held(self.ttw__detail_json)


class RequestValidationError(Exception):
    def __init__(self, *, ttw__errors_json: str, ttw__body_json: str) -> None:
        super().__init__(ttw__errors_json)
        self.ttw__errors_json: str = ttw__errors_json
        self.ttw__body_json: str = ttw__body_json

    def errors(self) -> JsonValue:
        return ttw__json_errors(self.ttw__errors_json)

    @property
    def body(self) -> JsonValue:
        return ttw__json_held(self.ttw__body_json)


def ttw__http_answer(request: WebRequest, exc: HTTPException) -> None:
    if exc.headers is not None:
        for name, value in exc.headers.items():
            ttw__sendable(name)
            ttw__sendable(value)
    ttw__native_web_http_response(request, exc.status_code, exc.ttw__detail_json, ttw__native_web_json(exc.headers))


def ttw__text_as_key(text: str, none: str) -> str:
    if text.startswith('"'):
        return text
    return '"' + (none if text == "null" else text) + '"'


def ttw__refused(request: WebRequest, matched: int) -> HTTPException:
    allowed = ttw__native_web_allowed(request, matched)
    if allowed == "":
        return HTTPException(404, "null", None, True)
    return HTTPException(405, "null", {"Allow": allowed}, True)


def ttw__cookie_text(value: str) -> str:
    plain = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!#$%&'*+-.^_`|~:"
    if value != "" and all(c in plain for c in value):
        return value
    kept = plain + " ()/<=>?@[]{}"
    out: list[str] = []
    for c in value:
        if c == '"' or c == chr(92):
            out.append(chr(92) + c)
        elif c in kept or ord(c) > 255:
            out.append(c)
        else:
            out.append(f"{chr(92)}{ord(c):03o}")
    return '"' + "".join(out) + '"'


class WebCookieError(Exception):
    pass


def ttw__cookie_controls(text: str) -> bool:
    return any(c < " " or c == "\x7f" for c in text)


def ttw__cookie_part(key: str, value: str) -> str:
    coded = ttw__cookie_text(value)
    if key.lower() in ("comment", "domain", "expires", "httponly", "max-age", "path", "samesite", "secure", "version"):
        raise WebCookieError(f"Attempt to set a reserved key {key!r}")
    if key == "" or not all(c.isascii() and (c.isalnum() or c in "!#$%&'*+-.^_`|~:") for c in key):
        raise WebCookieError(f"Illegal key {key!r}")
    if ttw__cookie_controls(value):
        raise WebCookieError(f"Control characters are not allowed in cookies {key!r} {value!r} {coded!r}")
    return f"{key}={coded}"


def ttw__cookie_option(name: str, value: str | None) -> str:
    if value is None or value == "":
        return ""
    if ttw__cookie_controls(value):
        raise WebCookieError(f"Control characters are not allowed in cookies {name.lower()!r} {value!r}")
    return f"; {name}={value}"


class WebResponse:
    def __init__(self, body: own[bytes], status_code: int | None, media_type: str | None) -> None:
        self.body: bytes = body
        self.ttw__given_status: int | None = status_code
        self.media_type: str | None = media_type
        self.headers: WebHeaders = WebHeaders()
        self.ttw__live: bool = False

    @property
    def status_code(self) -> int:
        given = self.ttw__given_status
        if given is None:
            raise TypeError("the status_code of this response is None until it is set")
        return given

    @status_code.setter
    def status_code(self: inout[Self], value: int) -> None:
        self.ttw__given_status = value

    def set_cookie(
        self: inout[Self],
        key: str,
        value: str = "",
        max_age: int | None = None,
        expires: str | int | None = None,
        path: str | None = "/",
        domain: str | None = None,
        secure: bool = False,
        httponly: bool = False,
        samesite: str | None = "lax",
        partitioned: bool = False,
    ) -> None:
        text = ttw__cookie_part(key, value)
        ends = None if expires is None else expires if isinstance(expires, str) else ttw__native_web_date(expires)
        until, under = ttw__cookie_option("expires", ends), ttw__cookie_option("Path", path)
        text += ttw__cookie_option("Domain", domain) + until
        if httponly:
            text += "; HttpOnly"
        if max_age is not None:
            text += f"; Max-Age={max_age}"
        if partitioned:
            text += "; Partitioned"
        text += under
        if samesite is not None:
            if samesite.lower() not in ("strict", "lax", "none"):
                raise AssertionError("samesite must be either 'strict', 'lax' or 'none'")
            text += f"; SameSite={samesite}"
        if secure:
            text += "; Secure"
        self.headers.append("set-cookie", text)

    def delete_cookie(
        self: inout[Self],
        key: str,
        path: str = "/",
        domain: str | None = None,
        secure: bool = False,
        httponly: bool = False,
        samesite: str | None = "lax",
    ) -> None:
        self.set_cookie(
            key,
            max_age=0,
            expires=0,
            path=path,
            domain=domain,
            secure=secure,
            httponly=httponly,
            samesite=samesite,
        )


def ttw__made_response(
    body: own[bytes], status_code: int, media_type: str | None, headers: dict[str, str] | None
) -> WebResponse:
    made = WebResponse(body, status_code, media_type)
    if headers is not None:
        for name, value in headers.items():
            made.headers.append(name, value)
    if "content-length" not in made.headers and not (status_code < 200 or status_code in (204, 304)):
        made.headers.append("content-length", str(len(made.body)))
    if media_type is not None and "content-type" not in made.headers:
        charset = media_type.startswith("text/") and "charset=" not in media_type.lower()
        made.headers.append("content-type", media_type + "; charset=utf-8" if charset else media_type)
    return made


async def ttw__http_exception_handler(request: WebRequest, exc: HTTPException) -> WebResponse:
    if exc.status_code < 200 or exc.status_code == 204 or exc.status_code == 205 or exc.status_code == 304:
        return ttw__made_response(b"", exc.status_code, None, exc.headers)
    body = ttw__native_web_encoded('{"detail":' + exc.ttw__detail_json + "}")
    return ttw__made_response(body, exc.status_code, "application/json", exc.headers)


async def ttw__request_validation_exception_handler(request: WebRequest, exc: RequestValidationError) -> WebResponse:
    body = ttw__native_web_encoded('{"detail":' + exc.ttw__errors_json + "}")
    return ttw__made_response(body, 422, "application/json", None)


def ttw__redirect_response(url: str, status_code: int, headers: dict[str, str] | None) -> WebResponse:
    made = ttw__made_response(b"", status_code, None, headers)
    made.headers["location"] = url
    return made
"""

SECURITY = """
def ttw__sec_header(request: WebRequest, name: str) -> str:
    for i in range(ttw__native_web_pairs(request, 0)):
        if ttw__native_web_pair(request, 0, i, False).lower() == name:
            return ttw__native_web_pair(request, 0, i, True)
    return ""


def ttw__sec_pair(request: WebRequest, kind: int, name: str) -> str:
    found = ""
    for i in range(ttw__native_web_pairs(request, kind)):
        if ttw__native_web_pair(request, kind, i, False) == name:
            found = ttw__native_web_pair(request, kind, i, True)
    return found
"""

MIDDLEWARE_PRELUDE = """
class BaseHTTPMiddleware:
    def __init__(self, app: int) -> None:
        self.app: int = app


def ttw__vary(response: inout[WebResponse], name: str) -> None:
    known = response.headers.getlist("vary")
    if len(known) == 0:
        response.headers["vary"] = name
    else:
        response.headers["vary"] = known[0] + ", " + name


def ttw__taken(request: WebRequest) -> WebResponse:
    made = WebResponse(ttw__native_web_reply_body(request), ttw__native_web_reply_status(request), None)
    made.ttw__live = ttw__native_web_waiting(request)
    for i in range(ttw__native_web_pairs(request, 4)):
        made.headers.append(ttw__native_web_pair(request, 4, i, False), ttw__native_web_pair(request, 4, i, True))
    ttw__native_web_reply_clear(request)
    return made


def ttw__host_verdict(request: WebRequest, hosts: list[str], redirect: bool) -> int:
    host = ttw__native_web_part(request, 9).lower()
    if host == "":
        return 1
    www = False
    for pattern in hosts:
        if host == pattern or (pattern.startswith("*") and host.endswith(pattern[1:])):
            return 0
        if "www." + host == pattern:
            www = True
    return 2 if www and redirect else 1


def ttw__secure_verdict(request: WebRequest) -> int:
    return 0 if request.url.scheme in ("https", "wss") else 3


def ttw__host_target(request: WebRequest, verdict: int) -> str:
    if verdict == 1:
        return ""
    url = request.url
    netloc = url.netloc
    start = f"{url.scheme}://www.{netloc}"
    if verdict == 3:
        _, colon, port = netloc.rpartition(":")
        if colon == ":" and port.isascii() and port.isdigit() and len(port) < 6 and int(port) in (80, 443):
            netloc = url.hostname
        start = f"{url.scheme}s://{netloc}"
    return ttw__native_web_quote_text(start + url.path + ("?" + url.query if url.query != "" else ""))


def ttw__host_answer(request: WebRequest, verdict: int) -> WebResponse:
    target = ttw__host_target(request, verdict)
    if target == "":
        return ttw__made_response(b"Invalid host header", 400, "text/plain", None)
    return ttw__redirect_response(target, 307, None)
"""

URL_PRELUDE = """
def ttw__url_text(value: str) -> str:
    if "/" in value:
        raise AssertionError("May not contain path separators")
    if value == "":
        raise AssertionError("Must not be empty")
    return value


def ttw__url_whole(value: int) -> str:
    if value < 0:
        raise AssertionError("Negative integers are not supported")
    return str(value)


def ttw__url_path(path: str) -> str:
    text = path.replace(chr(92), "%5C")
    if text.startswith("//"):
        return "/%2F" + text[2:]
    return text


def ttw__url_of(request: WebRequest, path: str, websocket: bool) -> WebURL:
    if "?" in path or "#" in path:
        raise RuntimeError("a url whose path holds `?` or `#` is not supported")
    base = request.base_url
    scheme = "ws" if websocket else "http"
    if base.scheme == "https" or base.scheme == "wss":
        scheme += "s"
    return WebURL(scheme, base.netloc, base.path.rstrip("/") + ttw__url_path(path), "")
"""

STREAM_PRELUDE = """
def ttw__stream_response(
    body: own[bytes], status_code: int, media_type: str | None, headers: dict[str, str] | None
) -> WebResponse:
    given = False
    if headers is not None:
        for name in headers:
            if name.lower() == "content-length":
                given = True
    made = ttw__made_response(body, status_code, media_type, headers)
    if not given:
        del made.headers["content-length"]
    return made
"""

EVENTS_PRELUDE = """
def ttw__stream_events(
    body: own[bytes], status_code: int, media_type: str | None, headers: dict[str, str] | None, ping: int
) -> WebResponse:
    made = ttw__stream_response(body, status_code, media_type, headers)
    made.headers.append("cache-control", "no-cache")
    made.headers.append("x-accel-buffering", "no")
    return made


def ttw__sse_lines(value: str) -> list[str]:
    return value.replace(chr(13) + chr(10), chr(10)).replace(chr(13), chr(10)).split(chr(10))


def ttw__sse_frame(
    data: str | None, event: str | None, ident: str | None, retry: int | None, comment: str | None
) -> str:
    text = ""
    if comment is not None:
        for line in ttw__sse_lines(comment):
            text += ": " + line + chr(10)
    if event is not None:
        text += "event: " + event + chr(10)
    if data is not None:
        for line in ttw__sse_lines(data):
            text += "data: " + line + chr(10)
    if ident is not None:
        text += "id: " + ident + chr(10)
    if retry is not None:
        text += "retry: " + str(retry) + chr(10)
    return text + chr(10)


def ttw__sse_data(data: str) -> str:
    return ttw__sse_frame(data, None, None, None, None)


def ttw__sse_event(
    data: str | None,
    raw_data: str | None,
    event: str | None,
    ident: str | None,
    retry: int | None,
    comment: str | None,
) -> str:
    given = None if data == "" else data
    if given is not None and raw_data is not None:
        raise ValueError("Cannot set both 'data' and 'raw_data' on the same ServerSentEvent.")
    if event is not None and (chr(13) in event or chr(10) in event):
        raise ValueError("SSE 'event' must be a single line")
    if ident is not None and chr(0) in ident:
        raise ValueError("SSE 'id' must not contain null characters")
    if ident is not None and (chr(13) in ident or chr(10) in ident):
        raise ValueError("SSE 'id' must be a single line")
    if retry is not None and retry < 0:
        raise ValueError("Input should be greater than or equal to 0")
    return ttw__sse_frame(raw_data if raw_data is not None else given, event, ident, retry, comment)
"""
