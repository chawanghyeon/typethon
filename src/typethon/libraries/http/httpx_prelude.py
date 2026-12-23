from typethon.libraries.http.prelude import render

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
    ("ProtocolError", "TransportError"),
    ("LocalProtocolError", "ProtocolError"),
    ("RemoteProtocolError", "ProtocolError"),
    ("UnsupportedProtocol", "TransportError"),
    ("DecodingError", "RequestError"),
    ("TooManyRedirects", "RequestError"),
    ("InvalidURL", "Exception"),
)
STATUS_ERROR = "HTTPStatusError"
CLIENT = "HttpxClient"
ASYNC_CLIENT = "HttpxAsyncClient"
RESPONSE = "HttpxResponse"
HEADERS = "HttpxHeaders"
VERBS = {
    "get": "GET",
    "head": "HEAD",
    "options": "OPTIONS",
    "delete": "DELETE",
    "post": "POST",
    "put": "PUT",
    "patch": "PATCH",
}
SENDING = ("post", "put", "patch")
FUNCTION = "$httpx_"
NAMES: dict[str, str] = {
    "AsyncClient": ASYNC_CLIENT,
    "Client": CLIENT,
    "Response": RESPONSE,
    "Headers": HEADERS,
    STATUS_ERROR: STATUS_ERROR,
    "request": FUNCTION + "request",
    **{name: name for name, _ in EXCEPTIONS},
    **{verb: FUNCTION + verb for verb in VERBS},
}
ASYNC_NAMES = (ASYNC_CLIENT,)
SUPPORTED = (
    "AsyncClient, Client, Response, Headers, get, post, put, patch, delete, head, options, request, "
    + ", ".join([STATUS_ERROR, *(name for name, _ in EXCEPTIONS)])
)
CLASS_NAMES = (CLIENT, ASYNC_CLIENT, RESPONSE, HEADERS, STATUS_ERROR, *(name for name, _ in EXCEPTIONS))

HEADERS_CLASS = r"""
class $cls:
    def __init__(self, pairs: own[list[tuple[str, str]]]) -> None:
        self.pairs: list[tuple[str, str]] = pairs

    def keys(self) -> list[str]:
        names: list[str] = []
        seen: list[str] = []
        for name, value in self.pairs:
            if name.lower() not in seen:
                seen.append(name.lower())
                names.append(name)
        return names

    def get(self, key: str, default: str | None = None) -> str | None:
        lowered = key.lower()
        found = [value for name, value in self.pairs if name.lower() == lowered]
        if len(found) == 0:
            return default
        return ", ".join(found)

    def get_or(self, key: str, default: str) -> str:
        found = self.get(key)
        return default if found is None else found

    def __getitem__(self, key: str) -> str:
        lowered = key.lower()
        found = [value for name, value in self.pairs if name.lower() == lowered]
        if len(found) == 0:
            raise KeyError(key)
        return ", ".join(found)

    def __contains__(self, key: str) -> bool:
        lowered = key.lower()
        return len([name for name, value in self.pairs if name.lower() == lowered]) > 0

    def __len__(self) -> int:
        return len(self.keys())

    def __iter__(self) -> Iterator[str]:
        for name in self.keys():
            yield name

    def values(self) -> list[str]:
        return [self[name] for name in self.keys()]

    def items(self) -> list[tuple[str, str]]:
        return [(name, self[name]) for name in self.keys()]

    def multi_items(self) -> list[tuple[str, str]]:
        return [(name, value) for name, value in self.pairs]

    def __repr__(self) -> str:
        merged: dict[str, str] = {}
        for name in self.keys():
            merged[name] = self[name]
        return f"$open{merged!r}$close"
"""

RESPONSE_CLASS = r"""
class HttpxResponse:
    def __init__(self, status_code: int, reason_phrase: str, headers: HttpxHeaders, content: bytes, url: str) -> None:
        self.status_code: int = status_code
        self.reason_phrase: str = reason_phrase
        self.headers: HttpxHeaders = headers
        self.content: bytes = content
        self.url: str = url

    @property
    def http_version(self) -> str:
        return "HTTP/1.1"

    @property
    def encoding(self) -> str:
        charset = ttw__http_charset(self.headers.get("content-type")).lower()
        if ttw__http_codec(charset) == "":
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
        return self.has_redirect_location and self.status_code != 304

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
        raise HTTPStatusError(message + str(self.status_code), self)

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
class HTTPStatusError(HTTPError):
    def __init__(self, message: str, response: HttpxResponse) -> None:
        super().__init__(message)
        self.response: HttpxResponse = response
"""

