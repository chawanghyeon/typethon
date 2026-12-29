from typethon.libraries.http.digest_prelude import PREPARED, REQUESTS_AUTH, REQUESTS_SOURCE
from typethon.libraries.http.httpx_prelude import HEADERS_CLASS
from typethon.libraries.http.prelude import render
from typethon.libraries.http.sessions_prelude import CONFLICT, REQUESTS_COOKIES, REQUESTS_SHOWN, cookies_class
from typethon.syntax.made_names import MADE

PREFIX = "Requests"
BASE = "RequestException"
ERRORS = (
    ("InvalidJSONError", BASE),
    ("JSONDecodeError", "InvalidJSONError"),
    ("HTTPError", BASE),
    ("ConnectionError", BASE),
    ("ProxyError", "ConnectionError"),
    ("SSLError", "ConnectionError"),
    ("Timeout", BASE),
    ("ConnectTimeout", "ConnectionError"),
    ("ReadTimeout", "Timeout"),
    ("URLRequired", BASE),
    ("TooManyRedirects", BASE),
    ("MissingSchema", BASE),
    ("InvalidSchema", BASE),
    ("InvalidURL", BASE),
    ("InvalidHeader", BASE),
    ("ChunkedEncodingError", BASE),
    ("ContentDecodingError", BASE),
    ("RetryError", BASE),
)
ERROR_NAMES = {name: PREFIX + name for name in (BASE, *(name for name, _ in ERRORS))}
VALUE_ERRORS = tuple(PREFIX + name for name in ("JSONDecodeError", "MissingSchema", "InvalidSchema", "InvalidURL"))
BESIDE = {
    PREFIX + "Timeout": (PREFIX + "ConnectTimeout",),
    "ValueError": (*VALUE_ERRORS, PREFIX + "InvalidHeader"),
    "JSONDecodeError": VALUE_ERRORS[:1],
}
VERBS = ("get", "head", "options", "delete", "post", "put", "patch")
REQUEST, RAW = "request", "_raw"
PLACED = {
    "get": ("params",),
    "post": ("data", "json"),
    "put": ("data",),
    "patch": ("data",),
}
RESPONSE, SESSION, HEADERS = "RequestsResponse", "RequestsSession", "RequestsHeaders"
FUNCTION = "$requests_"
NAMES: dict[str, str] = {
    "Response": RESPONSE,
    "PreparedRequest": PREPARED,
    "Session": SESSION,
    "request": FUNCTION + "request",
    "session": FUNCTION + "session",
    **ERROR_NAMES,
    **{verb: FUNCTION + verb for verb in VERBS},
}
AT_TOP = (
    BASE,
    "ConnectionError",
    "ConnectTimeout",
    "HTTPError",
    "JSONDecodeError",
    "ReadTimeout",
    "Timeout",
    "TooManyRedirects",
)
SHOWN = {
    RESPONSE: "requests.Response",
    SESSION: "requests.Session",
    PREPARED: "requests.PreparedRequest",
    HEADERS: "requests.structures.CaseInsensitiveDict",
    REQUESTS_COOKIES: "requests.cookies.RequestsCookieJar",
    CONFLICT: "requests.cookies.CookieConflictError",
    **{made: f"requests.{'' if name in AT_TOP else 'exceptions.'}{name}" for name, made in ERROR_NAMES.items()},
    **{made: f"requests.auth.{name}" for name, made in REQUESTS_AUTH.items()},
}
POSITIONS = {"post": 1, "put": 1, "patch": 1}
KEYWORD_ONLY = 99
OPTIONS = {
    "params": "Any | None = None",
    "data": "Any | None = None",
    "headers": "dict[str, str] | None = None",
    "cookies": "dict[str, str] | None = None",
    "files": "list[HttpPart] | None = None",
    "auth": "RequestsAuthBase | None = None",
    "timeout": "int | float | tuple[int | float, int | float] | None = None",
    "allow_redirects": "bool = True",
    "stream": "bool = False",
    "proxies": "dict[str, str] | None = None",
    "verify": "bool | None = None",
    "json": "Any | None = None",
}

