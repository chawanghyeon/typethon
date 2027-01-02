import ipaddress
from typing import Final, NamedTuple, Self
from collections.abc import Callable

from typethon import inout

__all__ = [
    "DefragResult",
    "ParseResult",
    "SplitResult",
    "parse_qs",
    "parse_qsl",
    "quote",
    "quote_from_bytes",
    "quote_plus",
    "unquote",
    "unquote_plus",
    "unquote_to_bytes",
    "urldefrag",
    "urlencode",
    "urljoin",
    "urlparse",
    "urlsplit",
    "urlunparse",
    "urlunsplit",
]
__lacks__ = {
    "ParseResultBytes": "decode the address first: `urlparse(data.decode())`",
    "SplitResultBytes": "decode the address first: `urlsplit(data.decode())`",
    "DefragResultBytes": "decode the address first: `urldefrag(data.decode())`",
    "uses_netloc": "the table of schemes is fixed",
    "uses_relative": "the table of schemes is fixed",
    "uses_params": "the table of schemes is fixed",
}

SCHEME_CHARS: Final = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+-."
UNRESERVED: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~"
DIGITS: Final = "0123456789ABCDEF"
CHANGED_MARKS: Final = (
    "\u2047\u2048\u2049\u2100\u2101\u2105\u2106\u2a74\ufe13\ufe16\ufe55\ufe56\ufe5f\ufe6b\uff03\uff0f\uff1a\uff1f\uff20"
)
SPACES: Final = "".join([chr(code) for code in range(33)])
USES_RELATIVE: Final = (
    "",
    "ftp",
    "http",
    "gopher",
    "nntp",
    "imap",
    "wais",
    "file",
    "https",
    "shttp",
    "mms",
    "prospero",
    "rtsp",
    "rtsps",
    "rtspu",
    "sftp",
    "svn",
    "svn+ssh",
    "ws",
    "wss",
)
USES_NETLOC: Final = (
    "",
    "ftp",
    "http",
    "gopher",
    "nntp",
    "telnet",
    "imap",
    "wais",
    "file",
    "mms",
    "https",
    "shttp",
    "snews",
    "prospero",
    "rtsp",
    "rtsps",
    "rtspu",
    "rsync",
    "svn",
    "svn+ssh",
    "sftp",
    "nfs",
    "git",
    "git+ssh",
    "ws",
    "wss",
)
USES_PARAMS: Final = (
    "",
    "ftp",
    "hdl",
    "prospero",
    "http",
    "imap",
    "https",
    "shttp",
    "rtsp",
    "rtsps",
    "rtspu",
    "sip",
    "sips",
    "mms",
    "sftp",
    "tel",
)


def is_kept(byte: int, safe: str) -> bool:
    return byte < 128 and (chr(byte) in UNRESERVED or chr(byte) in safe)