RAISING = r"""
def ttw__httpx_raise(raw: HttpRaw) -> None:
    if raw.error == 0:
        return
    if raw.error == 1 or raw.error == 13:
        raise ConnectError(raw.text)
    if raw.error == 2:
        raise ConnectTimeout(raw.text)
    if raw.error == 3:
        raise ReadTimeout(raw.text)
    if raw.error == 4:
        raise WriteTimeout(raw.text)
    if raw.error == 5:
        raise ReadError(raw.text)
    if raw.error == 6:
        raise WriteError(raw.text)
    if raw.error == 7:
        raise RemoteProtocolError(raw.text)
    if raw.error == 8:
        raise TooManyRedirects(raw.text)
    if raw.error == 9:
        raise UnsupportedProtocol(raw.text)
    if raw.error == 10:
        raise InvalidURL(raw.text)
    if raw.error == 11:
        raise DecodingError(raw.text)
    raise RuntimeError(raw.text)


def ttw__httpx_check(method: str, headers: str, cookies: str) -> None:
    pairs = ttw__http_given(headers)
    if cookies != "" and not ttw__http_has(headers, "cookie"):
        pairs.append(("Cookie", ttw__http_cookie(cookies)))
    for name, value in pairs:
        if not ttw__http_token(name):
            raise LocalProtocolError(f"Illegal header name {name.encode()!r}")
        if ttw__http_breaks(value) or "\f" in value or "\v" in value or value.strip(" \t") != value:
            raise LocalProtocolError(f"Illegal header value {value.encode()!r}")
    if not ttw__http_token(method):
        raise LocalProtocolError("Illegal method characters")


def ttw__httpx_response(raw: HttpRaw) -> HttpxResponse:
    ttw__httpx_raise(raw)
    return HttpxResponse(raw.status, raw.reason, HttpxHeaders(ttw__http_pairs_of(raw.headers)), raw.content, raw.url)


def ttw__httpx_defaults() -> str:
    return "Accept: */*\nAccept-Encoding: gzip, deflate\nConnection: keep-alive\nUser-Agent: python-httpx/0.28.1\n"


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
        timeout: float | None = 5.0,
        headers: dict[str, str] | None = None,
        follow_redirects: bool = False,
        verify: bool = True,
        max_redirects: int = 20,
        cookies: dict[str, str] | None = None,
    ) -> None:
        jar = ttw__http_jar(cookies)
        self.handle: int = ttw__native_net_open_client(verify, 1, jar)
        self.jar: str = jar
        self.base_url: str = base_url
        self.timeout: float = ttw__http_limit(timeout)
        self.headers: str = ttw__http_merge(ttw__httpx_defaults(), headers)
        self.follow: bool = follow_redirects
        self.max_redirects: int = max_redirects

    ${async}def request(
        self,
        method: str,
        url: str,
        *,
        params: Any | None = None,
        headers: dict[str, str] | None = None,
        json: Any | None = None,
        data: dict[str, str] | None = None,
        content: bytes | str | None = None,
        cookies: dict[str, str] | None = None,
        follow_redirects: bool | None = None,
        timeout: float | None = -1.0,
    ) -> HttpxResponse:
        unfit = ttw__http_unfit(json)
        if unfit != "":
            raise ValueError(unfit)
        prepared = ttw__http_prepare(self.base_url, url, self.headers, headers, params, json, data, content, False)
        jar = ttw__http_jar(cookies)
        ttw__httpx_check(method.upper(), prepared.headers, self.jar + jar)
        wait = ttw__http_wait(timeout, self.timeout)
        follow = ttw__http_flag(follow_redirects, self.follow)
        raw = $await ttw__http_$send(
            self.handle,
            method.upper(),
            prepared.url,
            prepared.headers,
            jar,
            prepared.body,
            wait,
            follow,
            self.max_redirects,
        )
        return ttw__httpx_response(raw)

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
        cookies: dict[str, str] | None = None,
        follow_redirects: bool | None = None,
        timeout: float | None = -1.0,
    ) -> HttpxResponse:
        return $await self.request(
            "$method",
            url,
            params=params,
            headers=headers,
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
        data: dict[str, str] | None = None,
        json: Any | None = None,
        params: Any | None = None,
        headers: dict[str, str] | None = None,
        cookies: dict[str, str] | None = None,
        follow_redirects: bool | None = None,
        timeout: float | None = -1.0,
    ) -> HttpxResponse:
        return $await self.request(
            "$method",
            url,
            params=params,
            headers=headers,
            json=json,
            data=data,
            content=content,
            cookies=cookies,
            follow_redirects=follow_redirects,
            timeout=timeout,
        )
"""

