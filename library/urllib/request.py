import os
import string
import tempfile
from collections.abc import Callable, Mapping
from typing import Self

from _http import HTTPMessage, HTTPResponse
from _sockets import default_limit, limit_told
from base64 import b64encode
from http.client import HTTPConnection, HTTPSConnection
from ssl import SSLContext, create_default_context
from typethon import borrow, inout, own
from urllib.error import ContentTooShortError, HTTPError, URLError
from urllib.parse import quote, unquote, urljoin, urlparse, urlunparse

__all__ = [
    "BaseHandler",
    "HTTPHandler",
    "HTTPRedirectHandler",
    "HTTPSHandler",
    "OpenerDirector",
    "ProxyHandler",
    "Request",
    "build_opener",
    "getproxies",
    "install_opener",
    "pathname2url",
    "proxy_bypass",
    "url2pathname",
    "urlopen",
    "urlretrieve",
]
__lacks__ = {
    "AbstractBasicAuthHandler": "send the login with the request: `req.add_header('Authorization', 'Basic ' + code)`",
    "AbstractDigestAuthHandler": "typethon has no digest login in `urllib.request`",
    "AbstractHTTPHandler": "extend `HTTPHandler` or `HTTPSHandler`",
    "CacheFTPHandler": "typethon opens http and https only",
    "DataHandler": "take the text after the comma and read it with `base64.b64decode` or `urllib.parse.unquote`",
    "FTPHandler": "typethon opens http and https only",
    "FancyURLopener": "write `urlopen(url)`",
    "FileHandler": "write `open(path, 'rb')`",
    "HTTPBasicAuthHandler": "send the login with the request: `req.add_header('Authorization', 'Basic ' + code)`",
    "HTTPCookieProcessor": "read `response.headers.get_all('Set-Cookie')` and send `Cookie` with the next request",
    "HTTPDefaultErrorHandler": "an answer that is not 2xx raises `HTTPError`, which holds the answer",
    "HTTPDigestAuthHandler": "typethon has no digest login in `urllib.request`",
    "HTTPErrorProcessor": "an answer that is not 2xx raises `HTTPError`, which holds the answer",
    "HTTPPasswordMgr": "send the login with the request: `req.add_header('Authorization', 'Basic ' + code)`",
    "HTTPPasswordMgrWithDefaultRealm": "send the login with the request: `req.add_header('Authorization', 'Basic ' + code)`",
    "HTTPPasswordMgrWithPriorAuth": "send the login with the request: `req.add_header('Authorization', 'Basic ' + code)`",
    "ProxyBasicAuthHandler": "write the login into the address of the proxy: `http://user:password@host:port`",
    "ProxyDigestAuthHandler": "write the login into the address of the proxy: `http://user:password@host:port`",
    "URLopener": "write `urlopen(url)`",
    "UnknownHandler": "an address that is not http or https raises `URLError`",
}

OMITTED = -1.5
REDIRECTS = (301, 302, 303, 307, 308)
ENDLESS = (
    "The HTTP server returned a redirect error that would lead to an infinite loop.\n"
    "The last 30x error message was:\n"
)


def scheme_in(url: str) -> str:
    scheme, colon, _ = url.partition(":")
    return scheme.lower() if colon and "/" not in scheme else ""


def place_in(page: str) -> tuple[str, str]:
    rest = page.partition(":")[2] if scheme_in(page) else page
    if not rest.startswith("//"):
        return "", rest
    place = rest[2:].partition("/")[0].partition("?")[0]
    path = rest[2 + len(place) :]
    return place, "/" + path if path and not path.startswith("/") else path


def split_page(url: str) -> tuple[str, str | None]:
    whole = url.strip()
    if whole.startswith("<") and whole.endswith(">"):
        whole = whole[1:-1].strip()
    if whole.startswith("URL:"):
        whole = whole[4:].strip()
    page, mark, fragment = whole.rpartition("#")
    return (page, fragment) if mark else (whole, None)


def portless(host: str) -> str:
    name, colon, port = host.rpartition(":")
    return name if colon and (port == "" or port.isdecimal()) else host


