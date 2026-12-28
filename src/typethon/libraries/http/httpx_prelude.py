from typethon.libraries.http.digest_prelude import HTTPX_AUTH, HTTPX_SOURCE
from typethon.libraries.http.editions import HTTPX, HTTPX2, Edition
from typethon.libraries.http.prelude import render
from typethon.libraries.http.sessions_prelude import (
    HTTPX_COOKIES,
    HTTPX_HEADERS,
    cookies_class,
    session_headers_class,
)

EXCEPTIONS = (
    ("HTTPError", "Exception"),
    ("RequestError", "HTTPError"),
    ("TransportError", "RequestError"),
    ("TimeoutException", "TransportError"),
    ("ConnectTimeout", "TimeoutException"),
    ("ReadTimeout", "TimeoutException"),
    ("WriteTimeout", "TimeoutException"),
    ("PoolTimeout", "TimeoutException"),
    ("NetworkError", "TransportError"),
    ("ConnectError", "NetworkError"),
    ("ReadError", "NetworkError"),
    ("WriteError", "NetworkError"),
    ("CloseError", "NetworkError"),
    ("ProxyError", "TransportError"),
    ("ProtocolError", "TransportError"),
    ("LocalProtocolError", "ProtocolError"),
    ("RemoteProtocolError", "ProtocolError"),
    ("UnsupportedProtocol", "TransportError"),
    ("DecodingError", "RequestError"),
    ("TooManyRedirects", "RequestError"),
    ("InvalidURL", "Exception"),
    ("CookieConflict", "Exception"),
)
PREFIX = "Httpx"
STATUS_ERROR = "HTTPStatusError"
CLIENT = "HttpxClient"
ASYNC_CLIENT = "HttpxAsyncClient"
RESPONSE = "HttpxResponse"
HEADERS = "HttpxHeaders"
TIMEOUT = "HttpxTimeout"
VERBS = {
    "get": "GET",
    "head": "HEAD",
    "options": "OPTIONS",
    "delete": "DELETE",
    "post": "POST",
    "put": "PUT",
    "patch": "PATCH",
}
NEWER_VERBS = {**VERBS, "query": "QUERY"}
SENDING = ("post", "put", "patch", "query")
FUNCTION = "$httpx_"
BASIC_AUTH = "BasicAuth"
VERIFY = "$httpx_verify"
NAMES: dict[str, str] = {
    "AsyncClient": ASYNC_CLIENT,
    "Client": CLIENT,
    "Response": RESPONSE,
    "Headers": HEADERS,
    "Cookies": HTTPX_COOKIES,
    "Timeout": TIMEOUT,
    BASIC_AUTH: HTTPX_AUTH,
    "DigestAuth": HTTPX_AUTH,
    "request": FUNCTION + "request",
    "stream": FUNCTION + "stream",
    **{name: PREFIX + name for name in (STATUS_ERROR, *(name for name, _ in EXCEPTIONS))},
    **{verb: FUNCTION + verb for verb in VERBS},
}
ASYNC_NAMES = (ASYNC_CLIENT,)
NEWER_NAMES = {**NAMES, "query": FUNCTION + "query"}
SHOWN = {
    edition.library: {made: f"{edition.library}.{name}" for name, made in names.items()}
    for edition, names in ((HTTPX, NAMES), (HTTPX2, NEWER_NAMES))
}

HEADERS_CLASS = r"""
class $cls:
    def __init__(self, pairs: own[list[tuple[str, str]]]) -> None:
        self.ttw__pairs: list[tuple[str, str]] = pairs

    def keys(self) -> list[str]:
        names: list[str] = []
        seen: list[str] = []
        for name, value in self.ttw__pairs:
            if name.lower() not in seen:
                seen.append(name.lower())
                names.append(name)
        return names

    def get(self, key: str, default: str | None = None) -> str | None:
        lowered = key.lower()
        found = [value for name, value in self.ttw__pairs if name.lower() == lowered]
        if len(found) == 0:
            return default
        return ", ".join(found)

    def ttw__get_or(self, key: str, default: str) -> str:
        found = self.get(key)
        return default if found is None else found

    def __getitem__(self, key: str) -> str:
        lowered = key.lower()
        found = [value for name, value in self.ttw__pairs if name.lower() == lowered]
        if len(found) == 0:
            raise KeyError(key)
        return ", ".join(found)

    def __contains__(self, key: str) -> bool:
        lowered = key.lower()
        return len([name for name, value in self.ttw__pairs if name.lower() == lowered]) > 0

    def __len__(self) -> int:
        return $count

    def __iter__(self) -> Iterator[str]:
        for name in self.keys():
            yield name

    def values(self) -> list[str]:
        return [self[name] for name in self.keys()]

    def items(self) -> list[tuple[str, str]]:
        return [(name, self[name]) for name in self.keys()]

    def multi_items(self) -> list[tuple[str, str]]:
        return [(name, value) for name, value in self.ttw__pairs]

    def __repr__(self) -> str:
$shown
"""

