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

FILE_PRELUDE = """
class FileRanges:
    def __init__(self, starts: own[list[int]], ends: own[list[int]], status: int, text: str) -> None:
        self.starts: list[int] = starts
        self.ends: list[int] = ends
        self.status: int = status
        self.text: str = text


def ttw__file_stat(path: str) -> int:
    size = ttw__native_web_file_size(path)
    if size == -1:
        raise RuntimeError(f"File at path {path} does not exist.")
    if size < 0:
        raise RuntimeError(f"File at path {path} is not a file.")
    return size


def ttw__file_head(
    path: str,
    media_type: str | None,
    filename: str | None,
    disposition: str,
    headers: dict[str, str] | None,
    size: int,
) -> WebHeaders:
    head = WebHeaders()
    if headers is not None:
        for name, value in headers.items():
            head.append(name, value)
    named = path
    if filename is not None:
        if filename != "":
            named = filename
    guessed = ttw__native_web_mime_of(named)
    kind = "application/octet-stream"
    if media_type is not None:
        kind = media_type
    elif guessed != "":
        kind = guessed
    if "content-type" not in head:
        charset = kind.startswith("text/") and "charset=" not in kind.lower()
        head.append("content-type", kind + "; charset=utf-8" if charset else kind)
    if "accept-ranges" not in head:
        head.append("accept-ranges", "bytes")
    if filename is not None:
        quoted = ttw__native_web_quote_path(filename)
        shown = f'{disposition}; filename="{filename}"'
        if quoted != filename:
            shown = f"{disposition}; filename*=utf-8''{quoted}"
        if "content-disposition" not in head:
            head.append("content-disposition", shown)
    if "content-length" not in head:
        head.append("content-length", str(size))
    if "last-modified" not in head:
        head.append("last-modified", ttw__native_web_file_date(path))
    if "etag" not in head:
        head.append("etag", ttw__native_web_file_etag(path))
    return head


def ttw__file_made(head: WebHeaders, status: int, body: own[bytes]) -> WebResponse:
    made = WebResponse(body, status, None)
    for i in range(len(head)):
        made.headers.append(head.ttw__names[i], head.ttw__values[i])
    return made


def ttw__is_int(text: str) -> bool:
    digits = text
    if text.startswith("+") or text.startswith("-"):
        digits = text[1:]
    return digits != "" and digits.isascii() and digits.isdigit() and len(digits) < 19


def ttw__parse_ranges(text: str, size: int) -> FileRanges:
    found = FileRanges([], [], 0, "")
    for raw in text.split(","):
        part = raw.strip()
        if part == "" or part == "-" or "-" not in part:
            continue
        first, dash, last = part.partition("-")
        first = first.strip()
        last = last.strip()
        if (first != "" and not ttw__is_int(first)) or (last != "" and not ttw__is_int(last)):
            continue
        if first == "" and last == "":
            continue
        end = size
        if first == "":
            found.starts.append(max(size - int(last), 0))
        else:
            if last != "" and int(last) < size:
                end = int(last) + 1
            found.starts.append(int(first))
        found.ends.append(end)
    return found


def ttw__merged(found: FileRanges) -> FileRanges:
    starts: list[int] = []
    ends: list[int] = []
    for i in range(len(found.starts)):
        at = len(starts)
        while at > 0 and (
            starts[at - 1] > found.starts[i] or (starts[at - 1] == found.starts[i] and ends[at - 1] > found.ends[i])
        ):
            at -= 1
        starts.insert(at, found.starts[i])
        ends.insert(at, found.ends[i])
    out = FileRanges([starts[0]], [ends[0]], 0, "")
    for i in range(1, len(starts)):
        last = len(out.starts) - 1
        if starts[i] <= out.ends[last]:
            out.ends[last] = max(out.ends[last], ends[i])
        else:
            out.starts.append(starts[i])
            out.ends.append(ends[i])
    return out


def ttw__select(text: str, size: int) -> FileRanges:
    units, equals, spec = text.partition("=")
    if equals == "":
        return FileRanges([], [], 400, "Malformed range header.")
    if units.strip().lower() != "bytes":
        return FileRanges([], [], 400, "Only support bytes range")
    if spec.count(",") + 1 > 100:
        return FileRanges([], [], 0, "")
    found = ttw__parse_ranges(spec, size)
    if len(found.starts) == 0:
        return FileRanges([], [], 400, "Range header: range must be requested")
    for i in range(len(found.starts)):
        if found.starts[i] < 0 or found.starts[i] >= size:
            return FileRanges([], [], 416, "")
    for i in range(len(found.starts)):
        if found.starts[i] >= found.ends[i]:
            return FileRanges([], [], 400, "Range header: start must be less than end")
    if len(found.starts) == 1:
        return found
    return ttw__merged(found)


def ttw__fresh(if_range: str, head: WebHeaders) -> bool:
    if if_range.startswith("W/"):
        return False
    return if_range == head["last-modified"] or if_range == head["etag"]


def ttw__body(path: str, start: int, end: int, header_only: bool) -> bytes:
    if header_only:
        return b""
    return ttw__native_web_file_range(path, start, end)


def ttw__single(head: WebHeaders, path: str, chosen: FileRanges, size: int, header_only: bool) -> WebResponse:
    start = chosen.starts[0]
    end = chosen.ends[0]
    made = ttw__file_made(head, 206, ttw__body(path, start, end, header_only))
    made.headers["content-range"] = f"bytes {start}-{end - 1}/{size}"
    made.headers["content-length"] = str(end - start)
    return made


def ttw__multiple(head: WebHeaders, path: str, chosen: FileRanges, size: int, header_only: bool) -> WebResponse:
    boundary = ttw__native_web_random_hex(13)
    kind = head["content-type"]
    parts: list[bytes] = []
    total = 0
    for i in range(len(chosen.starts)):
        start = chosen.starts[i]
        end = chosen.ends[i]
        lead = f"--{boundary}\\r\\nContent-Type: {kind}\\r\\nContent-Range: bytes {start}-{end - 1}/{size}\\r\\n\\r\\n"
        encoded = lead.encode("latin-1")
        total += len(encoded) + (end - start) + 2
        parts.append(encoded)
        parts.append(ttw__body(path, start, end, header_only))
        parts.append(b"\\r\\n")
    tail = f"--{boundary}--".encode("latin-1")
    total += len(tail)
    parts.append(tail)
    made = ttw__file_made(head, 206, b"".join(parts))
    made.headers["content-type"] = f"multipart/byteranges; boundary={boundary}"
    made.headers["content-length"] = str(total)
    return made


def ttw__file_answer(request: WebRequest, head: WebHeaders, path: str, status: int, size: int) -> WebResponse:
    method = request.method.upper()
    given = request.headers
    asked = given.get("range")
    text = asked if asked is not None else ""
    simple = status != 200 or asked is None or (method != "GET" and method != "HEAD")
    if not simple:
        if_range = given.get("if-range")
        if if_range is not None:
            simple = not ttw__fresh(if_range, head)
    chosen = FileRanges([], [], 0, "")
    if not simple:
        chosen = ttw__select(text, size)
    if chosen.status == 400:
        return ttw__made_response(chosen.text.encode(), 400, "text/plain", None)
    if chosen.status == 416:
        return ttw__made_response(b"", 416, "text/plain", {"Content-Range": f"bytes */{size}"})
    if len(chosen.starts) == 0:
        return ttw__file_made(head, status, ttw__body(path, 0, size, method == "HEAD"))
    if len(chosen.starts) == 1:
        return ttw__single(head, path, chosen, size, method == "HEAD")
    return ttw__multiple(head, path, chosen, size, method == "HEAD")


def ttw__file_response(
    request: WebRequest,
    path: str,
    status_code: int,
    media_type: str | None,
    filename: str | None,
    disposition: str,
    headers: dict[str, str] | None,
) -> WebResponse:
    size = ttw__file_stat(path)
    head = ttw__file_head(path, media_type, filename, disposition, headers, size)
    return ttw__file_answer(request, head, path, status_code, size)


def ttw__not_modified(head: WebHeaders, given: WebHeaders) -> bool:
    matches = given.get("if-none-match")
    text = matches if matches is not None else ""
    if text != "":
        if text.strip() == "*":
            return True
        for tag in text.split(","):
            if tag.strip().removeprefix("W/") == head["etag"]:
                return True
        return False
    since = given.get("if-modified-since")
    if since is None:
        return False
    asked = ttw__native_web_http_seconds(since)
    changed = ttw__native_web_http_seconds(head["last-modified"])
    return asked >= 0 and changed >= 0 and asked >= changed


def ttw__static_status(request: WebRequest, path: str, size: int, status: int) -> WebResponse:
    head = ttw__file_head(path, None, None, "attachment", None, size)
    if ttw__not_modified(head, request.headers):
        made = ttw__made_response(b"", 304, None, None)
        made.headers.append("etag", head["etag"])
        return made
    return ttw__file_answer(request, head, path, status, size)


def ttw__static_file(request: WebRequest, path: str, size: int) -> WebResponse:
    return ttw__static_status(request, path, size, 200)


def ttw__static_size(path: str) -> int:
    if path == "":
        return -1
    return ttw__native_web_file_size(path)


def ttw__redirect_slash(request: WebRequest) -> WebResponse:
    url = request.url
    query = "?" + url.query if url.query != "" else ""
    target = f"{url.scheme}://{url.netloc}{url.path}/{query}"
    return ttw__redirect_response(ttw__native_web_quote_text(target), 307, None)


def ttw__static_page(
    request: WebRequest, directory: str, static_path: str, follow: bool, size: int
) -> WebResponse:
    if size == -2:
        index = ttw__native_web_static_lookup(directory, static_path + "/index.html", follow)
        found = ttw__static_size(index)
        if found >= 0:
            if not request.url.path.endswith("/"):
                return ttw__redirect_slash(request)
            return ttw__static_file(request, index, found)
    missing = ttw__native_web_static_lookup(directory, "404.html", follow)
    length = ttw__static_size(missing)
    if length >= 0:
        head = ttw__file_head(missing, None, None, "attachment", None, length)
        return ttw__file_answer(request, head, missing, 404, length)
    raise HTTPException(404, "null", None, True)


def ttw__static_response(
    request: WebRequest, directory: str, static_path: str, html: bool, follow: bool
) -> WebResponse:
    if request.method != "GET" and request.method != "HEAD":
        raise HTTPException(405, "null", {"Allow": "GET, HEAD"}, True)
    found = ttw__native_web_static_lookup(directory, static_path, follow)
    size = ttw__static_size(found)
    if size >= 0:
        return ttw__static_file(request, found, size)
    if html:
        return ttw__static_page(request, directory, static_path, follow, size)
    raise HTTPException(404, "null", None, True)


def ttw__frontend_file(directory: str, name: str) -> str:
    found = ttw__native_web_static_lookup(directory, name, False)
    if ttw__static_size(found) < 0:
        raise RuntimeError(f"Frontend fallback file '{name}' does not exist in directory '{directory}'.")
    return found


def ttw__frontend_check(directory: str, fallback: str) -> None:
    if ttw__native_web_file_size(directory) != -2:
        raise RuntimeError(f"Frontend directory '{directory}' does not exist.")
    if fallback == "index.html" or fallback == "404.html":
        ttw__frontend_file(directory, fallback)


def ttw__zero_quality(value: str) -> bool:
    text = value.strip()
    return text != "" and text.count(".") < 2 and text.replace(".", "").replace("0", "") == "" and "0" in text


def ttw__accepted(item: str) -> bool:
    pieces = item.split(";")
    media = pieces[0].strip().lower()
    if media != "text/html" and media != "application/xhtml+xml":
        return False
    for piece in pieces[1:]:
        name, equals, value = piece.partition("=")
        if equals != "" and name.strip().lower() == "q" and ttw__zero_quality(value):
            return False
    return True


def ttw__navigation(request: WebRequest) -> bool:
    given = request.headers.get("accept")
    text = given if given is not None else ""
    for item in text.split(","):
        if ttw__accepted(item):
            return True
    return False


def ttw__frontend_missing(request: WebRequest, directory: str, fallback: str) -> WebResponse:
    page = ttw__static_size(ttw__native_web_static_lookup(directory, "404.html", False))
    if fallback == "404.html" or (fallback == "auto" and page >= 0):
        return ttw__static_status(request, ttw__frontend_file(directory, "404.html"), page, 404)
    start = ttw__static_size(ttw__native_web_static_lookup(directory, "index.html", False))
    wanted = fallback == "index.html" or (fallback == "auto" and start >= 0)
    if wanted and ttw__navigation(request):
        return ttw__static_status(request, ttw__frontend_file(directory, "index.html"), start, 200)
    raise HTTPException(404, "null", None, True)


def ttw__frontend_response(request: WebRequest, directory: str, static_path: str, fallback: str) -> WebResponse:
    kind = ttw__native_web_file_size(directory)
    if kind == -1:
        raise RuntimeError(f"StaticFiles directory '{directory}' does not exist.")
    if kind != -2:
        raise RuntimeError(f"StaticFiles path '{directory}' is not a directory.")
    found = ttw__native_web_static_lookup(directory, static_path, False)
    size = ttw__static_size(found)
    index = ""
    shown = -1
    if size == -2:
        index = ttw__native_web_static_lookup(directory, static_path + "/index.html", False)
        shown = ttw__static_size(index)
    present = size >= 0 or shown >= 0
    if request.method != "GET" and request.method != "HEAD":
        raise HTTPException(405 if present else 404, "null", None, True)
    if size >= 0:
        return ttw__static_file(request, found, size)
    if shown >= 0:
        if not request.url.path.endswith("/"):
            return ttw__redirect_slash(request)
        return ttw__static_file(request, index, shown)
    return ttw__frontend_missing(request, directory, fallback)
"""
