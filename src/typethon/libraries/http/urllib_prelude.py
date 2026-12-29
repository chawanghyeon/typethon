import sys
from inspect import getsource
from urllib.request import AbstractHTTPHandler, HTTPRedirectHandler

from typethon.libraries.http.prelude import render

REQUEST, OPENER = "UrlRequest", "UrlOpener"
HANDLER, REDIRECTS, PROXIES = "UrlHandler", "UrlRedirectHandler", "UrlProxyHandler"
PLAIN, SECURE, COOKIES = "UrlHTTPHandler", "UrlHTTPSHandler", "UrlCookieHandler"
HANDLERS = (HANDLER, REDIRECTS, PROXIES, PLAIN, SECURE, COOKIES)
URL_ERROR, HTTP_ERROR = "UrllibURLError", "UrllibHTTPError"
BUILD, INSTALL, RETRIEVE = "$url_opener", "$url_install", "$urlretrieve"
NAMES = {
    "urlopen": "$urlopen",
    "urlretrieve": RETRIEVE,
    "Request": REQUEST,
    "build_opener": BUILD,
    "install_opener": INSTALL,
    "OpenerDirector": OPENER,
    "BaseHandler": HANDLER,
    "HTTPRedirectHandler": REDIRECTS,
    "ProxyHandler": PROXIES,
    "HTTPHandler": PLAIN,
    "HTTPSHandler": SECURE,
    "HTTPCookieProcessor": COOKIES,
}
SHOWN = {
    **{made: f"urllib.request.{name}" for name, made in NAMES.items() if not made.startswith("$")},
    URL_ERROR: "urllib.error.URLError",
    HTTP_ERROR: "urllib.error.HTTPError",
}
INSTALLED = "UrlInstalled"
KEEPS_HEAD = "method=" in getsource(HTTPRedirectHandler.redirect_request)
REDIRECTED_WINS = "headers.update(req.headers)" in getsource(AbstractHTTPHandler.do_open)

IMPORTS = """
from http.client import HTTPMessage as ttw__HTTPMessage, HTTPResponse as ttw__HTTPResponse
from http.client import BadStatusLine as ttw__BadStatusLine, IncompleteRead as ttw__IncompleteRead
from http.client import InvalidURL as ttw__InvalidURL, RemoteDisconnected as ttw__RemoteDisconnected
from ssl import SSLContext as ttw__SSLContext
from urllib.parse import unquote as ttw__unquote, urljoin as ttw__urljoin
from urllib.parse import urlparse as ttw__urlparse, urlunparse as ttw__urlunparse
"""

OUTSIDE_ERROR = """
def $made(owner, given):
    from http.client import HTTPMessage
    from io import BytesIO
    from urllib.error import HTTPError

    url, code, msg, headers, content = given
    hdrs = HTTPMessage()
    for name, value in headers:
        hdrs.add_header(name, value)
    return HTTPError(url, code, msg, hdrs, BytesIO(content))
"""
ERRORS = r"""
class UrllibURLError(OSError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason: str = reason

    def __str__(self) -> str:
        return f"<urlopen error {self.reason}>"


class UrllibHTTPError(UrllibURLError):
    def __init__(
        self, url: str, code: int, msg: str, hdrs: ttw__HTTPMessage, fp: ttw__HTTPResponse | None
    ) -> None:
        super().__init__(msg)
        self.ttw__args_form = "()"
        self.code: int = code
        self.status: int = code
        self.msg: str = msg
        self.url: str = url
        self.headers: ttw__HTTPMessage = hdrs
        self.hdrs: ttw__HTTPMessage = hdrs
        made = ttw__HTTPResponse(
            ttw__status=code,
            ttw__reason=msg,
            ttw__headers=hdrs,
            ttw__content=b"",
            ttw__url=url,
            ttw__sized=True,
        )
        self.ttw__answer: ttw__HTTPResponse = made if fp is None else fp

    def ttw__outside(self: inout[Self]) -> tuple[str, int, str, list[tuple[str, str]], bytes]:
        items = [(name, value) for name, value in self.headers.items()]
        return self.url, self.code, self.msg, items, b"" if self.closed else self.read()

    @property
    def fp(self) -> ttw__HTTPResponse | None:
        return self.ttw__answer

    @property
    def closed(self) -> bool:
        return self.ttw__answer.closed

    def read(self, amt: int | None = None) -> bytes:
        return self.ttw__answer.read(amt)

    def readline(self, limit: int = -1) -> bytes:
        return self.ttw__answer.readline(limit)

    def close(self) -> None:
        self.ttw__answer.close()

    def getcode(self) -> int:
        return self.code

    def geturl(self) -> str:
        return self.url

    def info(self) -> ttw__HTTPMessage:
        return self.headers

    def __enter__(self) -> Self:
        if self.closed:
            raise ValueError("I/O operation on closed file")
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.ttw__answer.close()

    def __str__(self) -> str:
        return f"HTTP Error {self.code}: {self.msg}"

    def __repr__(self) -> str:
        return f"<HTTPError {self.code}: {self.msg!r}>"
"""