OUTSIDE_RESPONSE = """
def $made(owner, given):
    import importlib

    library, method, url, status, reason, pairs, content = given
    httpx = importlib.import_module(library)
    headers = [(name.encode("latin-1"), value.encode("latin-1")) for name, value in pairs]
    request = httpx.Request(method, url)
    shown = {"http_version": b"HTTP/1.1", "reason_phrase": reason.encode("ascii", "ignore")}
    r = httpx.Response(status, headers=headers, stream=httpx.ByteStream(content), request=request, extensions=shown)
    r._content = content
    r.is_stream_consumed = r.is_closed = True
    owner.request = request
    return r
"""
RESPONSE_CLASS = r"""
class HttpxResponse:
    def __init__(
        self,
        *,
        ttw__status_code: int,
        ttw__reason_phrase: str,
        ttw__headers: HttpxHeaders,
        ttw__content: bytes,
        ttw__url: str,
        ttw__cookies: HttpxCookies,
        ttw__method: str,
    ) -> None:
        self.status_code: int = ttw__status_code
        self.reason_phrase: str = ttw__reason_phrase
        self.headers: HttpxHeaders = ttw__headers
        self.content: bytes = ttw__content
        self.url: str = ttw__url
        self.cookies: HttpxCookies = ttw__cookies
        self.ttw__method: str = ttw__method

    def ttw__outside(self) -> tuple[str, str, str, int, str, list[tuple[str, str]], bytes]:
        items = self.headers.multi_items()
        return "$library", self.ttw__method, self.url, self.status_code, self.reason_phrase, items, self.content

    def read(self) -> bytes:
        return self.content

    def close(self) -> None:
        return None

    def iter_bytes(self, chunk_size: int | None = None) -> Iterator[bytes]:
        size = max(len(self.content), 1) if chunk_size is None else chunk_size
        for start in range(0, len(self.content), size):
            yield self.content[start : start + size]

    def iter_text(self) -> Iterator[str]:
        if self.text != "":
            yield self.text

    def iter_lines(self$limited) -> Iterator[str]:
        for line in $lines:
            yield line

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None

    @property
    def http_version(self) -> str:
        return "HTTP/1.1"

    @property
    def encoding(self) -> str:
        kind = self.headers.ttw__get_or("content-type", "")
        charset = ttw__HttpxMessage(ttw__held=[("Content-Type", kind)]).ttw__charset() or ""
        if $undecoded:
            return "utf-8"
        return charset

    @property
    def text(self) -> str:
        return ttw__http_text(self.content, self.encoding)

    def json(self) -> Any:
        return ttw__http_json(self.content)

    @property
    def is_informational(self) -> bool:
        return 100 <= self.status_code < 200

    @property
    def is_success(self) -> bool:
        return 200 <= self.status_code < 300

    @property
    def is_redirect(self) -> bool:
        return 300 <= self.status_code < 400

    @property
    def is_client_error(self) -> bool:
        return 400 <= self.status_code < 500

    @property
    def is_server_error(self) -> bool:
        return 500 <= self.status_code < 600

    @property
    def is_error(self) -> bool:
        return 400 <= self.status_code < 600

    @property
    def has_redirect_location(self) -> bool:
        return self.status_code in (301, 302, 303, 307, 308) and "location" in self.headers

    def raise_for_status(self) -> "HttpxResponse":
        if self.is_success:
            return self
        message = f"{ttw__httpx_kind(self.status_code)} '{self.status_code} {self.reason_phrase}' for url '{self.url}'"
        location = self.headers.get("location")
        if location is not None and self.has_redirect_location:
            message += f"\nRedirect location: '{location}'"
        message += "\nFor more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/"
        raise HttpxHTTPStatusError(message + str(self.status_code), self)

    def __repr__(self) -> str:
        return f"<Response [{self.status_code} {self.reason_phrase}]>"


def ttw__httpx_kind(status: int) -> str:
    if 100 <= status < 200:
        return "Informational response"
    if 300 <= status < 400:
        return "Redirect response"
    if 400 <= status < 500:
        return "Client error"
    if 500 <= status < 600:
        return "Server error"
    return "Invalid status code"
"""