SYNC_CONTEXT = r"""
    def close(self) -> None:
        ttw__native_net_close_client(self.handle)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        ttw__native_net_close_client(self.handle)
"""

ASYNC_CONTEXT = r"""
    async def aclose(self) -> None:
        ttw__native_net_close_client(self.handle)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        ttw__native_net_close_client(self.handle)
"""

BODYLESS_FUNCTION = r"""
def ttw__httpx_$verb(
    url: str,
    *,
    params: Any | None = None,
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
    follow_redirects: bool = False,
    timeout: float | None = 5.0,
    verify: bool = True,
) -> HttpxResponse:
    client = HttpxClient(timeout=timeout, follow_redirects=follow_redirects, verify=verify, cookies=cookies)
    try:
        return client.$verb(url, params=params, headers=headers)
    finally:
        client.close()
"""

SENDING_FUNCTION = r"""
def ttw__httpx_$verb(
    url: str,
    *,
    content: bytes | str | None = None,
    data: dict[str, str] | None = None,
    json: Any | None = None,
    params: Any | None = None,
    headers: dict[str, str] | None = None,
    cookies: dict[str, str] | None = None,
    follow_redirects: bool = False,
    timeout: float | None = 5.0,
    verify: bool = True,
) -> HttpxResponse:
    client = HttpxClient(timeout=timeout, follow_redirects=follow_redirects, verify=verify, cookies=cookies)
    try:
        return client.$verb(url, content=content, data=data, json=json, params=params, headers=headers)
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
    json: Any | None = None,
    data: dict[str, str] | None = None,
    content: bytes | str | None = None,
    cookies: dict[str, str] | None = None,
    follow_redirects: bool = False,
    timeout: float | None = 5.0,
    verify: bool = True,
) -> HttpxResponse:
    client = HttpxClient(timeout=timeout, follow_redirects=follow_redirects, verify=verify, cookies=cookies)
    try:
        return client.request(
            method, url, params=params, headers=headers, json=json, data=data, content=content
        )
    finally:
        client.close()
"""


def waits(asynchronous: bool) -> dict[str, str]:
    return {"async": "async " if asynchronous else "", "await": "await " if asynchronous else ""}


def verbs(asynchronous: bool) -> str:
    return "".join(
        render(SENDING_VERB if verb in SENDING else BODYLESS_VERB, verb=verb, method=method, **waits(asynchronous))
        for verb, method in VERBS.items()
    )


def client_class(asynchronous: bool) -> str:
    return render(
        CLIENT_CLASS,
        cls=ASYNC_CLIENT if asynchronous else CLIENT,
        send="asend" if asynchronous else "send",
        verbs=verbs(asynchronous),
        context=ASYNC_CONTEXT if asynchronous else SYNC_CONTEXT,
        **waits(asynchronous),
    )


def functions() -> str:
    parts = [render(SENDING_FUNCTION if verb in SENDING else BODYLESS_FUNCTION, verb=verb) for verb in VERBS]
    return "".join([*parts, REQUEST_FUNCTION])


def headers_class() -> str:
    return render(HEADERS_CLASS, cls=HEADERS, open="Headers(", close=")")


def exception_classes() -> str:
    return "".join(render(EXCEPTION_CLASS, name=name, base=base) for name, base in EXCEPTIONS)


def source(asynchronous: bool) -> str:
    parts = [headers_class(), RESPONSE_CLASS, exception_classes(), STATUS_CLASS, RAISING, client_class(False)]
    if asynchronous:
        parts.append(client_class(True))
    return "\n".join([*parts, functions()])