REQUESTS = r"""
def ttw__url_scheme(url: str) -> str:
    scheme, colon, _ = url.partition(":")
    return "" if colon == "" or "/" in scheme else scheme.lower()


def ttw__url_split(url: str) -> tuple[str, str | None]:
    whole = url.strip()
    if whole.startswith("<") and whole.endswith(">"):
        whole = whole[1:-1].strip()
    if whole.startswith("URL:"):
        whole = whole[4:].strip()
    page, mark, fragment = whole.rpartition("#")
    if mark == "":
        page = whole
    if ttw__url_scheme(page) == "":
        raise ValueError(f"unknown url type: {whole!r}")
    return page, fragment if mark != "" else None


def ttw__url_place(page: str) -> tuple[str, str]:
    rest = page.partition(":")[2]
    if not rest.startswith("//"):
        return "", rest
    place = rest[2:].partition("/")[0].partition("?")[0]
    path = rest[2 + len(place) :]
    return ttw__unquote(place), "/" + path if path.startswith("?") else path


def ttw__url_portless(host: str) -> str:
    name, colon, port = host.rpartition(":")
    return (name if colon != "" and port.isdigit() else host).lower()


def ttw__url_owner(page: str) -> str:
    return ttw__url_portless(ttw__url_place(page)[0])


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
        page, fragment = ttw__url_split(url)
        self.ttw__page: str = page
        self.fragment: str | None = fragment
        self.ttw__data: bytes | None = data
        self.headers: dict[str, str] = {}
        self.unredirected_hdrs: dict[str, str] = {}
        self.origin_req_host: str = ttw__url_owner(page) if origin_req_host is None else origin_req_host
        self.unverifiable: bool = unverifiable
        self.method: str | None = method if method else None
        if headers is not None:
            for key, value in headers.items():
                self.headers[key.capitalize()] = value

    @property
    def full_url(self) -> str:
        return f"{self.ttw__page}#{self.fragment}" if self.fragment else self.ttw__page

    @full_url.setter
    def full_url(self: inout[Self], url: str) -> None:
        self.ttw__page, self.fragment = ttw__url_split(url)

    @property
    def data(self) -> bytes | None:
        return self.ttw__data

    @data.setter
    def data(self: inout[Self], data: bytes | None) -> None:
        if data != self.ttw__data:
            self.ttw__data = data
            self.remove_header("Content-length")

    @property
    def type(self) -> str:
        return ttw__url_scheme(self.ttw__page)

    @property
    def host(self) -> str:
        return ttw__url_place(self.ttw__page)[0]

    @property
    def selector(self) -> str:
        return ttw__url_place(self.ttw__page)[1]

    def add_header(self: inout[Self], key: str, val: str) -> None:
        self.headers[key.capitalize()] = val

    def add_unredirected_header(self: inout[Self], key: str, val: str) -> None:
        self.unredirected_hdrs[key.capitalize()] = val

    def has_header(self, header_name: str) -> bool:
        return header_name in self.headers or header_name in self.unredirected_hdrs

    def get_header(self, header_name: str, default: str | None = None) -> str | None:
        if header_name in self.headers:
            return self.headers[header_name]
        found = self.unredirected_hdrs.get(header_name)
        return default if found is None else found

    def remove_header(self: inout[Self], header_name: str) -> None:
        if header_name in self.headers:
            del self.headers[header_name]
        if header_name in self.unredirected_hdrs:
            del self.unredirected_hdrs[header_name]

    def header_items(self) -> list[tuple[str, str]]:
        merged = dict(self.unredirected_hdrs)
        for key, value in self.headers.items():
            merged[key] = value
        return list(merged.items())

    def get_full_url(self) -> str:
        return self.full_url

    def get_method(self) -> str:
        if self.method is not None:
            return self.method
        return "GET" if self.data is None else "POST"


def ttw__url_copied(given: UrlRequest, data: bytes | None) -> UrlRequest:
    asked = given.get_method()
    usual = "GET" if given.data is None else "POST"
    made = UrlRequest(
        given.full_url,
        given.data,
        given.headers,
        given.origin_req_host,
        given.unverifiable,
        given.method if asked == usual else asked,
    )
    for key, value in given.unredirected_hdrs.items():
        made.add_unredirected_header(key, value)
    if data is not None:
        made.data = data
    return made
"""