EXCEPTION_CLASS = """
class $name($base):
    pass
"""

STATUS_CLASS = """
class HttpxHTTPStatusError(HttpxHTTPError):
    def __init__(self, message: str, response: HttpxResponse) -> None:
        super().__init__(message)
        self.response: HttpxResponse = response
"""

SHARED_TYPES = """
def ttw__httpx_type(file: str) -> str | None:
    return mimetypes.guess_type(file)[0]
"""
OWN_TYPES = """
def ttw__httpx_type(file: str) -> str | None:
    types = mimetypes.MimeTypes()
    types.ttw__read_known()
    return types.guess_type(file)[0]
"""
RAISING = r"""
def ttw__httpx_raise(raw: HttpRaw) -> None:
    if raw.error == 0:
        return
    if raw.error == 1 or raw.error == 13:
        raise HttpxConnectError(raw.text)
    if raw.error == 2:
        raise HttpxConnectTimeout(raw.text)
    if raw.error == 3:
        raise HttpxReadTimeout(raw.text)
    if raw.error == 4:
        raise HttpxWriteTimeout(raw.text)
    if raw.error == 5:
        raise HttpxReadError(raw.text)
    if raw.error == 6:
        raise HttpxWriteError(raw.text)
    if raw.error == 7:
        raise HttpxRemoteProtocolError(raw.text)
    if raw.error == 8:
        raise HttpxTooManyRedirects(raw.text)
    if raw.error == 9:
        raise HttpxUnsupportedProtocol(raw.text)
    if raw.error == 10:
        raise HttpxInvalidURL(raw.text)
    if raw.error == 11:
        raise HttpxDecodingError(raw.text)
    if raw.error == 14:
        raise HttpxProxyError(raw.text)
    if raw.error == 15:
        raise HttpxLocalProtocolError(f"Illegal header value {ttw__http_unpacked(raw.text).encode('ascii')!r}")
    raise RuntimeError(raw.text)


def ttw__httpx_jar(cookies: dict[str, str] | None) -> str:
    jar = ttw__http_jar(cookies)
    ttw__http_cookie(jar).encode("ascii")
    return jar


def ttw__httpx_check(method: str, headers: str) -> None:
    pairs = ttw__http_given(headers)
    for name, value in pairs:
        name.encode("ascii")
        $encoded
    for name, value in pairs:
        if not ttw__http_token(name):
            raise HttpxLocalProtocolError(f"Illegal header name {name.encode()!r}")
        if ttw__http_breaks(value) or "\0" in value or "\f" in value or "\v" in value or value.strip(" \t") != value:
            raise HttpxLocalProtocolError(f"Illegal header value {value.encode()!r}")
    if not ttw__http_token(method):
        raise HttpxLocalProtocolError("Illegal method characters")


def ttw__httpx_response(raw: HttpRaw) -> HttpxResponse:
    ttw__httpx_raise(raw)
    headers = HttpxHeaders(ttw__http_pairs_of(raw.headers))
    return HttpxResponse(
        ttw__status_code=raw.status,
        ttw__reason_phrase=raw.reason,
        ttw__headers=headers,
        ttw__content=raw.content,
        ttw__url=raw.url,
        ttw__cookies=HttpxCookies(ttw__handle=0, ttw__blob=raw.cookies),
        ttw__method=raw.method,
    )


class HttpxTimeout:
    def __init__(
        self,
        timeout: int | float | None = -1e308,
        *,
        connect: int | float | None = -1e308,
        read: int | float | None = -1e308,
        write: int | float | None = -1e308,
        pool: int | float | None = -1e308,
    ) -> None:
        self.connect: float | None = ttw__httpx_limit(connect, timeout)
        self.read: float | None = ttw__httpx_limit(read, timeout)
        self.write: float | None = ttw__httpx_limit(write, timeout)
        self.pool: float | None = ttw__httpx_limit(pool, timeout)

    def __repr__(self) -> str:
        if self.connect == self.read == self.write == self.pool:
            return f"Timeout(timeout={self.connect})"
        return f"Timeout(connect={self.connect}, read={self.read}, write={self.write}, pool={self.pool})"


def ttw__httpx_limit(given: int | float | None, default: int | float | None) -> float | None:
    if given is None:
        return None
    if given != -1e308:
        return float(given)
    if default is None:
        return None
    if default == -1e308:
        raise ValueError("$library.Timeout must either include a default, or set all four parameters explicitly.")
    return float(default)


def ttw__httpx_waits(given: int | float | HttpxTimeout | None, default: tuple[float, float]) -> tuple[float, float]:
    if given is None:
        return -1.0, -1.0
    if isinstance(given, HttpxTimeout):
        return ttw__http_limit(given.connect), ttw__http_limit(given.read)
    limit = float(given)
    return default if limit == -1e308 else (ttw__http_limit(limit), ttw__http_limit(limit))


def ttw__httpx_base(url: str) -> str:
    scheme, mark, rest = url.partition("://")
    if mark == "":
        return url
    place, slash, path = rest.partition("/")
    usual = {"http": ":80", "https": ":443"}.get(scheme.lower(), ":")
    user, at, host = place.rpartition("@")
    base = scheme.lower() + mark + user + at + host.lower().removesuffix(usual) + slash + path.replace(" ", "%20")
    return base if slash == "" or base.endswith("/") else base + "/"


def ttw__httpx_shown(pairs: list[tuple[str, str]]) -> str:
    shown: list[tuple[str, str]] = []
    for name, value in pairs:
        shown.append((name, "[secure]" if name in ("authorization", "proxy-authorization") else value))
    merged = dict(shown)
    return f"Headers({merged!r})" if len(merged) == len(shown) else f"Headers({shown!r})"


def ttw__httpx_params(held: str, params: Any | None) -> Any | None:
    if held in ("", "{}"):
        return copy.deepcopy(params)
    merged = ttw__json_loads(held)
    if params is not None:
        for key, value in params.items():
            merged[key] = copy.deepcopy(value)
    return merged


def ttw__httpx_page(url: str, params: Any | None) -> str:
    if params is None:
        return url
    page, mark, fragment = url.partition("#")
    return page.partition("?")[0] + mark + fragment


def ttw__httpx_quoted(text: str) -> str:
    doubled = text.replace("\\", "\\\\")
    return "".join([f"%{ord(c):02X}" if c < " " and c != "\x1b" else c for c in doubled])


def ttw__httpx_form(data: Any | None, files: list[HttpPart] | None) -> tuple[bytes, str]:
    if files is None or len(files) == 0:
        return b"", ""
    parts: list[HttpPart] = []
    for part in files:
        file, kind = "upload" if part.file == "\1" else part.file or "\0", part.kind
        if kind == "" and file != "\0":
            kind = ttw__httpx_type(file) or "application/octet-stream"
        shown = file if file == "\0" else ttw__httpx_quoted(file)
        parts.append(HttpPart(ttw__httpx_quoted(part.name), shown, part.content, $kind))
    fields = [(ttw__httpx_quoted(name), value) for name, value in ttw__http_json_pairs(data)]
    return ttw__http_multipart(fields, parts)


def ttw__httpx_through(client: int, url: str, proxy: str, trusted: bool) -> None:
    for scheme in ("http", "https"):
        given = proxy
        if given == "" and trusted:
            given = $found
        if given.startswith("socks"):
            raise ImportError(
                "Using SOCKS proxy, but the 'socksio' package is not installed. "
                "Make sure to install httpx using `pip install httpx[socks]`."
            )
        problem = ttw__http_through(client, scheme, given)
        if problem != "":
            raise HttpxProxyError(problem)


def ttw__httpx_defaults() -> str:
    return "Accept: */*\nAccept-Encoding: gzip, deflate\nConnection: keep-alive\nUser-Agent: $agent\n"


def ttw__http_flag(given: bool | None, default: bool) -> bool:
    if given is None:
        return default
    return given
"""

