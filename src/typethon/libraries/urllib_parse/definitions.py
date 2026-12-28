from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import Final, TypeVar

from typethon.libraries.ipaddress.words.definitions import HEX_LETTERS, AddressValueError, address_parts

T = TypeVar("T")

SCHEME_CHARS: Final = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+-."
UNRESERVED: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~"
HEX_DIGITS: Final = "0123456789ABCDEF"
CHANGED_MARKS: Final = (
    "\u2047\u2048\u2049\u2100\u2101\u2105\u2106\u2a74\ufe13\ufe16\ufe55\ufe56\ufe5f\ufe6b\uff03\uff0f\uff1a\uff1f\uff20"
)
PYTHON: Final = 311
ALWAYS_SLASHES: int = 1
KEEPS_EMPTY: int = 0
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


def hex_value(c: int) -> int:
    if c >= 48 and c <= 57:
        return c - 48
    if c >= 65 and c <= 70:
        return c - 55
    if c >= 97 and c <= 102:
        return c - 87
    return -1


def quote_bytes(data: bytes, safe: str) -> str:
    out: list[str] = []
    for b in data:
        c = chr(b)
        if b < 128 and (c in UNRESERVED or c in safe):
            out.append(c)
        else:
            out.append("%" + HEX_DIGITS[b // 16] + HEX_DIGITS[b % 16])
    return "".join(out)


def quote(string: str, safe: str = "/") -> str:
    if string == "":
        return string
    return quote_bytes(string.encode(), safe)


def quote_plus(string: str, safe: str = "") -> str:
    if " " not in string:
        return quote(string, safe)
    return quote(string, safe + " ").replace(" ", "+")


def quote_from_bytes(bs: bytes, safe: str = "/") -> str:
    return quote_bytes(bs, safe)


def unquote_to_bytes(string: str) -> bytes:
    raw = string.encode()
    size = len(raw)
    items: list[int] = []
    i = 0
    while i < size:
        c = raw[i]
        if c == 37 and i + 2 < size:
            high = hex_value(raw[i + 1])
            low = hex_value(raw[i + 2])
            if high >= 0 and low >= 0:
                items.append(high * 16 + low)
                i += 3
                continue
        items.append(c)
        i += 1
    return bytes(items)


def unquote(string: str) -> str:
    if "%" not in string:
        return string
    return unquote_to_bytes(string).decode("utf-8", errors="replace")


def unquote_plus(string: str) -> str:
    return unquote(string.replace("+", " "))


def decoded(data: bytes, encoding: str, errors: str) -> str:
    if errors == "strict":
        return data.decode(encoding)
    if errors == "ignore":
        return data.decode(encoding, errors="ignore")
    if errors == "replace":
        return data.decode(encoding, errors="replace")
    try:
        return data.decode(encoding)
    except UnicodeDecodeError:
        if errors in ("backslashreplace", "surrogateescape", "surrogatepass", "xmlcharrefreplace", "namereplace"):
            raise NotImplementedError(f"typethon decodes with strict, ignore or replace, not '{errors}'") from None
        raise LookupError(f"unknown error handler name '{errors}'") from None


def run_end(string: str, start: int) -> int:
    ascii_run = string[start] < "\x80"
    i = start
    while i < len(string) and (string[i] < "\x80") == ascii_run:
        i += 1
    return i


def unquote__decoded(string: str, encoding: str | None = "utf-8", errors: str | None = "replace") -> str:
    if "%" not in string:
        return string
    codec = "utf-8" if encoding is None else encoding
    handler = "replace" if errors is None else errors
    out: list[str] = []
    start = 0
    while start < len(string):
        end = run_end(string, start)
        part = string[start:end]
        out.append(decoded(unquote_to_bytes(part), codec, handler) if part[0] < "\x80" else part)
        start = end
    return "".join(out)


def unquote_plus__decoded(string: str, encoding: str | None = "utf-8", errors: str | None = "replace") -> str:
    return unquote__decoded(string.replace("+", " "), encoding, errors)


def parse_qsl(
    qs: str,
    keep_blank_values: bool = False,
    strict_parsing: bool = False,
    max_num_fields: int | None = None,
    separator: str = "&",
) -> list[tuple[str, str]]:
    if separator == "":
        raise ValueError("Separator must be of type string or bytes.")
    out: list[tuple[str, str]] = []
    if qs == "":
        return out
    if max_num_fields is not None:
        if max_num_fields < 1 + qs.count(separator):
            raise ValueError("Max number of fields exceeded")
    for name_value in qs.split(separator):
        if name_value != "" or strict_parsing:
            name, has_eq, value = name_value.partition("=")
            if has_eq == "" and strict_parsing:
                raise ValueError(f"bad query field: {name_value!r}")
            if value != "" or keep_blank_values:
                out.append((unquote_plus(name), unquote_plus(value)))
    return out


def parse_qs(
    qs: str,
    keep_blank_values: bool = False,
    strict_parsing: bool = False,
    max_num_fields: int | None = None,
    separator: str = "&",
) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for name, value in parse_qsl(qs, keep_blank_values, strict_parsing, max_num_fields, separator):
        if name in result:
            result[name].append(value)
        else:
            result[name] = [value]
    return result


def urlencode(query: Sequence[tuple[str, T]], doseq: bool = False, safe: str = "") -> str:
    return "&".join([quote_plus(key, safe) + "=" + quote_plus(str(value), safe) for key, value in query])


def urlencode__mapping(query: dict[str, T], doseq: bool = False, safe: str = "") -> str:
    parts: list[str] = []
    for key, value in query.items():
        parts.append(quote_plus(str(key), safe) + "=" + quote_plus(str(value), safe))
    return "&".join(parts)


def urlencode__quoted(
    query: Sequence[tuple[str, T]], doseq: bool = False, safe: str = "", *, quote_via: Callable[[str, str], str]
) -> str:
    return "&".join([quote_via(key, safe) + "=" + quote_via(str(value), safe) for key, value in query])


def urlencode__quoted__mapping(
    query: dict[str, T], doseq: bool = False, safe: str = "", *, quote_via: Callable[[str, str], str]
) -> str:
    parts: list[str] = []
    for key, value in query.items():
        parts.append(quote_via(str(key), safe) + "=" + quote_via(str(value), safe))
    return "&".join(parts)


def urlencode__doseq(query: dict[str, list[str]], doseq: bool = True, safe: str = "") -> str:
    if not doseq:
        return urlencode__mapping(query, False, safe)
    parts: list[str] = []
    for key, values in query.items():
        for value in values:
            parts.append(quote_plus(str(key), safe) + "=" + quote_plus(value, safe))
    return "&".join(parts)


def strip_controls(text: str, left: bool, right: bool) -> str:
    start = 0
    end = len(text)
    while left and start < end and ord(text[start]) <= 32:
        start += 1
    while right and end > start and ord(text[end - 1]) <= 32:
        end -= 1
    return text[start:end]


def splitnetloc(url: str, start: int) -> tuple[str, str]:
    delim = len(url)
    for c in "/?#":
        found = url.find(c, start)
        if found >= 0:
            delim = min(delim, found)
    return url[start:delim], url[delim:]


def splitparams(url: str) -> tuple[str, str]:
    i = url.find(";")
    if "/" in url:
        i = url.find(";", url.rfind("/"))
        if i < 0:
            return url, ""
    return url[:i], url[i + 1 :]


def is_future_address(hostname: str) -> bool:
    version, dot, rest = hostname[1:].partition(".")
    return version != "" and version.strip(HEX_LETTERS) == "" and dot != "" and rest != "" and "\n" not in rest


def check_bracketed_host(hostname: str) -> None:
    if hostname.startswith("v") or (PYTHON >= 313 and hostname.startswith("V")):
        if not is_future_address(hostname):
            raise ValueError("IPvFuture address is invalid")
        return
    try:
        address_parts(hostname, 32)
    except AddressValueError:
        pass
    else:
        raise ValueError("An IPv4 address cannot be in brackets")
    try:
        address_parts(hostname, 128)
    except AddressValueError:
        raise ValueError(f"{hostname!r} does not appear to be an IPv4 or IPv6 address") from None


def check_bracketed(netloc: str) -> None:
    hostinfo = netloc.rpartition("@")[2]
    before, opening, bracketed = hostinfo.partition("[")
    if opening != "":
        if before != "":
            raise ValueError("Invalid IPv6 URL")
        hostname, _, port = bracketed.partition("]")
        if port != "" and not port.startswith(":"):
            raise ValueError("Invalid IPv6 URL")
        check_bracketed_host(hostname)
    else:
        check_bracketed_host(hostinfo.partition(":")[0])


def unsplit(scheme: str, netloc: str, url: str, query: str, fragment: str) -> str:
    result = url
    slashes = scheme != "" and scheme in USES_NETLOC and (ALWAYS_SLASHES == 1 or url == "" or url[:1] == "/")
    if netloc != "" or slashes or result[:2] == "//":
        if result != "" and result[:1] != "/":
            result = "/" + result
        result = "//" + netloc + result
    if scheme != "":
        result = scheme + ":" + result
    if query != "":
        result = result + "?" + query
    if fragment != "":
        result = result + "#" + fragment
    return result


def unparse(scheme: str, netloc: str, url: str, params: str, query: str, fragment: str) -> str:  # noqa: PLR0913
    path = url
    if params != "":
        path = path + ";" + params
    return unsplit(scheme, netloc, path, query, fragment)


def netloc_username(netloc: str) -> str | None:
    userinfo, have_info, _ = netloc.rpartition("@")
    if have_info == "":
        return None
    return userinfo.partition(":")[0]


def netloc_password(netloc: str) -> str | None:
    userinfo, have_info, _ = netloc.rpartition("@")
    if have_info == "":
        return None
    password = userinfo.partition(":")
    if password[1] == "":
        return None
    return password[2]


def netloc_host(netloc: str) -> tuple[str, str]:
    hostinfo = netloc.rpartition("@")[2]
    opened = hostinfo.partition("[")
    bracketed = opened[2]
    if opened[1] != "":
        closed = bracketed.partition("]")
        return closed[0], closed[2].partition(":")[2]
    split = hostinfo.partition(":")
    return split[0], split[2]


def netloc_hostname(netloc: str) -> str | None:
    hostname = netloc_host(netloc)[0]
    if hostname == "":
        return None
    name, percent, zone = hostname.partition("%")
    return name.lower() + percent + zone


def netloc_port(netloc: str) -> int | None:
    port = netloc_host(netloc)[1]
    if port == "":
        return None
    if not (port.isdigit() and port.isascii()):
        raise ValueError(f"Port could not be cast to integer value as {port!r}")
    number = int(port.lstrip("0")[:6] or "0")
    if number > 65535:
        raise ValueError("Port out of range 0-65535")
    return number


class SplitResult:
    def __init__(self, scheme: str, netloc: str, path: str, query: str, fragment: str) -> None:
        self.scheme: str = scheme
        self.netloc: str = netloc
        self.path: str = path
        self.query: str = query
        self.fragment: str = fragment

    @property
    def username(self) -> str | None:
        return netloc_username(self.netloc)

    @property
    def password(self) -> str | None:
        return netloc_password(self.netloc)

    @property
    def hostname(self) -> str | None:
        return netloc_hostname(self.netloc)

    @property
    def port(self) -> int | None:
        return netloc_port(self.netloc)

    def _replace(
        self,
        scheme: str | None = None,
        netloc: str | None = None,
        path: str | None = None,
        query: str | None = None,
        fragment: str | None = None,
    ) -> SplitResult:
        return SplitResult(
            self.scheme if scheme is None else scheme,
            self.netloc if netloc is None else netloc,
            self.path if path is None else path,
            self.query if query is None else query,
            self.fragment if fragment is None else fragment,
        )

    def geturl(self) -> str:
        return unsplit(self.scheme, self.netloc, self.path, self.query, self.fragment)

    def __len__(self) -> int:
        return 5

    def __getitem__(self, index: int) -> str:
        items = [self.scheme, self.netloc, self.path, self.query, self.fragment]
        if index >= 5 or index < -5:
            raise IndexError("tuple index out of range")
        return items[index]

    def __iter__(self) -> Iterator[str]:
        yield self.scheme
        yield self.netloc
        yield self.path
        yield self.query
        yield self.fragment

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SplitResult):
            return NotImplemented
        return (
            self.scheme == other.scheme
            and self.netloc == other.netloc
            and self.path == other.path
            and self.query == other.query
            and self.fragment == other.fragment
        )

    def __repr__(self) -> str:
        return (
            f"SplitResult(scheme={self.scheme!r}, netloc={self.netloc!r}, path={self.path!r}, "
            f"query={self.query!r}, fragment={self.fragment!r})"
        )


class ParseResult:
    def __init__(  # noqa: PLR0913
        self, scheme: str, netloc: str, path: str, params: str, query: str, fragment: str
    ) -> None:
        self.scheme: str = scheme
        self.netloc: str = netloc
        self.path: str = path
        self.params: str = params
        self.query: str = query
        self.fragment: str = fragment

    @property
    def username(self) -> str | None:
        return netloc_username(self.netloc)

    @property
    def password(self) -> str | None:
        return netloc_password(self.netloc)

    @property
    def hostname(self) -> str | None:
        return netloc_hostname(self.netloc)

    @property
    def port(self) -> int | None:
        return netloc_port(self.netloc)

    def _replace(  # noqa: PLR0913
        self,
        scheme: str | None = None,
        netloc: str | None = None,
        path: str | None = None,
        params: str | None = None,
        query: str | None = None,
        fragment: str | None = None,
    ) -> ParseResult:
        return ParseResult(
            self.scheme if scheme is None else scheme,
            self.netloc if netloc is None else netloc,
            self.path if path is None else path,
            self.params if params is None else params,
            self.query if query is None else query,
            self.fragment if fragment is None else fragment,
        )

    def geturl(self) -> str:
        return unparse(self.scheme, self.netloc, self.path, self.params, self.query, self.fragment)

    def __len__(self) -> int:
        return 6

    def __getitem__(self, index: int) -> str:
        items = [self.scheme, self.netloc, self.path, self.params, self.query, self.fragment]
        if index >= 6 or index < -6:
            raise IndexError("tuple index out of range")
        return items[index]

    def __iter__(self) -> Iterator[str]:
        yield self.scheme
        yield self.netloc
        yield self.path
        yield self.params
        yield self.query
        yield self.fragment

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ParseResult):
            return NotImplemented
        return (
            self.scheme == other.scheme
            and self.netloc == other.netloc
            and self.path == other.path
            and self.params == other.params
            and self.query == other.query
            and self.fragment == other.fragment
        )

    def __repr__(self) -> str:
        return (
            f"ParseResult(scheme={self.scheme!r}, netloc={self.netloc!r}, path={self.path!r}, "
            f"params={self.params!r}, query={self.query!r}, fragment={self.fragment!r})"
        )


