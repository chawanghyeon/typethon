from typethon.libraries.http.httpx_prelude import HEADERS_CLASS
from typethon.libraries.http.prelude import render

CONNECTION = "RequestsConnectionError"
SHOWN = {CONNECTION: "ConnectionError"}
REQUESTS_ERRORS = (
    ("RequestException", "Exception"),
    ("HTTPError", "RequestException"),
    (CONNECTION, "RequestException"),
    ("ProxyError", CONNECTION),
    ("SSLError", CONNECTION),
    ("Timeout", "RequestException"),
    ("ConnectTimeout", CONNECTION),
    ("ReadTimeout", "Timeout"),
    ("TooManyRedirects", "RequestException"),
    ("URLRequired", "RequestException"),
    ("MissingSchema", "RequestException"),
    ("InvalidSchema", "RequestException"),
    ("InvalidURL", "RequestException"),
    ("InvalidJSONError", "RequestException"),
    ("ContentDecodingError", "RequestException"),
    ("InvalidHeader", "ValueError"),
)
BESIDE = {"Timeout": ("ConnectTimeout",), "RequestException": ("InvalidHeader",)}
REQUESTS_VERBS = {
    "get": "GET",
    "head": "HEAD",
    "options": "OPTIONS",
    "delete": "DELETE",
    "post": "POST",
    "put": "PUT",
    "patch": "PATCH",
}
SENDING = ("post", "put", "patch")
RESPONSE = "RequestsResponse"
SESSION = "RequestsSession"
HEADERS = "RequestsHeaders"
FUNCTION = "$requests_"
EXCEPTION_NAMES = {SHOWN.get(name, name): name for name, _ in REQUESTS_ERRORS}
REQUESTS_NAMES: dict[str, str] = {
    "Response": RESPONSE,
    "Session": SESSION,
    "request": FUNCTION + "request",
    "session": FUNCTION + "session",
    **EXCEPTION_NAMES,
    **{verb: FUNCTION + verb for verb in REQUESTS_VERBS},
}
URLLIB_RESPONSE, URLLIB_REQUEST = "UrlopenResponse", "UrlRequest"
REQUESTS_CLASSES = (RESPONSE, SESSION, HEADERS, *(name for name, _ in REQUESTS_ERRORS))
URLLIB_SHOWN = {URLLIB_REQUEST: "urllib.request.Request", URLLIB_RESPONSE: "http.client.HTTPResponse"}
URLLIB_CLASSES = (URLLIB_RESPONSE, URLLIB_REQUEST, HEADERS, "URLError", "HTTPError")

EXCEPTION_CLASS = """
class $name($base):
    pass
"""

REQUESTS_RESPONSE = r"""
class RequestsResponse:
    def __init__(self, status_code: int, reason: str, headers: RequestsHeaders, content: bytes, url: str) -> None:
        self.status_code: int = status_code
        self.reason: str = reason
        self.headers: RequestsHeaders = headers
        self.content: bytes = content
        self.url: str = url

    @property
    def encoding(self) -> str:
        kind = self.headers.get("content-type")
        charset = ttw__http_charset(kind)
        if charset != "":
            return charset
        if kind is not None and "text" in kind.partition(";")[0]:
            return "ISO-8859-1"
        return "utf-8"

    @property
    def text(self) -> str:
        return ttw__http_text(self.content, self.encoding)

    @property
    def ok(self) -> bool:
        return self.status_code < 400

    @property
    def is_redirect(self) -> bool:
        return self.status_code in (301, 302, 303, 307, 308) and "location" in self.headers

    def json(self) -> Any:
        return ttw__json_loads(self.text)

    def close(self) -> None:
        return None

    def raise_for_status(self) -> None:
        if 400 <= self.status_code < 500:
            raise HTTPError(f"{self.status_code} Client Error: {self.reason} for url: {self.url}")
        if 500 <= self.status_code < 600:
            raise HTTPError(f"{self.status_code} Server Error: {self.reason} for url: {self.url}")

    def __bool__(self) -> bool:
        return self.ok

    def __repr__(self) -> str:
        return f"<Response [{self.status_code}]>"
"""