HANDLING = r"""
def ttw__url_checks(context: ttw__SSLContext | None) -> tuple[bool, bool]:
    if context is None:
        return True, True
    return context.verify_mode != 0, context.check_hostname


class UrlHandler:
    def ttw__url_follows(self) -> bool:
        return False

    def ttw__url_next(
        self, request: UrlRequest, answer: ttw__HTTPResponse, seen: inout[dict[str, int]]
    ) -> UrlRequest | None:
        return None

    def ttw__url_reaches(self) -> bool:
        return False

    def ttw__url_proxy(self, scheme: str) -> str:
        return ""

    def ttw__url_checks(self) -> tuple[bool, bool] | None:
        return None

    def ttw__url_jar(self) -> int:
        return 0


def ttw__url_target(request: UrlRequest, answer: ttw__HTTPResponse, place: str) -> str:
    parts = ttw__urlparse(place)
    if parts.scheme not in ("http", "https", "ftp", ""):
        text = f"{answer.reason} - Redirection to url '{place}' is not allowed"
        raise UrllibHTTPError(place, answer.status, text, answer.headers, answer)
    path = "/" if parts.path == "" and parts.netloc != "" else parts.path
    whole = ttw__urlunparse((parts.scheme, parts.netloc, path, parts.params, parts.query, parts.fragment))
    quoted = "".join([c if "!" <= c <= "~" else f"%{ord(c):02X}" for c in whole])
    return ttw__urljoin(request.full_url, quoted)


class UrlRedirectHandler(UrlHandler):
    max_repeats = 4
    max_redirections = 10

    def ttw__url_follows(self) -> bool:
        return True

    def redirect_request(
        self,
        req: UrlRequest,
        fp: ttw__HTTPResponse,
        code: int,
        msg: str,
        headers: ttw__HTTPMessage,
        newurl: str,
    ) -> UrlRequest | None:
        asked = req.get_method()
        reads = code in (301, 302, 303, 307, 308) and asked in ("GET", "HEAD")
        if not reads and not (code in (301, 302, 303) and asked == "POST"):
            raise UrllibHTTPError(req.full_url, code, msg, headers, fp)
        kept = {
            key: value for key, value in req.headers.items() if key.lower() not in ("content-length", "content-type")
        }
        return UrlRequest(newurl.replace(" ", "%20"), None, kept, req.origin_req_host, True, $method)

    def ttw__url_next(
        self, request: UrlRequest, answer: ttw__HTTPResponse, seen: inout[dict[str, int]]
    ) -> UrlRequest | None:
        place = answer.headers.get("location")
        if place is None:
            place = answer.headers.get("uri")
        if place is None or answer.status not in (301, 302, 303, 307, 308):
            return None
        target = ttw__url_target(request, answer, place)
        following = self.redirect_request(request, answer, answer.status, answer.reason, answer.headers, target)
        if following is None:
            return None
        if len(seen) > 0 and (seen.get(target, 0) >= self.max_repeats or len(seen) >= self.max_redirections):
            text = "The HTTP server returned a redirect error that would lead to an infinite loop.\n"
            text += "The last 30x error message was:\n" + answer.reason
            raise UrllibHTTPError(request.full_url, answer.status, text, answer.headers, answer)
        seen[target] = seen.get(target, 0) + 1
        answer.close()
        return following


class UrlProxyHandler(UrlHandler):
    def __init__(self, proxies: dict[str, str] | None = None) -> None:
        self.ttw__named: bool = proxies is not None
        self.proxies: dict[str, str] = {}
        if proxies is not None:
            for scheme, url in proxies.items():
                self.proxies[scheme.lower()] = url

    def ttw__url_reaches(self) -> bool:
        return True

    def ttw__url_proxy(self, scheme: str) -> str:
        return self.proxies.get(scheme, "") if self.ttw__named else ttw__http_env(scheme + "_proxy")


class UrlHTTPHandler(UrlHandler):
    pass


class UrlChecks(UrlHandler):
    def __init__(self, checks: tuple[bool, bool]) -> None:
        self.ttw__checks: tuple[bool, bool] = checks

    def ttw__url_checks(self) -> tuple[bool, bool] | None:
        return self.ttw__checks


class UrlHTTPSHandler(UrlHandler):
    def __init__(self, *, context: own[ttw__SSLContext | None] = None) -> None:
        self.ttw__checks: tuple[bool, bool] = ttw__url_checks(context)

    def ttw__url_checks(self) -> tuple[bool, bool] | None:
        return self.ttw__checks


class UrlCookieHandler(UrlHandler):
    def __init__(self) -> None:
        self.ttw__jar: int = ttw__native_net_open_client(True, 3, "")

    def ttw__url_jar(self) -> int:
        return self.ttw__jar
"""