class DefragResult:
    def __init__(self, url: str, fragment: str) -> None:
        self.url: str = url
        self.fragment: str = fragment

    def _replace(
        self,
        url: str | None = None,
        fragment: str | None = None,
    ) -> DefragResult:
        return DefragResult(
            self.url if url is None else url,
            self.fragment if fragment is None else fragment,
        )

    def geturl(self) -> str:
        if self.fragment != "":
            return self.url + "#" + self.fragment
        return self.url

    def __len__(self) -> int:
        return 2

    def __getitem__(self, index: int) -> str:
        items = [self.url, self.fragment]
        if index >= 2 or index < -2:
            raise IndexError("tuple index out of range")
        return items[index]

    def __iter__(self) -> Iterator[str]:
        yield self.url
        yield self.fragment

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, DefragResult):
            return NotImplemented
        return self.url == other.url and self.fragment == other.fragment

    def __repr__(self) -> str:
        return f"DefragResult(url={self.url!r}, fragment={self.fragment!r})"


def scheme_of(rest: str) -> str:
    i = rest.find(":")
    if i <= 0 or not (rest[0].isascii() and rest[0].isalpha()):
        return ""
    for c in rest[:i]:
        if c not in SCHEME_CHARS:
            return ""
    return rest[:i].lower()