CLIENT_CLASS = r"""
class $cls:
    def __init__(
        self,
        base_url: str = "",
        timeout: int | float | HttpxTimeout | None = 5.0,
        headers: dict[str, str] | None = None,
        auth: HttpxDigestAuth | None = None,
        follow_redirects: bool = False,
        verify: tuple[bool, bool] = (True, True),
        max_redirects: int = 20,
        cookies: dict[str, str] | None = None,
        params: Any | None = None,
        proxy: str | None = None,
        trust_env: bool = True,
    ) -> None:
        self.ttw__handle: int = ttw__native_net_open_client(verify[0], $style, ttw__httpx_jar(cookies))
        ttw__native_net_names(self.ttw__handle, verify[1])
        ttw__native_net_note(self.ttw__handle, 0, ttw__http_merge(ttw__httpx_defaults(), headers))
        ttw__native_net_note(self.ttw__handle, 2, "" if params is None else params.ttw__text)
        self.ttw__signer: HttpxDigestAuth | None = auth
        self.base_url: str = ttw__httpx_base(base_url)
        self.ttw__proxy: str = proxy or ""
        self.ttw__trusted: bool = trust_env
        self.ttw__waits: tuple[float, float] = ttw__httpx_waits(timeout, (5.0, 5.0))
        self.ttw__follow: bool = follow_redirects
        self.max_redirects: int = max_redirects

    @property
    def headers(self) -> HttpxSessionHeaders:
        return HttpxSessionHeaders(ttw__handle=self.ttw__handle)

    @headers.setter
    def headers(self, value: dict[str, str]) -> None:
        ttw__native_net_note(self.ttw__handle, 0, ttw__http_merge(ttw__httpx_defaults(), value))

    @property
    def cookies(self) -> HttpxCookies:
        return HttpxCookies(ttw__handle=self.ttw__handle, ttw__blob="")

    @property
    def is_closed(self) -> bool:
        return ttw__native_net_closed(self.ttw__handle)

    ${async}def request(
        self,
        method: str,
        url: str,
        *,
        params: Any | None = None,
        headers: dict[str, str] | None = None,
        auth: HttpxDigestAuth | None = None,
        json: Any | None = None,
        data: Any | None = None,
        files: list[HttpPart] | None = None,
        content: bytes | str | None = None,
        cookies: dict[str, str] | None = None,
        follow_redirects: bool | None = None,
        timeout: int | float | HttpxTimeout | None = -1e308,
    ) -> HttpxResponse:
        unfit = ttw__http_unfit(json)
        if unfit != "":
            raise ValueError(unfit)
        shared = ttw__native_net_noted(self.ttw__handle, 0)
        asked = ttw__httpx_params(ttw__native_net_noted(self.ttw__handle, 2), params)
        page = ttw__httpx_page(url, asked)
        form, kind = ttw__httpx_form(data, files)
        if kind == "":
            prepared = ttw__http_prepare(self.base_url, page, shared, headers, asked, json, data, content, False)
        else:
            prepared = ttw__http_prepare(self.base_url, page, shared, headers, asked, None, None, form, False)
            prepared.headers = ttw__http_with(prepared.headers, "Content-Type", kind)
        signer: HttpxDigestAuth | None = self.ttw__signer if auth is None else auth
        name = method.upper()
        login = "" if signer is None else signer.ttw__first(self.ttw__handle, name, prepared.url)
        if login != "":
            prepared.headers = ttw__http_put(prepared.headers, "Authorization", login)
        jar = ttw__httpx_jar(cookies)
        ttw__httpx_check(name, prepared.headers)
        waits = ttw__httpx_waits(timeout, self.ttw__waits)
        ttw__httpx_through(self.ttw__handle, prepared.url, self.ttw__proxy, self.ttw__trusted)
        follow = ttw__http_flag(follow_redirects, self.ttw__follow)
        raw = $await self.ttw__sent(name, prepared, jar, waits, follow)
        login = "" if signer is None else signer.ttw__again(self.ttw__handle, name, prepared.url, raw)
        if login != "":
            prepared.headers = ttw__http_put(prepared.headers, "Authorization", login)
            ttw__httpx_check(name, prepared.headers)
            raw = $await self.ttw__sent(name, prepared, jar, waits, follow)
        return ttw__httpx_response(raw)

    ${async}def ttw__sent(
        self, method: str, prepared: HttpPrepared, jar: str, waits: tuple[float, float], follow: bool
    ) -> HttpRaw:
        return $await ttw__http_$send(
            self.ttw__handle,
            method,
            prepared.url,
            prepared.headers,
            jar,
            prepared.body,
            waits,
            follow,
            self.max_redirects,
        )

$verbs
$context
"""