OPENING = r"""
class UrlOpener:
    def __init__(self, handlers: own[list[UrlHandler]]) -> None:
        self.handlers: list[UrlHandler] = handlers
        self.addheaders: list[tuple[str, str]] = [("User-agent", "Python-urllib/$version")]

    def open(
        self, fullurl: str, data: bytes | None = None, timeout: int | float | None = -1e308
    ) -> ttw__HTTPResponse:
        return self.ttw__open_request(UrlRequest(fullurl), data, timeout)

    def ttw__open_request(
        self, fullurl: UrlRequest, data: bytes | None = None, timeout: int | float | None = -1e308
    ) -> ttw__HTTPResponse:
        jar = max([handler.ttw__url_jar() for handler in self.handlers])
        client = ttw__native_net_open_client(True, 0, "") if jar == 0 else jar
        limit = ttw__urlopen_limit(timeout)
        try:
            for handler in self.handlers:
                checks = handler.ttw__url_checks()
                if checks is not None:
                    ttw__native_net_verify(client, checks[0])
                    ttw__native_net_names(client, checks[1])
                    break
            return ttw__url_answer(self, ttw__url_copied(fullurl, data), client, limit)
        finally:
            if jar == 0:
                ttw__native_net_close_client(client)


def ttw__url_method(method: str) -> None:
    for c in method:
        if c < " ":
            raise ValueError(f"method can't contain control characters. {method!r} (found at least {c!r})")


def ttw__url_headers(standing: list[tuple[str, str]], request: UrlRequest) -> str:
    given = dict(request.unredirected_hdrs)
    if request.data is not None and not request.has_header("Content-type"):
        given["Content-type"] = "application/x-www-form-urlencoded"
    for key, value in standing:
        name = key.capitalize()
        if name not in given and not request.has_header(name):
            given[name] = value
    for key, value in request.headers.items():
        $merged
    sent = {"Accept-Encoding": "identity"}
    for key, value in given.items():
        ttw__http_header(key.title(), value)
        sent[key.title()] = value
    sent["Connection"] = "close"
    return "".join([f"{ttw__http_packed(key)}: {ttw__http_packed(value)}\n" for key, value in sent.items()])


def ttw__url_broken(raw: HttpRaw) -> None:
    if raw.status != 0:
        _, fixed, size = raw.text.rpartition(", expected ")
        if fixed == "":
            raise ttw__IncompleteRead(raw.content)
        raise ttw__IncompleteRead(raw.content, int(size.rstrip(")")) - len(raw.content))
    if raw.text.startswith("Server disconnected"):
        raise ttw__RemoteDisconnected("Remote end closed connection without response")
    if raw.text.startswith("illegal status line"):
        raise ttw__BadStatusLine(raw.text)


def ttw__url_failed(raw: HttpRaw, scheme: str) -> None:
    if raw.error == 0:
        return
    if raw.error == 3:
        raise TimeoutError("timed out" if scheme == "http" else "The read operation timed out")
    if raw.error == 5:
        raise ConnectionResetError(raw.text)
    if raw.error == 7:
        ttw__url_broken(raw)
    raise UrllibURLError(raw.text)


def ttw__url_bypassed(place: str) -> bool:
    skipped = ttw__http_env("no_proxy")
    host, bare = place.lower(), ttw__url_portless(place)
    for part in skipped.split(","):
        name = part.strip().lstrip(".").lower()
        ended = "." + name
        if name != "" and (name == host or name == bare or host.endswith(ended) or bare.endswith(ended)):
            return True
    return skipped == "*"


def ttw__url_through(handlers: list[UrlHandler], client: int, scheme: str, place: str) -> None:
    proxy = ""
    if not ttw__url_bypassed(place):
        for handler in handlers:
            proxy = handler.ttw__url_proxy(scheme) or proxy
    why = ttw__http_through(client, scheme, proxy)
    if why != "":
        raise UrllibURLError(why)


def ttw__url_sized(asked: str, status: int, headers: ttw__HTTPMessage) -> bool:
    if asked == "HEAD" or status in (204, 304) or status < 200:
        return True
    return headers.get("transfer-encoding", "").lower() != "chunked" and headers.get("content-length", "").isdigit()


def ttw__url_plain(part: str) -> None:
    for c in part:
        if c <= " " or c == "\x7f":
            raise ttw__InvalidURL(f"URL can't contain control characters. {part!r} (found at least {c!r})")


def ttw__url_send(opener: UrlOpener, request: UrlRequest, client: int, limit: float) -> ttw__HTTPResponse:
    scheme = request.type
    if scheme not in ("http", "https"):
        raise UrllibURLError(f"unknown url type: {scheme}")
    if request.host == "":
        raise UrllibURLError("no host given")
    place = request.host
    ttw__url_plain(place[: place.rfind(":")] if place.rfind(":") > place.rfind("]") else place)
    asked = request.get_method()
    ttw__url_method(asked)
    ttw__url_plain(request.selector)
    headers = ttw__url_headers(opener.addheaders, request)
    ttw__url_through(opener.handlers, client, scheme, request.host)
    f"{asked} {request.selector} HTTP/1.1".encode("ascii")
    data = request.data
    body = b"" if data is None else data
    raw = ttw__http_send(client, asked, request.ttw__page, headers, "", body, (limit, limit), False, 0)
    ttw__url_failed(raw, scheme)
    shown = ttw__HTTPMessage(ttw__held=ttw__http_raw_pairs(raw.headers))
    sized = ttw__url_sized(asked, raw.status, shown)
    return ttw__HTTPResponse(
        ttw__status=raw.status,
        ttw__reason=raw.reason,
        ttw__headers=shown,
        ttw__content=raw.content,
        ttw__url=request.full_url,
        ttw__sized=sized,
    )


def ttw__url_following(
    handlers: list[UrlHandler], request: UrlRequest, answer: ttw__HTTPResponse, seen: inout[dict[str, int]]
) -> UrlRequest | None:
    for handler in handlers:
        following = handler.ttw__url_next(request, answer, seen)
        if following is not None:
            return following
    return None


def ttw__url_answer(opener: UrlOpener, first: own[UrlRequest], client: int, limit: float) -> ttw__HTTPResponse:
    request = first
    seen: dict[str, int] = {}
    while True:
        answer = ttw__url_send(opener, request, client, limit)
        if 200 <= answer.status < 300:
            return answer
        following = ttw__url_following(opener.handlers, request, answer, seen)
        if following is None:
            raise UrllibHTTPError(request.full_url, answer.status, answer.reason, answer.headers, answer)
        request = following


def ttw__url_opener(handlers: own[list[UrlHandler]]) -> UrlOpener:
    if not any(handler.ttw__url_follows() for handler in handlers):
        handlers.append(UrlRedirectHandler())
    if not any(handler.ttw__url_reaches() for handler in handlers):
        handlers.append(UrlProxyHandler())
    return UrlOpener(handlers)


def ttw__urlopen_limit(timeout: int | float | None) -> float:
    if timeout is not None and timeout == -1e308:
        return ttw__native_fs_sock_timeout()
    return ttw__http_limit(None if timeout is None else float(timeout))


def ttw__urlopen(
    url: str,
    data: bytes | None = None,
    timeout: int | float | None = -1e308,
    *,
    context: ttw__SSLContext | None = None,
) -> ttw__HTTPResponse:
    return ttw__urlopen_request(UrlRequest(url), data, timeout, context=context)


def ttw__urlopen_request(
    url: UrlRequest,
    data: bytes | None = None,
    timeout: int | float | None = -1e308,
    *,
    context: ttw__SSLContext | None = None,
) -> ttw__HTTPResponse:$installed
    return ttw__url_opener([UrlChecks(ttw__url_checks(context))]).ttw__open_request(url, data, timeout)
"""