REQUESTS_SUPPORT = r"""
def ttw__requests_header(kind: str, part: str) -> None:
    reserved = kind == "name" and (part == "" or ":" in part)
    if reserved or ttw__http_breaks(part) or part.lstrip() != part:
        raise InvalidHeader(
            "Invalid leading whitespace, reserved character(s), or return character(s) "
            f"in header {kind}: {part!r}"
        )


def ttw__requests_check(method: str, headers: str, cookies: str) -> None:
    for name, value in ttw__http_given(headers):
        ttw__requests_header("name", name)
        ttw__requests_header("value", value)
    for letter in method:
        if not ttw__http_token(letter):
            raise ValueError(f"Method cannot contain non-token characters {method!r} (found at least {letter!r})")
    if ttw__http_breaks(cookies.replace("\n", "")):
        raise ValueError(f"Invalid header value {ttw__http_cookie(cookies).encode()!r}")


def ttw__requests_raise(raw: HttpRaw, url: str, wait: float) -> None:
    if raw.error == 0:
        return
    if raw.error == 2:
        raise ConnectTimeout(f"Connection to {url} timed out. (connect timeout={wait})")
    if raw.error in (3, 4):
        raise ReadTimeout(f"Read timed out. (read timeout={wait})")
    if raw.error == 8:
        raise TooManyRedirects("Exceeded 30 redirects.")
    if raw.error == 9 and raw.text.startswith("Request URL is missing"):
        raise MissingSchema(f"Invalid URL '{url}': No scheme supplied. Perhaps you meant https://{url}?")
    if raw.error == 9:
        raise InvalidSchema(f"No connection adapters were found for '{url}'")
    if raw.error == 10:
        raise InvalidURL(f"Invalid URL '{url}': {raw.text}")
    if raw.error == 11:
        raise ContentDecodingError(raw.text)
    if raw.error == 13:
        raise SSLError(raw.text)
    raise RequestsConnectionError(raw.text)


def ttw__requests_response(raw: HttpRaw, url: str, wait: float) -> RequestsResponse:
    ttw__requests_raise(raw, url, wait)
    pairs = ttw__http_raw_pairs(raw.headers)
    return RequestsResponse(raw.status, raw.reason, RequestsHeaders(pairs), raw.content, raw.url)


def ttw__requests_defaults() -> str:
    return "User-Agent: python-requests/2.32.3\nAccept-Encoding: gzip, deflate\nAccept: */*\nConnection: keep-alive\n"
"""

SESSION_CLASS = r"""
class RequestsSession:
    def __init__(self, verify: bool = True) -> None:
        self.handle: int = ttw__native_net_open_client(verify, 2, "")

    def request(
        self,
        method: str,
        url: str,
        params: Any | None = None,
        data: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
        json: Any | None = None,
    ) -> RequestsResponse:
        defaults = ttw__requests_defaults()
        unfit = ttw__http_unfit(json)
        if unfit != "":
            raise InvalidJSONError(unfit)
        prepared = ttw__http_prepare("", url, defaults, headers, params, json, data, None, True)
        wait = ttw__http_limit(timeout)
        method_name = method.upper()
        jar = ttw__http_jar(cookies)
        ttw__requests_check(method_name, prepared.headers, jar)
        raw = ttw__http_send(
            self.handle, method_name, prepared.url, prepared.headers, jar, prepared.body, wait, allow_redirects, 30
        )
        return ttw__requests_response(raw, url, wait)

    def close(self) -> None:
        ttw__native_net_close_client(self.handle)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        ttw__native_net_close_client(self.handle)
$verbs
"""

SESSION_BODYLESS = r"""
    def $verb(
        self,
        url: str,
        params: Any | None = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> RequestsResponse:
        return self.request("$method", url, params, None, headers, cookies, timeout, allow_redirects)
"""

SESSION_SENDING = r"""
    def $verb(
        self,
        url: str,
        data: dict[str, str] | None = None,
        json: Any | None = None,
        params: Any | None = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        timeout: float | None = None,
        allow_redirects: bool = True,
    ) -> RequestsResponse:
        return self.request("$method", url, params, data, headers, cookies, timeout, allow_redirects, json)
"""

BODYLESS_FUNCTION = r"""
def ttw__requests_$verb(
    url: str,
    params: Any | None = None,
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    verify: bool = True,
) -> RequestsResponse:
    session = RequestsSession(verify)
    try:
        return session.$verb(url, params, headers, cookies, timeout, allow_redirects)
    finally:
        session.close()
"""

SENDING_FUNCTION = r"""
def ttw__requests_$verb(
    url: str,
    data: dict[str, str] | None = None,
    json: Any | None = None,
    params: Any | None = None,
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    verify: bool = True,
) -> RequestsResponse:
    session = RequestsSession(verify)
    try:
        return session.$verb(url, data, json, params, headers, cookies, timeout, allow_redirects)
    finally:
        session.close()
"""

REQUEST_FUNCTION = r"""
def ttw__requests_request(
    method: str,
    url: str,
    params: Any | None = None,
    data: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
    timeout: float | None = None,
    allow_redirects: bool = True,
    json: Any | None = None,
    verify: bool = True,
) -> RequestsResponse:
    session = RequestsSession(verify)
    try:
        return session.request(method, url, params, data, headers, cookies, timeout, allow_redirects, json)
    finally:
        session.close()


def ttw__requests_session() -> RequestsSession:
    return RequestsSession()
"""