BODYLESS_VERB = r"""
    ${async}def $verb(
        self,
        url: str,
        *,
        params: Any | None = None,
        headers: dict[str, str] | None = None,
        auth: HttpxDigestAuth | None = None,
        cookies: dict[str, str] | None = None,
        follow_redirects: bool | None = None,
        timeout: int | float | HttpxTimeout | None = -1e308,
    ) -> HttpxResponse:
        return $await self.request(
            "$method",
            url,
            params=params,
            headers=headers,
            auth=auth,
            cookies=cookies,
            follow_redirects=follow_redirects,
            timeout=timeout,
        )
"""

SENDING_VERB = r"""
    ${async}def $verb(
        self,
        url: str,
        *,
        content: bytes | str | None = None,
        data: Any | None = None,
        files: list[HttpPart] | None = None,
        json: Any | None = None,
        params: Any | None = None,
        headers: dict[str, str] | None = None,
        auth: HttpxDigestAuth | None = None,
        cookies: dict[str, str] | None = None,
        follow_redirects: bool | None = None,
        timeout: int | float | HttpxTimeout | None = -1e308,
    ) -> HttpxResponse:
        return $await self.request(
            "$method",
            url,
            params=params,
            headers=headers,
            auth=auth,
            json=json,
            data=data,
            files=files,
            content=content,
            cookies=cookies,
            follow_redirects=follow_redirects,
            timeout=timeout,
        )
"""