def check_netloc(netloc: str) -> None:
    if ("[" in netloc and "]" not in netloc) or ("]" in netloc and "[" not in netloc):
        raise ValueError("Invalid IPv6 URL")
    if "[" in netloc and "]" in netloc:
        check_bracketed(netloc)
    if not netloc.isascii() and any(c in CHANGED_MARKS for c in netloc):
        raise ValueError(f"netloc {netloc!r} contains invalid characters under NFKC normalization")


def urlsplit(url: str, scheme: str = "", allow_fragments: bool = True) -> SplitResult:
    rest = strip_controls(url, True, False)
    chosen = strip_controls(scheme, True, True)
    for removed in ("\t", "\r", "\n"):
        rest = rest.replace(removed, "")
        chosen = chosen.replace(removed, "")
    found = scheme_of(rest)
    if found != "":
        chosen = found
        rest = rest[len(found) + 1 :]
    netloc = ""
    query = ""
    fragment = ""
    if rest[:2] == "//":
        netloc, rest = splitnetloc(rest, 2)
        check_netloc(netloc)
    if allow_fragments and "#" in rest:
        cut = rest.partition("#")
        rest = cut[0]
        fragment = cut[2]
    if "?" in rest:
        cut = rest.partition("?")
        rest = cut[0]
        query = cut[2]
    return SplitResult(chosen, netloc, rest, query, fragment)