URLLIB_SOURCE = r"""
class URLError(OSError):
    def __init__(self, reason: str) -> None:
        super().__init__(f"<urlopen error {reason}>")
        self.reason: str = reason


class HTTPError(URLError):
    def __init__(self, url: str, code: int, msg: str, hdrs: RequestsHeaders, body: bytes) -> None:
        super().__init__(msg)
        self.code: int = code
        self.msg: str = msg
        self.url: str = url
        self.headers: RequestsHeaders = hdrs
        self.body: bytes = body

    def read(self) -> bytes:
        return self.body

    def __str__(self) -> str:
        return f"HTTP Error {self.code}: {self.msg}"


class UrlopenResponse:
    def __init__(self, status: int, reason: str, headers: RequestsHeaders, content: bytes, url: str) -> None:
        self.status: int = status
        self.reason: str = reason
        self.headers: RequestsHeaders = headers
        self.content: bytes = content
        self.url: str = url

    def read(self) -> bytes:
        return self.content

    def getcode(self) -> int:
        return self.status

    def geturl(self) -> str:
        return self.url

    def info(self) -> RequestsHeaders:
        return self.headers

    def close(self) -> None:
        return None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None


class UrlRequest:
    def __init__(
        self,
        url: str,
        data: bytes | None = None,
        headers: dict[str, str] | None = None,
        origin_req_host: str | None = None,
        unverifiable: bool = False,
        method: str | None = None,
    ) -> None:
        self.full_url: str = url
        self.data: bytes | None = data
        self.headers: dict[str, str] = {}
        self.method: str | None = method
        if headers is not None:
            for key, value in headers.items():
                self.headers[key.capitalize()] = value

    def add_header(self: inout[Self], key: str, val: str) -> None:
        self.headers[key.capitalize()] = val

    def has_header(self, header_name: str) -> bool:
        return header_name in self.headers

    def get_header(self, header_name: str, default: str | None = None) -> str | None:
        return self.headers.get(header_name, default)

    def header_items(self) -> list[tuple[str, str]]:
        return list(self.headers.items())

    def get_full_url(self) -> str:
        return self.full_url

    def get_method(self) -> str:
        if self.method is not None:
            return self.method
        return "GET" if self.data is None else "POST"


def ttw__urlopen_headers(request: UrlRequest) -> str:
    given = {"Accept-Encoding": "identity", "User-Agent": "Python-urllib/3.11"}
    if request.data is not None:
        given["Content-Type"] = "application/x-www-form-urlencoded"
    for key, value in request.headers.items():
        if ttw__http_breaks(value):
            raise ValueError(f"Invalid header value {value.encode()!r}")
        given[key.title()] = value
    given["Connection"] = "close"
    return "".join([f"{ttw__http_packed(key)}: {ttw__http_packed(value)}\n" for key, value in given.items()])


def ttw__urlopen(url: str, data: bytes | None = None, timeout: float | None = None) -> UrlopenResponse:
    return ttw__urlopen_request(UrlRequest(url), data, timeout)


def ttw__urlopen_request(url: UrlRequest, data: bytes | None = None, timeout: float | None = None) -> UrlopenResponse:
    request = UrlRequest(url.full_url, url.data if data is None else data, url.headers, method=url.method)
    headers = ttw__urlopen_headers(request)
    body = b"" if request.data is None else request.data
    client = ttw__native_net_open_client(True, 0, "")
    wait = ttw__http_limit(timeout)
    raw = ttw__http_send(client, request.get_method(), request.full_url, headers, "", body, wait, True, 10)
    ttw__native_net_close_client(client)
    if raw.error != 0:
        raise URLError(raw.text)
    shown = RequestsHeaders(ttw__http_raw_pairs(raw.headers))
    if raw.status >= 400:
        raise HTTPError(raw.url, raw.status, raw.reason, shown, raw.content)
    return UrlopenResponse(raw.status, raw.reason, shown, raw.content, raw.url)
"""


def headers_class() -> str:
    return render(HEADERS_CLASS, cls=HEADERS, open="", close="")


def exceptions(pairs: tuple[tuple[str, str], ...]) -> str:
    return "".join(render(EXCEPTION_CLASS, name=name, base=base) for name, base in pairs)


def session_verbs() -> str:
    return "".join(
        render(SESSION_SENDING if verb in SENDING else SESSION_BODYLESS, verb=verb, method=method)
        for verb, method in REQUESTS_VERBS.items()
    )


def session_functions() -> str:
    parts = [render(SENDING_FUNCTION if verb in SENDING else BODYLESS_FUNCTION, verb=verb) for verb in REQUESTS_VERBS]
    return "".join([*parts, REQUEST_FUNCTION])


def requests_source() -> str:
    session = render(SESSION_CLASS, verbs=session_verbs())
    return "\n".join(
        [
            headers_class(),
            exceptions(REQUESTS_ERRORS),
            REQUESTS_RESPONSE,
            REQUESTS_SUPPORT,
            session,
            session_functions(),
        ]
    )


def urllib_source() -> str:
    return "\n".join([headers_class(), URLLIB_SOURCE])