SYNC_CONTEXT = r"""
    def close(self) -> None:
        ttw__native_net_close_client(self.ttw__handle)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        ttw__native_net_close_client(self.ttw__handle)
"""

ASYNC_CONTEXT = r"""
    async def aclose(self) -> None:
        ttw__native_net_close_client(self.ttw__handle)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        ttw__native_net_close_client(self.ttw__handle)
"""

BODYLESS_FUNCTION = r"""
def ttw__httpx_$verb(
    url: str,
    *,
    params: Any | None = None,
    headers: dict[str, str] | None = None,
    auth: HttpxDigestAuth | None = None,
    cookies: dict[str, str] | None = None,
    follow_redirects: bool = False,
    timeout: int | float | HttpxTimeout | None = 5.0,
    verify: tuple[bool, bool] = (True, True),
    proxy: str | None = None,
) -> HttpxResponse:
    client = HttpxClient(
        timeout=timeout, follow_redirects=follow_redirects, verify=verify, cookies=cookies, proxy=proxy
    )
    try:
        return client.$verb(url, params=params, headers=headers, auth=auth)
    finally:
        client.close()
"""

SENDING_FUNCTION = r"""
def ttw__httpx_$verb(
    url: str,
    *,
    content: bytes | str | None = None,
    data: Any | None = None,
    files: list[HttpPart] | None = None,
    json: Any | None = None,
    params: Any | None = None,
    headers: dict[str, str] | None = None,
    auth: HttpxDigestAuth | None = None,
    cookies: dict[str, str] | None = None,
    follow_redirects: bool = False,
    timeout: int | float | HttpxTimeout | None = 5.0,
    verify: tuple[bool, bool] = (True, True),
    proxy: str | None = None,
) -> HttpxResponse:
    client = HttpxClient(
        timeout=timeout, follow_redirects=follow_redirects, verify=verify, cookies=cookies, proxy=proxy
    )
    try:
        return client.$verb(
            url, content=content, data=data, files=files, json=json, params=params, headers=headers, auth=auth
        )
    finally:
        client.close()
"""