def urlparse(url: str, scheme: str = "", allow_fragments: bool = True) -> ParseResult:
    split = urlsplit(url, scheme, allow_fragments)
    path = split.path
    params = ""
    if split.scheme in USES_PARAMS and ";" in path:
        path, params = splitparams(path)
    return ParseResult(split.scheme, split.netloc, path, params, split.query, split.fragment)


def urlunsplit(components: tuple[str, str, str, str, str] | SplitResult) -> str:
    if isinstance(components, SplitResult):
        return components.geturl()
    scheme, netloc, url, query, fragment = components
    return unsplit(scheme, netloc, url, query, fragment)


def urlunparse(components: tuple[str, str, str, str, str, str] | ParseResult) -> str:
    if isinstance(components, ParseResult):
        return components.geturl()
    scheme, netloc, url, params, query, fragment = components
    return unparse(scheme, netloc, url, params, query, fragment)


class Written:
    def __init__(self, url: str, allow_fragments: bool) -> None:
        split = urlsplit(url, "", allow_fragments)
        rest = strip_controls(url, True, False)
        self.scheme: str = split.scheme
        self.netloc: str | None = split.netloc
        self.path: str = split.path
        self.query: str | None = split.query
        self.fragment: str | None = split.fragment
        for removed in ("\t", "\r", "\n"):
            rest = rest.replace(removed, "")
        found = scheme_of(rest)
        rest = rest[len(found) + 1 :] if found != "" else rest
        before, mark, _ = rest.partition("#")
        if mark == "" or not allow_fragments:
            self.fragment = None
        if "?" not in (before if allow_fragments else rest):
            self.query = None
        if rest[:2] != "//":
            self.netloc = None

    def text(self) -> str:
        result = self.path
        netloc = self.netloc
        if netloc is not None:
            result = "//" + netloc + ("/" if result != "" and result[:1] != "/" else "") + result
        elif result[:2] == "//":
            result = "//" + result
        if self.scheme != "":
            result = self.scheme + ":" + result
        query, fragment = self.query, self.fragment
        result = result if query is None else result + "?" + query
        return result if fragment is None else result + "#" + fragment