class Request:
    headers: dict[str, str]
    unredirected_hdrs: dict[str, str]
    origin_req_host: str
    unverifiable: bool
    method: str | None
    timeout: float | None
    fragment: str | None
    type: str
    host: str
    selector: str

    def __init__(
        self,
        url: str,
        data: bytes | None = None,
        headers: Mapping[str, str] = {},
        origin_req_host: str | None = None,
        unverifiable: bool = False,
        method: str | None = None,
    ) -> None:
        page, fragment = split_page(url)
        host, selector = place_in(page)
        self.__page: str = page
        self.fragment = fragment
        self.type = scheme_in(page)
        self.host = unquote(host)
        self.selector = selector
        self.__data: bytes | None = data
        self.__tunnel: str = ""
        self.headers = {key.capitalize(): value for key, value in headers.items()}
        self.unredirected_hdrs = {}
        self.origin_req_host = portless(host).lower() if origin_req_host is None else origin_req_host
        self.unverifiable = unverifiable
        self.method = method or None
        self.timeout = None
        if self.type == "":
            raise ValueError(f"unknown url type: {self.full_url!r}")

    @property
    def full_url(self) -> str:
        return f"{self.__page}#{self.fragment}" if self.fragment else self.__page

    @full_url.setter
    def full_url(self: inout[Self], url: str) -> None:
        page, fragment = split_page(url)
        host, selector = place_in(page)
        if scheme_in(page) == "":
            raise ValueError(f"unknown url type: {url!r}")
        self.__page = page
        self.fragment = fragment
        self.type = scheme_in(page)
        self.host = unquote(host)
        self.selector = selector

    @property
    def data(self) -> bytes | None:
        return self.__data

    @data.setter
    def data(self: inout[Self], data: bytes | None) -> None:
        if data != self.__data:
            self.__data = data
            self.remove_header("Content-length")

    def get_full_url(self) -> str:
        return self.full_url

    def get_method(self) -> str:
        return self.method or ("GET" if self.__data is None else "POST")

    def set_proxy(self: inout[Self], host: str, type: str) -> None:
        if self.type == "https" and self.__tunnel == "":
            self.__tunnel = self.host
        else:
            self.type = type
            self.selector = self.full_url
        self.host = host

    def has_proxy(self) -> bool:
        return self.selector == self.full_url

    @inner
    def tunnel(self) -> str:
        return self.__tunnel

    def add_header(self: inout[Self], key: str, val: str) -> None:
        self.headers[key.capitalize()] = val

    def add_unredirected_header(self: inout[Self], key: str, val: str) -> None:
        self.unredirected_hdrs[key.capitalize()] = val

    def has_header(self, header_name: str) -> bool:
        return header_name in self.headers or header_name in self.unredirected_hdrs

    def get_header(self, header_name: str) -> str | None:
        found = self.headers.get(header_name)
        return self.unredirected_hdrs.get(header_name) if found is None else found

    def get_header__2[D](self, header_name: str, default: own[D]) -> str | D:
        found = self.get_header(header_name)
        if found is None:
            return default
        return found

    def remove_header(self: inout[Self], header_name: str) -> None:
        self.headers.pop(header_name, None)
        self.unredirected_hdrs.pop(header_name, None)

    def header_items(self) -> list[tuple[str, str]]:
        return list({**self.unredirected_hdrs, **self.headers}.items())

    @inner
    def copied(self, data: bytes | None, timeout: float | None) -> Request:
        made = Request(
            self.full_url, self.__data, self.headers, self.origin_req_host, self.unverifiable, self.method
        )
        for key, value in self.unredirected_hdrs.items():
            made.unredirected_hdrs[key] = value
        if data is not None:
            made.data = data
        made.timeout = timeout
        return made


class BaseHandler:
    handler_order = 500

    @inner
    def asks(self, request: inout[Request]) -> None:
        pass

    @inner
    def leads(self, request: Request, answer: HTTPResponse) -> Request | None:
        return None

    @inner
    def context(self) -> SSLContext | None:
        return None

    @inner
    def kind(self) -> str:
        return ""