def quote_from_bytes(bs: bytes, safe: str = "/") -> str:
    if all(is_kept(byte, safe) for byte in bs):
        return bs.decode()
    made = TextMaker()
    for byte in bs:
        if is_kept(byte, safe):
            made.add_byte(byte)
        else:
            made.add_byte(37)
            made.add(DIGITS[byte // 16])
            made.add(DIGITS[byte % 16])
    return made.done()


def quote(string: str | bytes, safe: str = "/", encoding: str | None = None, errors: str | None = None) -> str:
    if isinstance(string, str):
        return quote_from_bytes(string.encode(encoding or "utf-8", errors or "strict"), safe)
    if encoding is not None:
        raise TypeError("quote() doesn't support 'encoding' for bytes")
    if errors is not None:
        raise TypeError("quote() doesn't support 'errors' for bytes")
    return quote_from_bytes(string, safe)


def quote_plus(string: str | bytes, safe: str = "", encoding: str | None = None, errors: str | None = None) -> str:
    return quote(string, safe + " ", encoding, errors).replace(" ", "+")


def hex_value(byte: int) -> int:
    if 48 <= byte <= 57:
        return byte - 48
    if 65 <= byte <= 70:
        return byte - 55
    return byte - 87 if 97 <= byte <= 102 else -1


def unquote_to_bytes(string: str | bytes) -> bytes:
    data = string.encode() if isinstance(string, str) else string
    if b"%" not in data:
        return data
    made = bytearray()
    size = len(data)
    at = 0
    while at < size:
        byte = data[at]
        if byte == 37 and at + 2 < size:
            high = hex_value(data[at + 1])
            low = hex_value(data[at + 2])
            if high >= 0 and low >= 0:
                made.append(high * 16 + low)
                at += 3
                continue
        made.append(byte)
        at += 1
    return bytes_from(list(made), "bytes")


def run_end(string: str, start: int) -> int:
    is_plain = string[start] < "\x80"
    at = start
    while at < len(string) and (string[at] < "\x80") == is_plain:
        at += 1
    return at


def unquote(string: str | bytes, encoding: str | None = "utf-8", errors: str | None = "replace") -> str:
    codec = encoding or "utf-8"
    handler = errors or "replace"
    if isinstance(string, bytes):
        return unquote_to_bytes(string).decode(codec, handler)
    if "%" not in string:
        return string
    if string.isascii():
        return unquote_to_bytes(string).decode(codec, handler)
    made = TextMaker()
    start = 0
    while start < len(string):
        end = run_end(string, start)
        part = string[start:end]
        made.add(unquote_to_bytes(part).decode(codec, handler) if part.isascii() else part)
        start = end
    return made.done()


def unquote_plus(string: str, encoding: str | None = "utf-8", errors: str | None = "replace") -> str:
    return unquote(string.replace("+", " "), encoding, errors)


def parse_qsl(
    qs: str,
    keep_blank_values: bool = False,
    strict_parsing: bool = False,
    encoding: str | None = "utf-8",
    errors: str | None = "replace",
    max_num_fields: int | None = None,
    separator: str = "&",
) -> list[tuple[str, str]]:
    if not separator:
        raise ValueError("Separator must be of type string or bytes.")
    found: list[tuple[str, str]] = []
    if not qs:
        return found
    if max_num_fields is not None and max_num_fields < 1 + qs.count(separator):
        raise ValueError("Max number of fields exceeded")
    for field in qs.split(separator):
        if not field and not strict_parsing:
            continue
        name, mark, value = field.partition("=")
        if not mark and strict_parsing:
            raise ValueError(f"bad query field: {field!r}")
        if value or keep_blank_values:
            found.append((unquote_plus(name, encoding, errors), unquote_plus(value, encoding, errors)))
    return found


def parse_qs(
    qs: str,
    keep_blank_values: bool = False,
    strict_parsing: bool = False,
    encoding: str | None = "utf-8",
    errors: str | None = "replace",
    max_num_fields: int | None = None,
    separator: str = "&",
) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for name, value in parse_qsl(
        qs, keep_blank_values, strict_parsing, encoding, errors, max_num_fields, separator
    ):
        found.setdefault(name, []).append(value)
    return found


class Values:
    def __init__(self, opens: bool) -> None:
        self.opens: bool = opens
        self.found: list[str | bytes] = []

    def add(self: inout[Self], shown: str) -> None:
        self.found.append(shown)

    def on_none(self: inout[Self]) -> None:
        self.add("None")

    def on_bool(self: inout[Self], value: bool) -> None:
        self.add(str(value))

    def on_int(self: inout[Self], value: int) -> None:
        self.add(str(value))

    def on_float(self: inout[Self], value: float) -> None:
        self.add(str(value))

    def on_str(self: inout[Self], value: str) -> None:
        self.add(value)

    def on_bytes(self: inout[Self], value: bytes) -> None:
        self.found.append(value)

    def on_list[L](self: inout[Self], items: L) -> None:
        if not self.opens:
            return self.add(repr(items))
        self.opens = False
        for item in items:
            raw_visit(self, item)
        self.opens = True

    def on_tuple[L](self: inout[Self], items: L) -> None:
        self.on_list(items)

    def on_whole_tuple[L](self: inout[Self], items: L) -> None:
        self.on_list(items)

    def on_set[L](self: inout[Self], items: L) -> None:
        self.on_list(items)

    def on_frozenset[L](self: inout[Self], items: L) -> None:
        self.on_list(items)

    def on_dict[L](self: inout[Self], items: L) -> None:
        self.on_list(items)

    def on_record[T](self: inout[Self], value: T) -> None:
        self.add(str(value))

    def on_enum[T](self: inout[Self], value: T) -> None:
        self.add(str(value))

    def on_Any(self: inout[Self], x: Any) -> None:
        value = x.value
        if isinstance(value, Held[list[Any]]):
            self.on_list(value.read())
        elif isinstance(value, Held[dict[str, Any]]):
            self.on_list(value.read())
        else:
            self.add(str(x))

    def on_other[T](self: inout[Self], value: T) -> None:
        self.add(str(value))


class Encoder:
    def __init__(self, opens: bool, safe: str, via: Callable[[str | bytes, str], str], codec: str, errors: str) -> None:
        self.opens: bool = opens
        self.safe: str = safe
        self.via: Callable[[str | bytes, str], str] = via
        self.codec: str = codec
        self.errors: str = errors
        self.parts: list[str] = []

    def told(self, text: str | bytes) -> str | bytes:
        return text.encode(self.codec, self.errors) if isinstance(text, str) and self.codec else text

    def texts[T](self, value: T, opens: bool) -> list[str]:
        values = Values(opens)
        raw_visit(values, value)
        return [self.via(self.told(one), self.safe) for one in values.found]

    def add[K, V](self: inout[Self], key: K, value: V) -> None:
        name = self.texts(key, False)[0]
        for text in self.texts(value, self.opens):
            self.parts.append(f"{name}={text}")


    def on_dict[L](self: inout[Self], query: L) -> None:
        for key, value in query.items():
            self.add(key, value)

    def on_list[L](self: inout[Self], query: L) -> None:
        for key, value in query:
            self.add(key, value)

    def on_tuple[L](self: inout[Self], query: L) -> None:
        self.on_list(query)

    def on_whole_tuple[L](self: inout[Self], query: L) -> None:
        self.on_list(query)

    def on_other[T](self: inout[Self], query: T) -> None:
        for key, value in query:
            self.add(key, value)


def urlencode[Q](
    query: Q,
    doseq: bool = False,
    safe: str = "",
    encoding: str | None = None,
    errors: str | None = None,
    quote_via: Callable[[str | bytes, str], str] = quote_plus,
) -> str:
    encoder = Encoder(doseq, safe, quote_via, encoding or "utf-8" if encoding or errors else "", errors or "strict")
    raw_visit(encoder, query)
    return "&".join(encoder.parts)


def host_of(netloc: str) -> tuple[str, str]:
    given = netloc.rpartition("@")[2]
    _, opening, bracketed = given.partition("[")
    if opening:
        host, _, rest = bracketed.partition("]")
        return host, rest.partition(":")[2]
    host, _, port = given.partition(":")
    return host, port


def user_of(netloc: str) -> str | None:
    given, mark, _ = netloc.rpartition("@")
    return given.partition(":")[0] if mark else None


def password_of(netloc: str) -> str | None:
    given = netloc.rpartition("@")[0]
    _, mark, password = given.partition(":")
    return password if mark else None


def hostname_of(netloc: str) -> str | None:
    host = host_of(netloc)[0]
    if not host:
        return None
    name, percent, zone = host.partition("%")
    return name.lower() + percent + zone


def port_of(netloc: str) -> int | None:
    port = host_of(netloc)[1]
    if not port:
        return None
    if not (port.isdigit() and port.isascii()):
        raise ValueError(f"Port could not be cast to integer value as {port!r}")
    number = int(port.lstrip("0")[:6] or "0")
    if number > 65535:
        raise ValueError("Port out of range 0-65535")
    return number


class SplitResult(NamedTuple):
    scheme: str
    netloc: str
    path: str
    query: str
    fragment: str

    @property
    def username(self) -> str | None:
        return user_of(self.netloc)

    @property
    def password(self) -> str | None:
        return password_of(self.netloc)

    @property
    def hostname(self) -> str | None:
        return hostname_of(self.netloc)

    @property
    def port(self) -> int | None:
        return port_of(self.netloc)

    def geturl(self) -> str:
        return urlunsplit(self)


class ParseResult(NamedTuple):
    scheme: str
    netloc: str
    path: str
    params: str
    query: str
    fragment: str

    @property
    def username(self) -> str | None:
        return user_of(self.netloc)

    @property
    def password(self) -> str | None:
        return password_of(self.netloc)

    @property
    def hostname(self) -> str | None:
        return hostname_of(self.netloc)

    @property
    def port(self) -> int | None:
        return port_of(self.netloc)

    def geturl(self) -> str:
        return urlunparse(self)


class DefragResult(NamedTuple):
    url: str
    fragment: str

    def geturl(self) -> str:
        return f"{self.url}#{self.fragment}" if self.fragment else self.url


class Address(NamedTuple):
    scheme: str | None
    netloc: str | None
    path: str
    query: str | None
    fragment: str | None

    def text(self) -> str:
        made = self.path
        netloc = self.netloc
        if netloc is not None:
            made = "//" + netloc + ("/" if made and made[:1] != "/" else "") + made
        elif made[:2] == "//":
            made = "//" + made
        scheme, query, fragment = self.scheme, self.query, self.fragment
        if scheme:
            made = scheme + ":" + made
        if query is not None:
            made = made + "?" + query
        return made if fragment is None else made + "#" + fragment


def without_breaks(text: str) -> str:
    return text.replace("\t", "").replace("\r", "").replace("\n", "")


def scheme_size(url: str) -> int:
    at = url.find(":")
    if at <= 0 or not (url[0].isascii() and url[0].isalpha()):
        return 0
    return at if all(mark in SCHEME_CHARS for mark in url[:at]) else 0


def check_bracketed(netloc: str) -> None:
    given = netloc.rpartition("@")[2]
    before, opening, bracketed = given.partition("[")
    host = given.partition(":")[0]
    if opening:
        host, _, port = bracketed.partition("]")
        if before or port and not port.startswith(":"):
            raise ValueError("Invalid IPv6 URL")
    if host.startswith(("v", "V")):
        version, dot, rest = host[1:].partition(".")
        if not version or version.strip("0123456789abcdefABCDEF") or not dot or not rest or "\n" in rest:
            raise ValueError("IPvFuture address is invalid")
    elif isinstance(ipaddress.ip_address(host), ipaddress.IPv4Address):
        raise ValueError("An IPv4 address cannot be in brackets")


def check_netloc(netloc: str) -> None:
    if ("[" in netloc) != ("]" in netloc):
        raise ValueError("Invalid IPv6 URL")
    if "[" in netloc:
        check_bracketed(netloc)
    if not netloc.isascii() and any(mark in CHANGED_MARKS for mark in netloc):
        raise ValueError(f"netloc '{netloc}' contains invalid characters under NFKC normalization")


def address_of(url: str, scheme: str | None, allow_fragments: bool) -> Address:
    rest = without_breaks(url.lstrip(SPACES))
    chosen = None if scheme is None else without_breaks(scheme.strip(SPACES))
    size = scheme_size(rest)
    if size > 0:
        chosen = rest[:size].lower()
        rest = rest[size + 1 :]
    netloc: str | None = None
    if rest[:2] == "//":
        ends = [at for at in [rest.find(mark, 2) for mark in "/?#"] if at >= 0]
        end = min(ends) if ends else len(rest)
        held = rest[2:end]
        check_netloc(held)
        netloc = held
        rest = rest[end:]
    fragment: str | None = None
    query: str | None = None
    if allow_fragments and "#" in rest:
        rest, _, told = rest.partition("#")
        fragment = told
    if "?" in rest:
        rest, _, asked = rest.partition("?")
        query = asked
    return Address(chosen, netloc, rest, query, fragment)


def urlsplit(url: str, scheme: str = "", allow_fragments: bool = True) -> SplitResult:
    made = address_of(url, scheme, allow_fragments)
    return SplitResult(made.scheme or "", made.netloc or "", made.path, made.query or "", made.fragment or "")


def params_cut(path: str) -> int:
    return path.find(";", path.rfind("/") + 1)


def urlparse(url: str, scheme: str = "", allow_fragments: bool = True) -> ParseResult:
    found, netloc, path, query, fragment = urlsplit(url, scheme, allow_fragments)
    cut = params_cut(path) if found in USES_PARAMS else -1
    if cut < 0:
        return ParseResult(found, netloc, path, "", query, fragment)
    return ParseResult(found, netloc, path[:cut], path[cut + 1 :], query, fragment)


def urlunsplit[C: (SplitResult, tuple[str, str, str, str, str])](components: C) -> str:
    scheme, netloc, path, query, fragment = components
    has_slashes = bool(netloc) or bool(scheme) and scheme in USES_NETLOC and (not path or path[:1] == "/")
    return Address(scheme or None, netloc if has_slashes else None, path, query or None, fragment or None).text()


def urlunparse[C: (ParseResult, tuple[str, str, str, str, str, str])](components: C) -> str:
    scheme, netloc, path, params, query, fragment = components
    whole = f"{path};{params}" if params else path
    return urlunsplit((scheme, netloc, whole, query, fragment))


def resolved_path(base: str, path: str) -> str:
    segments = path.split("/")
    if path[:1] != "/":
        above = base.split("/")
        if above[-1]:
            above.pop()
        joined = above + segments
        last = len(joined) - 1
        segments = [one for at, one in enumerate(joined) if at == 0 or at == last or one]
    made: list[str] = []
    for one in segments:
        if one == "..":
            if made:
                made.pop()
        elif one != ".":
            made.append(one)
    if segments[-1] in (".", ".."):
        made.append("")
    return "/".join(made) or "/"


def urljoin(base: str, url: str, allow_fragments: bool = True) -> str:
    if not base or not url:
        return base + url
    start = address_of(base, None, allow_fragments)
    made = address_of(url, None, allow_fragments)
    scheme = made.scheme if made.scheme is not None else start.scheme
    if scheme != start.scheme or scheme and scheme not in USES_RELATIVE:
        return url
    netloc = made.netloc
    if not scheme or scheme in USES_NETLOC:
        if netloc:
            return Address(scheme, netloc, made.path, made.query, made.fragment).text()
        netloc = start.netloc
    if made.path:
        return Address(scheme, netloc, resolved_path(start.path, made.path), made.query, made.fragment).text()
    if made.query is not None:
        return Address(scheme, netloc, start.path, made.query, made.fragment).text()
    fragment = made.fragment if made.fragment is not None else start.fragment
    return Address(scheme, netloc, start.path, start.query, fragment).text()


def urldefrag(url: str) -> DefragResult:
    if "#" not in url:
        return DefragResult(url, "")
    made = address_of(url, None, True)
    return DefragResult(Address(made.scheme, made.netloc, made.path, made.query, None).text(), made.fragment or "")