def joined_as_written(base: str, url: str, allow_fragments: bool) -> str:
    start, made = Written(base, allow_fragments), Written(url, allow_fragments)
    if made.scheme == "":
        made.scheme = start.scheme
    if made.scheme != start.scheme or made.scheme not in USES_RELATIVE:
        return url
    if made.scheme in USES_NETLOC:
        if made.netloc is not None and made.netloc != "":
            return made.text()
        made.netloc = start.netloc
    if made.path != "":
        made.path = resolved_path(merged_segments(start.path, made.path))
        return made.text()
    made.path = start.path
    if made.query is None:
        made.query = start.query
        if made.fragment is None:
            made.fragment = start.fragment
    return made.text()


def urldefrag(url: str) -> DefragResult:
    if "#" not in url:
        return DefragResult(url, "")
    if KEEPS_EMPTY == 1:
        written = Written(url, True)
        fragment = written.fragment
        written.fragment = None
        return DefragResult(written.text(), "" if fragment is None else fragment)
    parsed = urlparse(url)
    return DefragResult(
        unparse(parsed.scheme, parsed.netloc, parsed.path, parsed.params, parsed.query, ""), parsed.fragment
    )


def merged_segments(base_path: str, path: str) -> list[str]:
    if path[:1] == "/":
        return path.split("/")
    base_parts = base_path.split("/")
    if base_parts[-1] != "":
        base_parts.pop()
    joined = base_parts + path.split("/")
    segments: list[str] = []
    for k in range(len(joined)):
        if k == 0 or k == len(joined) - 1 or joined[k] != "":
            segments.append(joined[k])
    return segments