class HTTPRedirectHandler(BaseHandler):
    max_repeats = 4
    max_redirections = 10

    @inner
    def kind(self) -> str:
        return "redirect"

    def redirect_request(
        self, req: Request, fp: HTTPResponse, code: int, msg: str, headers: HTTPMessage, newurl: str
    ) -> Request | None:
        asked = req.get_method()
        reads = code in REDIRECTS and asked in ("GET", "HEAD")
        if not reads and not (code in (301, 302, 303) and asked == "POST"):
            raise Unfollowed(msg)
        kept = {
            key: value for key, value in req.headers.items() if key.lower() not in ("content-length", "content-type")
        }
        method = "HEAD" if asked == "HEAD" else "GET"
        return Request(newurl.replace(" ", "%20"), None, kept, req.origin_req_host, True, method)

    @inner
    def leads(self, request: Request, answer: HTTPResponse) -> Request | None:
        place = answer.headers.get("location") or answer.headers.get("uri")
        if place is None or answer.status not in REDIRECTS:
            return None
        parts = urlparse(place)
        if parts.scheme not in ("http", "https", "ftp", ""):
            raise Unfollowed(f"{answer.reason} - Redirection to url '{place}' is not allowed", place)
        path = "/" if not parts.path and parts.netloc else parts.path
        whole = urlunparse((parts.scheme, parts.netloc, path, parts.params, parts.query, parts.fragment))
        target = urljoin(request.full_url, quote(whole, string.punctuation, "iso-8859-1"))
        return self.redirect_request(request, answer, answer.status, answer.reason, answer.headers, target)


class Unfollowed(Exception):
    def __init__(self, text: str, url: str | None = None) -> None:
        super().__init__(text)
        self.text: str = text
        self.url: str | None = url


class HTTPHandler(BaseHandler):
    @inner
    def kind(self) -> str:
        return "http"


class HTTPSHandler(BaseHandler):
    def __init__(self, *, context: SSLContext | None = None, check_hostname: bool | None = None) -> None:
        made = create_default_context() if context is None else context
        if check_hostname is not None:
            made.check_hostname = check_hostname
        self.__context: SSLContext = made

    @inner
    def kind(self) -> str:
        return "https"

    @inner
    def context(self) -> SSLContext | None:
        return self.__context


def getproxies() -> dict[str, str]:
    found: dict[str, str] = {}
    known = [(name, os.environ[name]) for name in os.environ if name[-6:].lower() == "_proxy"]
    for name, value in known:
        if value:
            found[name[:-6].lower()] = value
    if "REQUEST_METHOD" in os.environ:
        found.pop("http", None)
    for name, value in known:
        if name.endswith("_proxy"):
            if value:
                found[name[:-6].lower()] = value
            else:
                found.pop(name[:-6].lower(), None)
    return found


def proxy_bypass(host: str) -> bool:
    skipped = getproxies().get("no", "")
    if skipped == "*":
        return True
    whole = host.lower()
    bare = portless(whole)
    for part in skipped.split(","):
        name = part.strip().lstrip(".").lower()
        if name and (name in (bare, whole) or bare.endswith("." + name) or whole.endswith("." + name)):
            return True
    return False


def proxy_parts(proxy: str) -> tuple[str, str, str]:
    scheme = scheme_in(proxy)
    rest = proxy.partition(":")[2] if scheme else ""
    authority = proxy
    if rest.startswith("/"):
        if not rest.startswith("//"):
            raise ValueError(f"proxy URL with no authority: {proxy!r}")
        end = rest.find("/", rest.find("@") if "@" in rest else 2)
        authority = rest[2:] if end < 0 else rest[2:end]
    else:
        scheme = ""
    login, _, host = authority.rpartition("@")
    return scheme, login, host