ERROR_BASE = """
class RequestsRequestException(OSError):
    def __init__(self, message: str = "", response: RequestsResponse | None = None) -> None:
        super().__init__(message)
        self.response: RequestsResponse | None = response
"""
OUTSIDE_RESPONSE = """
def $made(owner, given):
    import requests

    method, url, status, reason, headers, content, encoding, cookies = given
    r = requests.Response()
    r.status_code, r.reason, r.url, r.encoding = status, reason, url, encoding
    r._content, r._content_consumed = content, True
    r.headers.update(headers)
    for name, value, domain, path, expires, secure in cookies:
        r.cookies.set(name, value, domain=domain, path=path, expires=expires, secure=secure)
    r.request = requests.PreparedRequest()
    r.request.method, r.request.url = method, url
    r.request.headers = requests.structures.CaseInsensitiveDict()
    owner.request = r.request
    return r
"""
ERROR_CLASS = """
class $name($base):
    pass
"""

RESPONSE_CLASS = r"""
def ttw__requests_wide_text(content: bytes, big: bool) -> str:
    letters: list[str] = []
    for i in range(0, len(content), 4):
        number = int.from_bytes(content[i : i + 4] if big else content[i : i + 4][::-1], "big")
        if i + 4 > len(content) or number > 0x10FFFF or 0xD800 <= number < 0xE000:
            return b"\xff".decode()
        letters.append(chr(number))
    return "".join(letters)


def ttw__requests_json_text(content: bytes) -> str:
    start = content[:4]
    if start in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"):
        return ttw__requests_wide_text(content[4:], start[0] == 0)
    if start.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16")
    empty = [byte == 0 for byte in start]
    if empty == [True, False, True, False]:
        return content.decode("utf-16-be")
    if empty == [False, True, False, True]:
        return content.decode("utf-16-le")
    if empty == [True, True, True, False] or empty == [False, True, True, True]:
        return ttw__requests_wide_text(content, empty[0])
    return content.removeprefix(b"\xef\xbb\xbf").decode()


def ttw__requests_read_json(content: bytes, text: str) -> Any:
    try:
        return ttw__json_loads(ttw__requests_json_text(content))
    except UnicodeDecodeError:
        return ttw__json_loads(text)


class RequestsResponse:
    def __init__(
        self,
        *,
        ttw__status_code: int,
        ttw__reason: str,
        ttw__headers: RequestsHeaders,
        ttw__content: bytes,
        ttw__url: str,
        ttw__cookies: RequestsCookies,
        ttw__method: str,
    ) -> None:
        self.status_code: int = ttw__status_code
        self.reason: str = ttw__reason
        self.headers: RequestsHeaders = ttw__headers
        self.content: bytes = ttw__content
        self.url: str = ttw__url
        self.cookies: RequestsCookies = ttw__cookies
        self.ttw__method: str = ttw__method
        self.encoding: str | None = ttw__requests_encoding(ttw__headers.get("content-type"))
        self.ttw__asked: int = 0
        self.ttw__waits: tuple[float, float] = (-1.0, -1.0)
        $history

    def ttw__outside(self) -> tuple[
        str, str, int, str, list[tuple[str, str]], bytes, str | None, list[tuple[str, str, str, str, int | None, bool]]
    ]:
        cookies = [(c.name, c.value, c.domain, c.path, c.expires, c.secure) for c in self.cookies.ttw__held()]
        items = [(name, value) for name, value in self.headers.items()]
        return self.ttw__method, self.url, self.status_code, self.reason, items, self.content, self.encoding, cookies

    @property
    def text(self) -> str:
        return ttw__http_text(self.content, self.encoding or "utf-8")

    @property
    def ok(self) -> bool:
        return self.status_code < 400 or self.status_code >= 600

    @property
    def is_redirect(self) -> bool:
        return self.status_code in (301, 302, 303, 307, 308) and "location" in self.headers

    @property
    def is_permanent_redirect(self) -> bool:
        return self.status_code in (301, 308) and "location" in self.headers

    @property
    def links(self) -> dict[str, dict[str, str]]:
        found: dict[str, dict[str, str]] = {}
        for link in ttw__requests_links(self.headers.get("link") or ""):
            key = link.get("rel", "") or link["url"]
            found[key] = dict(link)
        return found

    def json(self) -> Any:
        try:
            if self.encoding is None and len(self.content) > 3:
                return ttw__requests_read_json(self.content, self.text)
            return ttw__json_loads(self.text)
        except ValueError as e:
            raise RequestsJSONDecodeError(str(e))

    def iter_content(self, chunk_size: int | None = 1) -> Iterator[bytes]:
        size = len(self.content) if chunk_size is None or chunk_size <= 0 else chunk_size
        start = 0
        while start < len(self.content):
            yield self.content[start : start + size]
            start += size

    def iter_lines(self, chunk_size: int = 512) -> Iterator[bytes]:
        pending = b""
        for chunk in self.iter_content(chunk_size):
            data = pending + chunk
            lines = data.splitlines()
            pending = b""
            if len(lines[-1]) > 0 and lines[-1][-1] == data[-1]:
                pending = lines.pop()
            for line in lines:
                yield line
        if pending != b"":
            yield pending

    def ttw__iter_texts(self, chunk_size: int = 512, decode_unicode: bool = False) -> Iterator[str]:
        encoding = self.encoding
        if not decode_unicode or encoding is None:
            raise TypeError("`iter_lines` gives bytes here in CPython: leave out `decode_unicode` and decode each line")
        size = len(self.content) if chunk_size <= 0 else chunk_size
        start, end = 0, size
        while end < len(self.content):
            if self.content[end - 1 : end + 1] == b"\r\n":
                for line in ttw__http_text(self.content[start:end], encoding).splitlines():
                    yield line
                start = end
            end += size
        for line in ttw__http_text(self.content[start:], encoding).splitlines():
            yield line

    def close(self) -> None:
        return None

    def raise_for_status(self) -> None:
        if 400 <= self.status_code < 500:
            raise RequestsHTTPError(f"{self.status_code} Client Error: {self.reason} for url: {self.url}", self)
        if 500 <= self.status_code < 600:
            raise RequestsHTTPError(f"{self.status_code} Server Error: {self.reason} for url: {self.url}", self)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        return None

    def __bool__(self) -> bool:
        return self.ok

    def __repr__(self) -> str:
        return f"<Response [{self.status_code}]>"
"""