INSTALLING = r"""
UrlInstalled: list[UrlOpener] = []


def ttw__url_install(opener: own[UrlOpener]) -> None:
    global UrlInstalled
    UrlInstalled.clear()
    UrlInstalled.append(opener)
"""

USES_INSTALLED = """
    if context is None and len(UrlInstalled) > 0:
        return UrlInstalled[0].ttw__open_request(url, data, timeout)"""


MAKES_FILE = "from tempfile import mkstemp as ttw__mkstemp"
RETRIEVING = r"""
def ttw__urlretrieve(
    url: str, filename: str | None = None, *, data: bytes | None = None
) -> tuple[str, ttw__HTTPMessage]:
    with ttw__urlopen(url, data) as answer:
        path = filename or ""
        if path == "":
            made, path = ttw__mkstemp()
            os.close(made)
        with open(path, "wb") as out:
            out.write(answer.read())
        return path, answer.headers
"""


def urllib_source(used: set[str]) -> str:
    installs = INSTALL in used
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    method = '"HEAD" if asked == "HEAD" else "GET"' if KEEPS_HEAD else "None"
    merged = "given[key] = value" if REDIRECTED_WINS else "given[key] = given.get(key, value)"
    return "\n".join(
        [
            IMPORTS,
            MAKES_FILE if RETRIEVE in used else "",
            ERRORS,
            REQUESTS,
            render(HANDLING, method=method),
            render(OPENING, version=version, merged=merged, installed=USES_INSTALLED if installs else ""),
            INSTALLING if installs else "",
            RETRIEVING if RETRIEVE in used else "",
        ]
    )