class ProxyHandler(BaseHandler):
    handler_order = 100
    proxies: dict[str, str]

    def __init__(self, proxies: dict[str, str] | None = None) -> None:
        self.proxies = getproxies() if proxies is None else dict(proxies)
        self.__known: dict[str, str] = {key.lower(): value for key, value in self.proxies.items()}

    @inner
    def kind(self) -> str:
        return "proxy"

    @inner
    def asks(self, request: inout[Request]) -> None:
        proxy = self.__known.get(request.type)
        if proxy is None or request.host and proxy_bypass(request.host):
            return
        scheme, login, host = proxy_parts(proxy)
        user, _, password = login.partition(":")
        if user and password:
            code = b64encode(f"{unquote(user)}:{unquote(password)}".encode()).decode("ascii")
            request.add_header("Proxy-authorization", f"Basic {code}")
        if scheme not in ("", "http", "https"):
            raise URLError(f"typethon reaches a proxy by http or https, not {scheme}")
        request.set_proxy(unquote(host), scheme or request.type)


class OpenerDirector:
    addheaders: list[tuple[str, str]]

    def __init__(self, handlers: own[list[BaseHandler]]) -> None:
        self.__handlers: list[BaseHandler] = handlers
        self.addheaders = [("User-agent", "Python-urllib/3.14")]

    def add_handler(self: inout[Self], handler: own[BaseHandler]) -> None:
        at = 0
        while at < len(self.__handlers) and self.__handlers[at].handler_order <= handler.handler_order:
            at += 1
        self.__handlers.insert(at, handler)

    def close(self) -> None:
        pass

    def open(
        self, fullurl: str | Request, data: bytes | None = None, timeout: int | float | None = OMITTED
    ) -> HTTPResponse:
        limit = default_limit() if timeout == OMITTED else limit_told(timeout)
        if isinstance(fullurl, Request):
            return self.answered(fullurl.copied(data, limit))
        made = Request(fullurl, data)
        made.timeout = limit
        return self.answered(made)

    @inner
    def answered(self, first: own[Request]) -> HTTPResponse:
        request = first
        seen: dict[str, int] = {}
        while True:
            answer = self.sent(request)
            if 200 <= answer.status < 300:
                return answer
            request = self.redirected(request, answer, seen)

    @inner
    def redirected(
        self, request: Request, answer: own[HTTPResponse], seen: inout[dict[str, int]]
    ) -> Request:
        code = answer.status
        try:
            following = self.next_after(request, answer)
            if following is not None and len(seen) > 0:
                self.must_end(seen, following.full_url, answer.reason)
        except Unfollowed as error:
            url = request.full_url if error.url is None else error.url
            raise HTTPError(url, code, error.text, raw_copy(answer.headers), answer) from None
        if following is None:
            raise HTTPError(request.full_url, code, answer.reason, raw_copy(answer.headers), answer)
        url = following.full_url
        seen[url] = seen.get(url, 0) + 1
        answer.read()
        answer.close()
        following.timeout = request.timeout
        return following

    @inner
    def next_after(self, request: Request, answer: HTTPResponse) -> Request | None:
        for handler in self.__handlers:
            found = handler.leads(request, answer)
            if found is not None:
                return found
        return None

    @inner
    def must_end(self, seen: dict[str, int], url: str, reason: str) -> None:
        repeats, most = 4, 10
        for handler in self.__handlers:
            if isinstance(handler, HTTPRedirectHandler):
                repeats, most = handler.max_repeats, handler.max_redirections
        if seen.get(url, 0) >= repeats or len(seen) >= most:
            raise Unfollowed(ENDLESS + reason)

    @inner
    def prepared(self, request: inout[Request]) -> None:
        if not request.host:
            raise URLError("no host given")
        data = request.data
        if data is not None:
            if not request.has_header("Content-type"):
                request.add_unredirected_header("Content-type", "application/x-www-form-urlencoded")
            if not request.has_header("Content-length") and not request.has_header("Transfer-encoding"):
                request.add_unredirected_header("Content-length", str(len(data)))
        if not request.has_header("Host"):
            named = place_in(request.selector)[0] if request.has_proxy() else request.host
            request.add_unredirected_header("Host", named)
        for name, value in self.addheaders:
            if not request.has_header(name.capitalize()):
                request.add_unredirected_header(name, value)

    @inner
    def sent(self, request: inout[Request]) -> HTTPResponse:
        if request.type not in ("http", "https"):
            raise URLError(f"unknown url type: {request.type}")
        self.prepared(request)
        context: SSLContext | None = None
        for handler in self.__handlers:
            handler.asks(request)
            context = handler.context() or context
        merged = {**request.unredirected_hdrs, **request.headers, "Connection": "close"}
        headers = {name.title(): value for name, value in merged.items()}
        if request.type == "https":
            secure = HTTPSConnection(request.host, timeout=request.timeout, context=context)
            return asked(secure, request, headers)
        return asked(HTTPConnection(request.host, timeout=request.timeout), request, headers)