SUPPORT = r"""
def ttw__requests_encoding(kind: str | None) -> str | None:
    charset = ttw__http_charset(kind)
    if charset != "":
        return charset
    if kind is not None and "text" in kind.partition(";")[0]:
        return "ISO-8859-1"
    return "utf-8" if kind is not None and "application/json" in kind else None


def ttw__requests_linked(text: str) -> list[str]:
    parts: list[str] = []
    start = 0
    at = text.find(",")
    while at >= 0:
        end = at + 1
        while text[end : end + 1] == " ":
            end += 1
        if text[end : end + 1] == "<":
            parts.append(text[start:at])
            start = end + 1
        at = text.find(",", end)
    parts.append(text[start:])
    return parts


def ttw__requests_links(given: str) -> list[dict[str, str]]:
    links: list[dict[str, str]] = []
    text = given.strip(" '\"")
    if text == "":
        return links
    for part in ttw__requests_linked(text):
        url, _, params = part.partition(";")
        link = {"url": url.strip("<> '\"")}
        for param in params.split(";"):
            pieces = param.split("=")
            if len(pieces) != 2:
                break
            link[pieces[0].strip(" '\"")] = pieces[1].strip(" '\"")
        links.append(link)
    return links


def ttw__requests_header(kind: str, part: str) -> None:
    reserved = kind == "name" and (part == "" or ":" in part)
    if reserved or ttw__http_breaks(part) or part.lstrip() != part:
        raise RequestsInvalidHeader(
            "Invalid leading whitespace, reserved character(s), or return character(s) "
            f"in header {kind}: {part!r}"
        )


def ttw__requests_reads(headers: str) -> None:
    for name, value in ttw__http_given(headers):
        ttw__requests_header("name", name)
        ttw__requests_header("value", value)


def ttw__requests_check(method: str, headers: str, cookies: str) -> None:
    for letter in method:
        if not ttw__http_token(letter):
            raise ValueError(f"Method cannot contain non-token characters {method!r} (found at least {letter!r})")
    ttw__http_fits(headers, cookies)


def ttw__requests_unfit(kind: str, place: str) -> str:
    for letter in place:
        if letter <= " " or letter == "\x7f":
            return f"{kind} {place!r} contains invalid character {letter!r}"
    return ""


def ttw__requests_place(place: str, whole: str) -> str:
    host, port = place, ""
    colon = place.rfind(":")
    if colon > place.rfind("]"):
        host, port = place[:colon], place[colon + 1 :]
    number = port.lstrip("0")
    named = "[" not in host and "]" not in host and ":" not in host
    escaped = all(ttw__requests_hex(part) for part in host.split("%")[1:])
    boxed = host.startswith("[") and host.endswith("]") and ":" in host
    digits = number == "" or (number.isascii() and number.isdigit() and len(number) < 6)
    if not digits or not (boxed or (named and escaped)):
        said = ttw__requests_unfit("Host", place)
        raise RequestsInvalidURL("Failed to parse: " + (said or f"{place!r} is not a valid host or port"))
    if number != "" and int(number) > 65535:
        raise RequestsInvalidURL(f"Failed to parse: {whole}")
    said = ttw__requests_unfit("Host", host)
    if said != "":
        raise RequestsInvalidURL(f"Failed to parse: {said}")
    return host


def ttw__requests_scheme(url: str) -> str:
    scheme, colon, _ = url.partition(":")
    if colon == "" or not scheme[:1].isalpha():
        return ""
    return scheme if all(c.isascii() and (c.isalnum() or c in "+-") for c in scheme) else ""


def ttw__requests_address(url: str) -> str:
    given = url.lstrip()
    if ":" in given and not given.lower().startswith("http"):
        return given
    scheme = ttw__requests_scheme(given)
    whole = given if scheme != "" or given.startswith("/") or given == "" else "//" + given
    rest = whole[len(scheme) + 1 :] if scheme != "" else whole
    host = ""
    if rest.startswith("//"):
        place = rest[2:]
        for mark in "\\/?#":
            place = place.partition(mark)[0]
        host = ttw__requests_place(place.rpartition("@")[2], whole)
    if scheme == "":
        raise RequestsMissingSchema(f"Invalid URL {given!r}: No scheme supplied. Perhaps you meant https://{given}?")
    if host == "":
        raise RequestsInvalidURL(f"Invalid URL {given!r}: No host supplied")
    if host.startswith(("*", ".")):
        raise RequestsInvalidURL("URL has an invalid label.")
    return given


def ttw__requests_reached(url: str) -> None:
    if not url.lower().startswith(("http://", "https://")):
        raise RequestsInvalidSchema(f"No connection adapters were found for {url!r}")


def ttw__requests_pool(url: str) -> str:
    scheme, _, rest = url.partition("://")
    place = rest.partition("/")[0].rpartition("@")[2]
    host, _, port = place.rpartition(":")
    if host == "" or not port.isdigit():
        host, port = place, "443" if scheme == "https" else "80"
    return f"{scheme.upper()}ConnectionPool(host={host.strip('[]')!r}, port={port})"


def ttw__requests_seconds(wait: float) -> str:
    return str(int(wait)) if wait == int(wait) else str(wait)


def ttw__requests_cut(raw: HttpRaw) -> None:
    if raw.error == 3:
        raise RequestsConnectionError(f"{ttw__requests_pool(raw.url)}: Read timed out.")
    if raw.error in (5, 7):
        raise RequestsChunkedEncodingError(raw.text)


def ttw__requests_raise(raw: HttpRaw, url: str, waits: tuple[float, float]) -> None:
    if raw.error == 0:
        return
    if raw.status != 0:
        ttw__requests_cut(raw)
    if raw.error == 2:
        patience = ttw__requests_seconds(waits[0])
        raise RequestsConnectTimeout(f"Connection to {url} timed out. (connect timeout={patience})")
    if raw.error in (3, 4):
        late = f"Read timed out. (read timeout={ttw__requests_seconds(waits[1])})"
        raise RequestsReadTimeout(f"{ttw__requests_pool(raw.url)}: {late}")
    if raw.error == 8:
        raise RequestsTooManyRedirects(raw.text, ttw__requests_made(raw))
    if raw.error == 9:
        raise RequestsInvalidSchema(f"No connection adapters were found for '{url}'")
    if raw.error == 10:
        problem = "No host supplied" if raw.text == "No host given in the URL" else raw.text
        raise RequestsInvalidURL(f"Invalid URL {url!r}: {problem}")
    if raw.error == 11:
        raise RequestsContentDecodingError(raw.text)
    if raw.error == 13:
        raise RequestsSSLError(raw.text)
    if raw.error == 14:
        raise RequestsProxyError(raw.text)
    if raw.error == 15:
        raise ValueError(f"Invalid header value {ttw__http_unpacked(raw.text).encode('latin-1')!r}")
    raise RequestsConnectionError(raw.text)


def ttw__requests_joined(value: str) -> str:
    return " ".join([line.strip(" \t") for line in value.split("\r\n")])


def ttw__requests_made(raw: HttpRaw) -> RequestsResponse:
    pairs = [(name, ttw__requests_joined(value)) for name, value in ttw__http_raw_pairs(raw.headers)]
    headers = RequestsHeaders(pairs)
    return RequestsResponse(
        ttw__status_code=raw.status,
        ttw__reason=raw.reason,
        ttw__headers=headers,
        ttw__content=raw.content,
        ttw__url=raw.url,
        ttw__cookies=RequestsCookies(ttw__handle=0, ttw__blob=raw.cookies),
        ttw__method=raw.method,
    )


def ttw__requests_response(raw: HttpRaw, url: str, waits: tuple[float, float]) -> RequestsResponse:
    ttw__requests_raise(raw, url, waits)
    return ttw__requests_made(raw)


def ttw__requests_spread(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [key for key in value]
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


def ttw__requests_values(name: str, value: Any) -> list[tuple[str, str]]:
    if isinstance(value, list):
        return [(name, text) for item in value if item is not None for text in ttw__requests_spread(item)]
    return [] if value is None else [(name, text) for text in ttw__requests_spread(value)]


def ttw__requests_pairs(given: Any | None) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    if isinstance(given, dict):
        for key, value in given.items():
            pairs.extend(ttw__requests_values(key, value))
    elif isinstance(given, list):
        for item in given:
            pairs.extend(ttw__requests_values(str(item[0]), item[1]))
    return pairs


def ttw__requests_query(params: Any | None) -> str:
    if params is None:
        return ""
    if isinstance(params, str):
        return params
    return ttw__http_query(ttw__requests_pairs(params))


def ttw__requests_all_params(held: str, params: Any | None) -> str:
    if held == "":
        return ttw__requests_query(params)
    merged = ttw__json_loads(held)
    if isinstance(params, dict):
        for key, value in params.items():
            merged[key] = copy.deepcopy(value)
    elif params is not None:
        return ttw__requests_query(params)
    return ttw__requests_query(merged)


def ttw__requests_patience(kind: str, given: int | float) -> float:
    if float(given) <= 0.0:
        why = "but the timeout cannot be set to a value less than or equal to 0."
        raise ValueError(f"Attempted to set {kind} timeout to {given}, {why}")
    return ttw__native_fs_sock_patience(float(given))


def ttw__requests_waits(
    timeout: int | float | tuple[int | float, int | float] | None
) -> tuple[float, float]:
    if timeout is None:
        return -1.0, -1.0
    if isinstance(timeout, tuple):
        first, second = timeout
        return ttw__requests_patience("connect", first), ttw__requests_patience("read", second)
    return ttw__requests_patience("connect", timeout), ttw__requests_patience("read", timeout)


class RequestsBody:
    def __init__(self, content: bytes, kind: str, readable: bool = False) -> None:
        self.content: bytes = content
        self.kind: str = kind
        self.readable: bool = readable


def ttw__requests_multipart(data: Any | None, files: list[HttpPart]) -> RequestsBody:
    if isinstance(data, str):
        raise ValueError("Data must not be a string.")
    body, kind = ttw__http_multipart(ttw__requests_pairs(data), files)
    return RequestsBody(body, kind)


def ttw__requests_body(
    data: Any | None, content: bytes, files: list[HttpPart] | None, json: Any | None
) -> RequestsBody:
    if files is not None and len(files) > 0:
        return ttw__requests_multipart(data, files)
    if len(content) > 0:
        return RequestsBody(content, "")
    if isinstance(data, str) and data != "":
        return RequestsBody(str(data).encode(), "", True)
    if data is not None and not isinstance(data, str) and len(data) > 0:
        form = ttw__http_query(ttw__requests_pairs(data))
        return RequestsBody(form.encode(), "application/x-www-form-urlencoded", True)
    if json is None:
        return RequestsBody(b"", "")
    unfit = ttw__http_unfit(json)
    if unfit != "":
        raise RequestsInvalidJSONError(unfit)
    return RequestsBody(ttw__json_dumps(json, -1, True, False).encode(), "application/json")


def ttw__requests_ipv4(text: str) -> int:
    parts = text.split(".")
    if len(parts) != 4 or not all(p.isascii() and p.isdigit() and len(p) < 4 and int(p) < 256 for p in parts):
        return -1
    return ((int(parts[0]) * 256 + int(parts[1])) * 256 + int(parts[2])) * 256 + int(parts[3])


def ttw__requests_in_network(address: int, network: str) -> bool:
    base, slash, size = network.partition("/")
    start = ttw__requests_ipv4(base)
    if slash == "" or start < 0 or not (size.isascii() and size.isdigit() and len(size) < 3 and 0 < int(size) < 33):
        return False
    rest = 32 - int(size)
    return address >> rest == start >> rest


def ttw__requests_bypassed(url: str, skipped: str) -> bool:
    place = url.partition("://")[2].partition("/")[0].partition("?")[0].partition("#")[0].rpartition("@")[2].lower()
    host, address = ttw__http_host(url), ttw__requests_ipv4(ttw__http_host(url))
    if skipped.strip() == "*":
        return True
    for part in skipped.split(","):
        name = part.strip().lower().lstrip(".")
        if name != "" and (host == name or place == name):
            return True
        if name != "" and (host.endswith("." + name) or place.endswith("." + name)):
            return True
        if address >= 0 and ttw__requests_in_network(address, name):
            return True
    return False


def ttw__requests_from_environment(url: str, skipped: str | None) -> dict[str, str]:
    found: dict[str, str] = {}
    if ttw__requests_bypassed(url, ttw__http_env("no_proxy") if skipped is None else skipped):
        return found
    for scheme in ("http", "https", "all"):
        proxy = ttw__http_env(scheme + "_proxy")
        if proxy != "":
            found[scheme] = proxy
    return found


def ttw__requests_proxies(
    held: dict[str, str], given: dict[str, str] | None, url: str, trusted: bool
) -> dict[str, str]:
    merged = held.copy()
    if trusted:
        merged.update(ttw__requests_from_environment(url, None if given is None else given.get("no_proxy")))
    if given is not None:
        merged.update(given)
    return merged


def ttw__requests_through(client: int, url: str, proxies: dict[str, str], trusted: bool) -> None:
    host = ttw__http_host(url)
    known = ttw__requests_from_environment(url, proxies.get("no_proxy")) if trusted else {}
    for scheme in ("http", "https"):
        chosen = proxies.copy()
        if scheme not in chosen and (scheme in known or "all" in known):
            chosen[scheme] = known.get(scheme, known.get("all", ""))
        keys = [key for key in (f"{scheme}://{host}", scheme, f"all://{host}", "all") if key in chosen]
        given = chosen[keys[0]] if len(keys) > 0 else ""
        if given.startswith("socks"):
            raise RequestsInvalidSchema("Missing dependencies for SOCKS support.")
        problem = ttw__http_through(client, scheme, given)
        if problem == "No host given in the URL":
            raise RequestsInvalidURL("Please check proxy URL. It is malformed and could be missing the host.")
        if problem != "":
            raise RequestsProxyError(problem)


def ttw__requests_trusted() -> str:
    return os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("CURL_CA_BUNDLE") or ""


def ttw__requests_hex(part: str) -> bool:
    return len(part) > 1 and part[0] in "0123456789abcdefABCDEF" and part[1] in "0123456789abcdefABCDEF"


def ttw__requests_unreserved(part: str) -> str:
    if not ttw__requests_hex(part):
        return "%" + part
    letter = chr(int(part[:2], 16))
    plain = letter.isascii() and (letter.isalnum() or letter in "-._~")
    return (letter if plain else "%" + part[:2].upper()) + part[2:]


def ttw__requests_escaped(part: str) -> str:
    pieces = part.split("%")
    if all(ttw__requests_hex(p) for p in pieces[1:]):
        return pieces[0] + "".join(ttw__requests_unreserved(p) for p in pieces[1:])
    return "%25".join(pieces[:1] + [p[:2].upper() + p[2:] if ttw__requests_hex(p) else p for p in pieces[1:]])


def ttw__requests_quoted(url: str) -> str:
    if "%" not in url:
        return url
    place, slash, rest = url.partition("://")[2].partition("/")
    if slash == "" or "?" in place:
        return url
    page, mark, fragment = rest.partition("#")
    path, asks, query = page.partition("?")
    start = url[: len(url) - len(rest)]
    return start + ttw__requests_escaped(path) + asks + ttw__requests_escaped(query) + mark + fragment


def ttw__requests_defaults() -> str:
    return "User-Agent: python-requests/2.34.2\nAccept-Encoding: gzip, deflate\nAccept: */*\nConnection: keep-alive\n"
"""