REQUEST_FUNCTION = r"""
def ttw__httpx_request(
    method: str,
    url: str,
    *,
    params: Any | None = None,
    headers: dict[str, str] | None = None,
    auth: HttpxDigestAuth | None = None,
    json: Any | None = None,
    data: Any | None = None,
    files: list[HttpPart] | None = None,
    content: bytes | str | None = None,
    cookies: dict[str, str] | None = None,
    follow_redirects: bool = False,
    timeout: int | float | HttpxTimeout | None = 5.0,
    verify: tuple[bool, bool] = (True, True),
    proxy: str | None = None,
) -> HttpxResponse:
    client = HttpxClient(
        timeout=timeout, follow_redirects=follow_redirects, verify=verify, cookies=cookies, proxy=proxy
    )
    try:
        return client.request(
            method,
            url,
            params=params,
            headers=headers,
            auth=auth,
            json=json,
            data=data,
            files=files,
            content=content,
        )
    finally:
        client.close()
"""


STREAM = r"""
    def stream(
        self,
        method: str,
        url: str,
        *,
        params: Any | None = None,
        headers: dict[str, str] | None = None,
        auth: HttpxDigestAuth | None = None,
        json: Any | None = None,
        data: Any | None = None,
        files: list[HttpPart] | None = None,
        content: bytes | str | None = None,
        timeout: int | float | HttpxTimeout | None = -1e308,
        follow_redirects: bool | None = None,
    ) -> HttpxResponse:
        return self.request(
            method,
            url,
            params=params,
            headers=headers,
            auth=auth,
            json=json,
            data=data,
            files=files,
            content=content,
            timeout=timeout,
            follow_redirects=follow_redirects,
        )
"""


VERIFYING = r"""
from ssl import SSLContext as ttw__SSLContext


def ttw__httpx_verify(verify: bool) -> tuple[bool, bool]:
    return verify, True


def ttw__httpx_verify_context(verify: ttw__SSLContext) -> tuple[bool, bool]:
    return verify.verify_mode != 0, verify.check_hostname
"""


def waits(asynchronous: bool) -> dict[str, str]:
    return {"async": "async " if asynchronous else "", "await": "await " if asynchronous else ""}


def verbs(asynchronous: bool, methods: dict[str, str]) -> str:
    return "".join(
        render(SENDING_VERB if verb in SENDING else BODYLESS_VERB, verb=verb, method=method, **waits(asynchronous))
        for verb, method in methods.items()
    )


def client_class(asynchronous: bool, edition: Edition) -> str:
    return render(
        CLIENT_CLASS,
        cls=ASYNC_CLIENT if asynchronous else CLIENT,
        send="asend" if asynchronous else "send",
        verbs=verbs(asynchronous, verbs_of(edition)),
        context=ASYNC_CONTEXT if asynchronous else SYNC_CONTEXT + STREAM,
        style=edition.forms["style"],
        **waits(asynchronous),
    )


def verbs_of(edition: Edition) -> dict[str, str]:
    return NEWER_VERBS if edition is HTTPX2 else VERBS


def functions(methods: dict[str, str]) -> str:
    streamed = REQUEST_FUNCTION.replace("httpx_request(", "httpx_stream(")
    parts = [render(SENDING_FUNCTION if verb in SENDING else BODYLESS_FUNCTION, verb=verb) for verb in methods]
    return "".join([*parts, REQUEST_FUNCTION, streamed])


def headers_class() -> str:
    shown = "        return ttw__httpx_shown(self.multi_items())"
    return render(HEADERS_CLASS, cls=HEADERS, count="len(self.ttw__pairs)", shown=shown)


def exception_classes() -> str:
    return "".join(
        render(EXCEPTION_CLASS, name=PREFIX + name, base=base if base == "Exception" else PREFIX + base)
        for name, base in EXCEPTIONS
    )


def source(edition: Edition, asynchronous: bool, checked: bool, adds_types: bool) -> str:
    parts = [
        "import mimetypes\nfrom http.client import HTTPMessage as ttw__HttpxMessage\n",
        headers_class(),
        session_headers_class(HTTPX_HEADERS),
        cookies_class(HTTPX_COOKIES),
        render(RESPONSE_CLASS, **edition.forms),
        exception_classes(),
        STATUS_CLASS,
        SHARED_TYPES if adds_types else OWN_TYPES,
        render(RAISING, **edition.forms),
        render(HTTPX_SOURCE, **edition.forms),
        edition.added,
        client_class(False, edition),
    ]
    if asynchronous:
        parts.append(client_class(True, edition))
    if checked:
        parts.append(VERIFYING)
    return "\n".join([*parts, functions(verbs_of(edition))])