def resolved_path(segments: list[str]) -> str:
    resolved: list[str] = []
    for seg in segments:
        if seg == "..":
            if len(resolved) > 0:
                resolved.pop()
        elif seg != ".":
            resolved.append(seg)
    if segments[-1] == "." or segments[-1] == "..":
        resolved.append("")
    joined_path = "/".join(resolved)
    return joined_path if joined_path != "" else "/"


def urljoin(base: str, url: str, allow_fragments: bool = True) -> str:
    if base == "" or url == "":
        return base + url
    if KEEPS_EMPTY == 1:
        return joined_as_written(base, url, allow_fragments)
    bparsed = urlparse(base, "", allow_fragments)
    parsed = urlparse(url, bparsed.scheme, allow_fragments)
    scheme = parsed.scheme
    netloc = parsed.netloc
    if scheme != bparsed.scheme or scheme not in USES_RELATIVE:
        return url
    if scheme in USES_NETLOC:
        if netloc != "":
            return unparse(scheme, netloc, parsed.path, parsed.params, parsed.query, parsed.fragment)
        netloc = bparsed.netloc
    if parsed.path == "" and parsed.params == "":
        query = parsed.query if parsed.query != "" else bparsed.query
        return unparse(scheme, netloc, bparsed.path, bparsed.params, query, parsed.fragment)
    path = resolved_path(merged_segments(bparsed.path, parsed.path))
    return unparse(scheme, netloc, path, parsed.params, parsed.query, parsed.fragment)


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
    "unquote__decoded",
    "unquote_plus",
    "unquote_plus__decoded",
    "unquote_to_bytes",
    "urldefrag",
    "urlencode",
    "urlencode__doseq",
    "urlencode__quoted",
    "urljoin",
    "urlparse",
    "urlsplit",
    "urlunparse",
    "urlunsplit",
]