SESSION_CLASS = r"""
class RequestsSession:
    def __init__(self) -> None:
        self.ttw__handle: int = ttw__native_net_open_client(True, 2, "")
        ttw__native_net_note(self.ttw__handle, 0, ttw__requests_defaults())

    @property
    def headers(self) -> HttpSessionHeaders:
        return HttpSessionHeaders(ttw__handle=self.ttw__handle)

    @headers.setter
    def headers(self, value: dict[str, str]) -> None:
        ttw__native_net_note(self.ttw__handle, 0, "")
        self.headers.update(value)

    @property
    def cookies(self) -> RequestsCookies:
        return RequestsCookies(ttw__handle=self.ttw__handle, ttw__blob="")

    @property
    def auth(self) -> tuple[str, str] | None:
        if ttw__native_net_keeps(self.ttw__handle):
            raise TypeError("`session.auth` holds an object here: keep it in a variable of its own to read it")
        held = ttw__native_net_noted(self.ttw__handle, 1)
        if held == "":
            return None
        user, _, password = held.partition("\n")
        return ttw__http_unpacked(user), ttw__http_unpacked(password)

    @auth.setter
    def auth(self, value: own[RequestsAuthBase | None]) -> None:
        self.ttw__keep_login(None)
        if value is not None:
            ttw__native_net_login_keep(self.ttw__handle, value)

    def ttw__keep_login(self, value: tuple[str, str] | None) -> None:
        ttw__native_net_forget(self.ttw__handle)
        held = "" if value is None else ttw__http_packed(value[0]) + "\n" + ttw__http_packed(value[1])
        ttw__native_net_note(self.ttw__handle, 1, held)

    @property
    def params(self) -> Any:
        held = ttw__native_net_noted(self.ttw__handle, 2)
        return ttw__json_loads("{}" if held == "" else held)

    @params.setter
    def params(self, value: Any) -> None:
        ttw__native_net_note(self.ttw__handle, 2, value.ttw__text)

    @property
    def verify(self) -> bool:
        return ttw__native_net_verifies(self.ttw__handle)

    @verify.setter
    def verify(self, value: bool) -> None:
        ttw__native_net_verify(self.ttw__handle, value)

    @property
    def max_redirects(self) -> int:
        held = ttw__native_net_noted(self.ttw__handle, 3)
        return 30 if held == "" else int(held)

    @max_redirects.setter
    def max_redirects(self, value: int) -> None:
        ttw__native_net_note(self.ttw__handle, 3, str(value))

    @property
    def proxies(self) -> HttpSessionHeaders:
        return HttpSessionHeaders(ttw__handle=self.ttw__handle, ttw__slot=4)

    @proxies.setter
    def proxies(self, value: dict[str, str]) -> None:
        ttw__native_net_note(self.ttw__handle, 4, "")
        self.proxies.update(value)

    @property
    def trust_env(self) -> bool:
        return ttw__native_net_noted(self.ttw__handle, 5) == ""

    @trust_env.setter
    def trust_env(self, value: bool) -> None:
        ttw__native_net_note(self.ttw__handle, 5, "" if value else "no")

    def send(self, method: str, url: str, content: bytes, $everything) -> RequestsResponse:
        address = ttw__requests_address(url)
        merged = ttw__native_net_noted(self.ttw__handle, 0)
        if headers is not None:
            for name, value in headers.items():
                merged = ttw__http_put(merged, name, value)
        ttw__requests_reads(merged)
        body = ttw__requests_body(data, content, files, json)
        if body.kind != "":
            merged = ttw__http_with(merged, "Content-Type", body.kind)
        if body.kind != "" and len(body.content) == 0:
            merged = ttw__http_with(merged, "Transfer-Encoding", "chunked")
        pair = None if auth is not None or ttw__native_net_keeps(self.ttw__handle) else self.auth
        if pair is not None:
            merged = ttw__http_put(merged, "Authorization", ttw__requests_basic(pair[0], pair[1]))
        method_name = method.upper()
        jar = ttw__http_jar(cookies)
        asked = ttw__requests_all_params(ttw__native_net_noted(self.ttw__handle, 2), params)
        target = ttw__http_target(ttw__requests_quoted(address), asked)
        ttw__requests_reached(target)
        through = ttw__requests_proxies(dict(self.proxies.items()), proxies, target, self.trust_env)
        place = ttw__requests_trusted() if self.trust_env and (verify is None or verify) else ""
        if place != "" and target.lower().startswith("https") and not os.path.exists(place):
            raise OSError(f"Could not find a suitable TLS CA certificate bundle, invalid path: {place}")
        waits = ttw__requests_waits(timeout)
        ttw__requests_check(method_name, merged, jar)
        ask = RequestsAsk(
            method_name,
            url,
            target,
            merged,
            jar,
            body.content,
            body.readable,
            waits,
            allow_redirects,
            through,
            self.trust_env,
            verify,
            place,
        )
        if auth is not None:
            return ttw__requests_authorized(self.ttw__handle, ask, auth, self.max_redirects)
        return self.ttw__handed(ask)

    def ttw__handed(self, ask: RequestsAsk) -> RequestsResponse:
        most = self.max_redirects
        if not ttw__native_net_keeps(self.ttw__handle):
            return $sent(self.ttw__handle, ask, most)
        witness: list[RequestsAuthBase] = []
        auth = ttw__native_net_login_lend(self.ttw__handle, witness)
        try:
            return ttw__requests_authorized(self.ttw__handle, ask, auth, most)
        finally:
            ttw__native_net_login_back(self.ttw__handle, auth)

    def close(self) -> None:
        ttw__native_net_rest(self.ttw__handle)

    def __del__(self) -> None:
        ttw__native_net_forget(self.ttw__handle)
        ttw__native_net_close_client(self.ttw__handle)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
"""
SESSION_VERB = r"""
    def $hidden$verb$suffix(self, $taken) -> RequestsResponse:
        return self.send($method, url, $passed)
"""
FUNCTION_VERB = r"""
def ttw__requests_$verb$suffix($taken) -> RequestsResponse:
    session = RequestsSession()
    try:
        return session.send($method, url, $passed)
    finally:
        session.close()
"""
SENT = r"""
def ttw__requests_sent(client: int, ask: RequestsAsk, most: int) -> RequestsResponse:
    request = ttw__requests_started(client, ask, ask.follow, most)
    ttw__native_net_run(request)
    raw = ttw__http_raw(request)
    ttw__native_net_release(request)
    return ttw__requests_response(raw, ask.url, ask.waits)
"""
FOLLOWED = r"""
def ttw__requests_followed(client: int, ask: RequestsAsk, most: int) -> RequestsResponse:
    request = ttw__requests_started(client, ask, False, most)
    try:
        ttw__native_net_run(request)
        answer = ttw__requests_answer(request, ask.url, ask.waits)
        passed: list[RequestsResponse] = []
        while ask.follow and ttw__native_net_hop(request):
            passed.append(answer)
            ttw__native_net_run(request)
            answer = ttw__requests_answer(request, ask.url, ask.waits)
        answer.history = passed
        return answer
    finally:
        ttw__native_net_release(request)
"""
HISTORY = {
    "history": "self.history: list[RequestsResponse] = []",
    "none_passed": "passed: list[RequestsResponse] = []",
    "passed": "passed.append(answer)",
    "kept": "if len(passed) > 0: answer.history = passed",
    "repeated": "made.history = [r]",
}
OPENED = r"""
def ttw__requests_session() -> RequestsSession:
    return RequestsSession()
"""


