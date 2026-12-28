from dataclasses import dataclass


@dataclass(frozen=True)
class Edition:
    library: str
    added: str
    forms: dict[str, str]


NEWER_SOURCE = r"""
from ipaddress import IPv4Address as ttw__IPv4Address, IPv4Network as ttw__IPv4Network
from ipaddress import IPv6Address as ttw__IPv6Address, IPv6Network as ttw__IPv6Network


def ttw__httpx_lines(text: str, most: int | None) -> list[str]:
    lines = text.splitlines()
    for line in lines:
        if most is not None and len(line) > most:
            raise HttpxDecodingError(f"Line exceeded the {most} character limit.")
    return lines


def ttw__httpx_letters(name: str, value: str) -> None:
    said = ""
    try:
        value.encode("ascii")
        return
    except UnicodeEncodeError as e:
        said = str(e)
    raise UnicodeEncodeError(f"{said} (header {name!r})")


def ttw__httpx_kind_of(kind: str) -> str:
    if any([(letter < " " and letter != "\t") or letter == "\x7f" for letter in kind]):
        raise ValueError("Invalid control character in multipart header value.")
    return kind


def ttw__httpx_place(url: str) -> tuple[str, str]:
    scheme, _, rest = url.partition("://")
    for mark in "/?#":
        rest = rest.partition(mark)[0]
    place = rest.rpartition("@")[2].lower()
    if place.startswith("["):
        host, _, after = place[1:].partition("]")
        port = after.removeprefix(":")
    else:
        host, _, port = place.partition(":")
    usual = "443" if scheme.lower() == "https" else "80"
    return host, "" if port == usual else port


def ttw__httpx_moved(client: int, asked: str, reached: str) -> bool:
    whole = ttw__http_normal(client, asked)
    secure = whole.startswith("https:") == reached.startswith("https:")
    return not secure or ttw__httpx_place(whole) != ttw__httpx_place(reached)


def ttw__httpx_covers(network: str, host: str) -> bool:
    plain, slash, bits = network.partition("/")
    if slash != "" and not bits.isdigit():
        return False
    try:
        if ":" in plain:
            return ttw__IPv6Address(host) in ttw__IPv6Network(network, strict=False)
        return ttw__IPv4Address(host) in ttw__IPv4Network(network, strict=False)
    except ValueError:
        return False


def ttw__httpx_matches(pattern: str, host: str, port: str) -> bool:
    if pattern.startswith("["):
        inside, _, after = pattern[1:].partition("]")
        if after.startswith("/"):
            return ttw__httpx_covers(inside + after, host)
        return after in ("", ":" + port) and ttw__httpx_covers(inside, host)
    name, _, wanted = pattern.lower().partition(":")
    if wanted != "" and wanted != port:
        return False
    if name == "" or name == "*":
        return True
    if name.startswith("*."):
        return host.endswith(name[1:]) and host != name[1:]
    if name.startswith("*"):
        return host == name[1:] or host.endswith("." + name[1:])
    return host == name


def ttw__httpx_passes(entry: str, scheme: str, host: str, port: str) -> bool:
    kind, mark, rest = entry.partition("://")
    if mark != "":
        if kind.lower() != "all" and kind.lower() != scheme:
            return False
        return ttw__httpx_covers(rest, host) or ttw__httpx_matches(rest.removesuffix("/"), host, port)
    plain = entry.partition("/")[0]
    if ttw__httpx_covers(plain, plain):
        return ttw__httpx_covers(entry, host)
    if entry.startswith("["):
        return ttw__httpx_matches(entry, host, port)
    if "/" in entry:
        return False
    exact = entry.startswith("*.") or entry.lower() == "localhost"
    return ttw__httpx_matches(entry if exact else "*" + entry, host, port)


def ttw__httpx_env_proxy(scheme: str, url: str) -> str:
    host, port = ttw__httpx_place(url)
    entries = [part.strip() for part in ttw__http_env("no_proxy").split(",")]
    for entry in entries:
        if entry == "*" or (entry != "" and ttw__httpx_passes(entry, scheme, host, port)):
            return ""
    return ttw__http_env(scheme + "_proxy") or ttw__http_env("all_proxy")
"""

HTTPX = Edition(
    "httpx",
    "",
    {
        "library": "httpx",
        "agent": "python-httpx/0.29.0",
        "style": "1",
        "limited": "",
        "lines": "self.text.splitlines()",
        "undecoded": 'ttw__http_codec(charset) == ""',
        "encoded": 'value.encode("ascii")',
        "kind": "kind",
        "found": "ttw__http_env_proxy(scheme, ttw__http_host(url))",
        "field": "name",
        "held": "value",
        "elsewhere": "",
        "unknown": "KeyError(algorithm.upper())",
    },
)
HTTPX2 = Edition(
    "httpx2",
    NEWER_SOURCE,
    {
        "library": "httpx2",
        "agent": "python-httpx2/2.18.2",
        "style": "4",
        "limited": ", max_line_length: int | None = 1048576",
        "lines": "ttw__httpx_lines(self.text, max_line_length)",
        "undecoded": 'ttw__http_codec(charset) in ("", "utf-7")',
        "encoded": "ttw__httpx_letters(name, value)",
        "kind": "ttw__httpx_kind_of(kind)",
        "found": "ttw__httpx_env_proxy(scheme, url)",
        "field": "name.strip().lower()",
        "held": "value.strip()",
        "elsewhere": " or ttw__httpx_moved(client, url, raw.url)",
        "unknown": 'HttpxProtocolError(f"Unsupported digest auth algorithm {algorithm!r}")',
    },
)
EDITIONS = {edition.library: edition for edition in (HTTPX, HTTPX2)}
