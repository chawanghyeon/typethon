from typethon.libraries.http.httpx_prelude import HEADERS_CLASS
from typethon.libraries.http.prelude import render

HEADERS, RESPONSE, REQUEST = "UrllibHeaders", "UrlopenResponse", "UrlRequest"
URL_ERROR, HTTP_ERROR = "UrllibURLError", "UrllibHTTPError"
SHOWN = {
    REQUEST: "urllib.request.Request",
    RESPONSE: "http.client.HTTPResponse",
    HEADERS: "http.client.HTTPMessage",
    URL_ERROR: "urllib.error.URLError",
    HTTP_ERROR: "urllib.error.HTTPError",
}
KIND_METHODS = r"""
    def get_content_charset(self, failobj: str | None = None) -> str | None:
        charset = ttw__http_charset(self.get("content-type"))
        return failobj if charset == "" else charset.lower()

    def get_content_type(self) -> str:
        kind = (self.get("content-type") or "text/plain").partition(";")[0].strip().lower()
        return kind if kind.count("/") == 1 else "text/plain"
"""

URLLIB_SOURCE = r"""
class UrllibURLError(OSError):
    def __init__(self, reason: str) -> None:
        super().__init__(f"<urlopen error {reason}>")
        self.reason: str = reason


class UrllibHTTPError(UrllibURLError):
    def __init__(self, url: str, code: int, msg: str, hdrs: UrllibHeaders, body: bytes) -> None:
        super().__init__(msg)
        self.code: int = code
        self.msg: str = msg
        self.url: str = url
        self.headers: UrllibHeaders = hdrs
        self.body: bytes = body

    def read(self) -> bytes:
        return self.body

    def __str__(self) -> str:
        return f"HTTP Error {self.code}: {self.msg}"


class UrlopenResponse:
    def __init__(self, status: int, reason: str, headers: UrllibHeaders, content: bytes, url: str) -> None:
        self.status: int = status
        self.reason: str = reason
        self.headers: UrllibHeaders = headers
        self.content: bytes = content
        self.url: str = url

    def read(self) -> bytes:
        return self.content

    @property
    def code(self) -> int:
        return self.status

    @property
    def msg(self) -> str:
        return self.reason

    def getheader(self, name: str, default: str | None = None) -> str | None:
        return self.headers.get(name, default)

    def getheaders(self) -> list[tuple[str, str]]:
        return self.headers.multi_items()

    def getcode(self) -> int:
        return self.status

    def geturl(self) -> str:
        return self.url

    def info(self) -> UrllibHeaders:
        return self.headers

    def close(self) -> None:
        return None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None


def ttw__url_scheme(url: str) -> str:
    scheme, colon, _ = url.partition(":")
    return "" if colon == "" or "/" in scheme else scheme.lower()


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
        if ttw__url_scheme(url) == "":
            raise ValueError(f"unknown url type: {url!r}")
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
        key.title().encode("ascii")
        value.encode("latin-1")
        if ttw__http_breaks(value):
            raise ValueError(f"Invalid header value {value.encode()!r}")
        given[key.title()] = value
    given["Connection"] = "close"
    return "".join([f"{ttw__http_packed(key)}: {ttw__http_packed(value)}\n" for key, value in given.items()])


def ttw__urlopen_limit(timeout: int | float | None) -> float:
    if timeout is None:
        return -1.0
    return ttw__native_fs_sock_timeout() if timeout == -1e308 else float(timeout)


def ttw__urlopen(url: str, data: bytes | None = None, timeout: int | float | None = -1e308) -> UrlopenResponse:
    return ttw__urlopen_request(UrlRequest(url), data, timeout)


def ttw__urlopen_request(
    url: UrlRequest, data: bytes | None = None, timeout: int | float | None = -1e308
) -> UrlopenResponse:
    request = UrlRequest(url.full_url, url.data if data is None else data, url.headers, method=url.method)
    if ttw__url_scheme(request.full_url) not in ("http", "https"):
        raise UrllibURLError(f"unknown url type: {ttw__url_scheme(request.full_url)}")
    headers = ttw__urlopen_headers(request)
    body = b"" if request.data is None else request.data
    client = ttw__native_net_open_client(True, 0, "")
    for scheme in ("http", "https"):
        ttw__http_through(client, scheme, ttw__http_env_proxy(scheme, ttw__http_host(request.full_url)))
    limit = ttw__urlopen_limit(timeout)
    raw = ttw__http_send(client, request.get_method(), request.full_url, headers, "", body, (limit, limit), True, 10)
    ttw__native_net_close_client(client)
    if raw.error != 0:
        raise UrllibURLError(raw.text)
    shown = UrllibHeaders(ttw__http_raw_pairs(raw.headers))
    if raw.status >= 400:
        raise UrllibHTTPError(raw.url, raw.status, raw.reason, shown, raw.content)
    return UrlopenResponse(raw.status, raw.reason, shown, raw.content, raw.url)
"""


def urllib_source() -> str:
    return "\n".join([render(HEADERS_CLASS, cls=HEADERS, open="", close="") + KIND_METHODS, URLLIB_SOURCE])