def taken(verb: str, data: str) -> str:
    placed = PLACED.get(verb, ())
    options = {**OPTIONS, "data": data, "allow_redirects": f"bool = {verb != 'head'}"}
    first = ["method: str", "url: str"] if verb == REQUEST else ["url: str"]
    named = [f"{name}: {options[name]}" for name in options if name not in placed]
    return ", ".join([*first, *(f"{name}: {options[name]}" for name in placed), "*", *named])


def verb_source(template: str, verb: str, raw: bool) -> str:
    given = {name: name for name in OPTIONS} | ({"data": "None"} if raw else {})
    return render(
        template,
        verb=verb,
        suffix=RAW if raw else "",
        hidden=MADE if raw else "",
        method="method" if verb == REQUEST else f'"{verb.upper()}"',
        taken=taken(verb, 'bytes = b""' if raw else OPTIONS["data"]),
        passed=", ".join(["data" if raw else 'b""', *(f"{name}={value}" for name, value in given.items())]),
    )


def verb_sources(template: str) -> str:
    return "".join(verb_source(template, verb, raw) for verb in (REQUEST, *VERBS) for raw in (False, True))


def errors() -> str:
    classes = [render(ERROR_CLASS, name=PREFIX + name, base=PREFIX + base) for name, base in ERRORS]
    return "".join([ERROR_BASE, *classes])


def requests_source(history: bool) -> str:
    kept = HISTORY if history else dict.fromkeys(HISTORY, "")
    sent = "ttw__requests_followed" if history else "ttw__requests_sent"
    everything = ", ".join(f"{name}: {option}" for name, option in OPTIONS.items())
    return "\n".join(
        [
            render(ERROR_CLASS, name=CONFLICT, base="RuntimeError"),
            render(HEADERS_CLASS, cls=HEADERS, count="len(self.keys())", shown=REQUESTS_SHOWN),
            cookies_class(REQUESTS_COOKIES),
            errors(),
            render(RESPONSE_CLASS, **kept),
            SUPPORT,
            FOLLOWED if history else SENT,
            render(REQUESTS_SOURCE, **kept),
            render(SESSION_CLASS, everything=everything, sent=sent) + verb_sources(SESSION_VERB),
            verb_sources(FUNCTION_VERB) + OPENED,
        ]
    )