def asked(connection: inout[HTTPConnection], request: Request, headers: inout[dict[str, str]]) -> HTTPResponse:
    through = request.tunnel()
    if through:
        login = headers.pop("Proxy-Authorization", None)
        connection.set_tunnel(through, headers={} if login is None else {"Proxy-Authorization": login})
    try:
        connection.request(
            request.get_method(),
            request.selector,
            request.data,
            headers,
            encode_chunked=request.has_header("Transfer-encoding"),
        )
    except OSError as error:
        raise URLError(error) from error
    answer = connection.getresponse()
    answer.came_from(request.full_url)
    connection.leave()
    return answer


def built(handlers: inout[list[BaseHandler]]) -> OpenerDirector:
    kinds = [handler.kind() for handler in handlers]
    made = OpenerDirector([])
    if "proxy" not in kinds:
        made.add_handler(ProxyHandler())
    if "redirect" not in kinds:
        made.add_handler(HTTPRedirectHandler())
    while len(handlers) > 0:
        made.add_handler(handlers.pop(0))
    return made


def build_opener(*handlers: own[BaseHandler]) -> OpenerDirector:
    given = handlers.own_items()
    return built(given)


INSTALLED: list[OpenerDirector] = []


def install_opener(opener: own[OpenerDirector]) -> None:
    global INSTALLED
    INSTALLED.clear()
    INSTALLED.append(opener)


def urlopen(
    url: str | Request,
    data: bytes | None = None,
    timeout: int | float | None = OMITTED,
    *,
    context: SSLContext | None = None,
) -> HTTPResponse:
    if context is None and len(INSTALLED) > 0:
        return INSTALLED[0].open(url, data, timeout)
    handlers: list[BaseHandler] = []
    if context is not None:
        handlers.append(HTTPSHandler(context=context))
    return built(handlers).open(url, data, timeout)


def urlretrieve(
    url: str,
    filename: AnyPath | None = None,
    reporthook: Callable[[int, int, int], None] | None = None,
    data: bytes | None = None,
) -> tuple[str, HTTPMessage]:
    with urlopen(url, data) as answer:
        headers = raw_copy(answer.headers)
        if filename is None:
            number, path = tempfile.mkstemp()
            os.close(number)
        else:
            path = fspath(filename)
        size = int(headers.get("Content-Length") or "-1")
        read = 0
        count = 0
        with open(path, "wb") as out:
            if reporthook is not None:
                reporthook(0, 8192, size)
            while len(block := answer.read(8192)) > 0:
                read += len(block)
                out.write(block)
                count += 1
                if reporthook is not None:
                    reporthook(count, 8192, size)
    if size >= 0 and read < size:
        raise ContentTooShortError(f"retrieval incomplete: got only {read} out of {size} bytes", (path, headers))
    return path, headers


def pathname2url(pathname: str) -> str:
    return ("//" if pathname.startswith("//") else "") + quote(pathname)


def url2pathname(url: str) -> str:
    path = url
    if path.startswith("//"):
        host, slash, rest = path[2:].partition("/")
        if host not in ("", "localhost"):
            raise URLError("file:// scheme is supported only on localhost")
        path = slash + rest
    return unquote(path)
