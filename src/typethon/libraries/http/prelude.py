import codecs
import encodings
from encodings.aliases import aliases
from pkgutil import iter_modules
from string import Template

from typethon.middle.limits import AS_INT, AS_SYSTEM, Kept, Param, Result, Waits
from typethon.middle.natives import Natives, native
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, NONE, STR, CoroT

CALLS, WAITING = "client/http_calls.h", "client/http_async.h"
SIGNATURES: dict[str, tuple[tuple[Param, ...], Result, str]] = {
    "open_client": ((BOOL, AS_INT, STR), INT, "open_client"),
    "close_client": ((INT,), NONE, "close_client"),
    "closed": ((INT,), BOOL, "closed"),
    "start": ((Kept(INT), STR, STR, STR, STR, BYTES, FLOAT, BOOL, INT), INT, "start"),
    "run": ((INT,), Waits(NONE), "run"),
    "wait": ((INT,), CoroT("$future_net", NONE, native="Anet"), "wait"),
    "release": ((INT,), NONE, "release"),
    "error": ((INT,), INT, "error"),
    "error_text": ((INT,), STR, "error_text"),
    "status": ((INT,), INT, "status"),
    "reason": ((INT,), STR, "reason"),
    "headers": ((INT,), STR, "headers"),
    "body": ((INT,), BYTES, "body"),
    "url": ((INT,), STR, "final_url"),
    "cookies": ((INT,), STR, "cookies"),
    "connect_within": ((INT, FLOAT), NONE, "connect_within"),
    "proxy": ((INT, BOOL, STR), STR, "proxy"),
    "note": ((INT, INT, STR), NONE, "note"),
    "noted": ((INT, INT), STR, "noted"),
    "verify": ((INT, BOOL), NONE, "verify"),
    "trust": ((INT, AS_SYSTEM), NONE, "trust"),
    "verifies": ((INT,), BOOL, "verifies"),
    "names": ((INT, BOOL), NONE, "names"),
    "jar": ((INT,), STR, "jar"),
    "jar_set": ((INT, STR, STR, STR, STR), NONE, "jar_set"),
    "jar_clear": ((INT,), NONE, "jar_clear"),
    "basic": ((STR, STR), STR, "basic"),
    "code": ((BYTES,), STR, "code"),
    "signed": ((INT, STR), NONE, "signed"),
    "keeps": ((INT,), Waits(BOOL), "keeps"),
    "forget": ((INT,), NONE, "forget"),
    "rest": ((INT,), NONE, "rest"),
    "answer": ((INT, STR), BOOL, "answer"),
    "hop": ((INT,), BOOL, "hop"),
    "method": ((INT,), STR, "method"),
    "json_fits": ((STR,), BOOL, "json_fits"),
}
NATIVES: Natives = {
    f"net_{name}": (native(params, result, f"tt_net_{c}", (WAITING if name == "wait" else CALLS,)),)
    for name, (params, result, c) in SIGNATURES.items()
}
CODECS = {"utf-8": "utf", "iso8859-1": "latin", "ascii": "ascii", "utf-7": "seven"}
GROUPS = (*CODECS.values(), "plain", "wide")
ASCII = bytes(range(128))
SPECIAL = {"aliases", "idna", "mbcs", "oem", "punycode", "raw_unicode_escape", "undefined", "unicode_escape"}

IMPORTS = """
import copy
import os
from collections.abc import Iterator, Mapping, Sequence
from typing import Any, Self, TypeVar
from urllib.parse import quote_plus
from typethon import inout, own

HttpT = TypeVar("HttpT")
"""

CORE = r"""
class HttpRaw:
    def __init__(
        self,
        error: int,
        text: str,
        status: int,
        reason: str,
        headers: str,
        content: bytes,
        url: str,
        cookies: str,
        method: str,
    ) -> None:
        self.error: int = error
        self.text: str = text
        self.status: int = status
        self.reason: str = reason
        self.headers: str = headers
        self.content: bytes = content
        self.url: str = url
        self.cookies: str = cookies
        self.method: str = method


class HttpPrepared:
    def __init__(self, url: str, headers: str, body: bytes) -> None:
        self.url: str = url
        self.headers: str = headers
        self.body: bytes = body


def ttw__http_raw(request: int) -> HttpRaw:
    raw = HttpRaw(
        ttw__native_net_error(request),
        ttw__native_net_error_text(request),
        ttw__native_net_status(request),
        ttw__native_net_reason(request),
        ttw__native_net_headers(request),
        ttw__native_net_body(request),
        ttw__native_net_url(request),
        ttw__native_net_cookies(request),
        ttw__native_net_method(request),
    )
    return raw


def ttw__http_send(
    client: int,
    method: str,
    url: str,
    headers: str,
    cookies: str,
    body: bytes,
    waits: tuple[float, float],
    follow: bool,
    redirects: int,
) -> HttpRaw:
    patience, within = ttw__http_patience(waits[0]), ttw__http_patience(waits[1])
    request = ttw__native_net_start(client, method, url, headers, cookies, body, within, follow, redirects)
    ttw__native_net_connect_within(request, patience)
    ttw__native_net_run(request)
    raw = ttw__http_raw(request)
    ttw__native_net_release(request)
    return raw


def ttw__http_limit(given: float | None) -> float:
    if given is None:
        return -1.0
    return min(given, -2.0) if given < 0.0 else given


def ttw__http_patience(limit: float) -> float:
    return limit if limit == -1.0 else ttw__native_fs_sock_patience(limit)


def ttw__http_delay(limit: float) -> float:
    return limit if limit == -1.0 else max(limit, 0.0)


def ttw__http_raw_pairs(blob: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for line in ttw__http_lines(blob):
        key, colon, value = line.partition(":")
        pairs.append((key.strip(), value.strip().replace("\r", "\r\n")))
    return pairs


def ttw__http_lines(blob: str) -> list[str]:
    return [line for line in blob.split("\n") if line != ""]


def ttw__http_name(line: str) -> str:
    return line.partition(":")[0].lower()


def ttw__http_packed(text: str) -> str:
    return text.replace("\x01", "\x011").replace("\x02", "\x012").replace("\x00", "\x010").replace("\n", "\x01n")


def ttw__http_unpacked(text: str) -> str:
    text = text.replace("\x01c", ":").replace("\x01n", "\n").replace("\x010", "\x00")
    return text.replace("\x012", "\x02").replace("\x011", "\x01")


def ttw__http_jar(cookies: dict[str, str] | None) -> str:
    if cookies is None:
        return ""
    return "".join([ttw__http_packed(key + "=" + value) + "\n" for key, value in cookies.items()])


def ttw__http_given(headers: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for line in ttw__http_lines(headers):
        key, colon, value = line.partition(": ")
        pairs.append((ttw__http_unpacked(key), ttw__http_unpacked(value)))
    return pairs


def ttw__http_cookie(cookies: str) -> str:
    return "; ".join([ttw__http_unpacked(line) for line in ttw__http_lines(cookies)])


def ttw__http_token(text: str) -> bool:
    for letter in text:
        if not letter.isascii() or not (letter.isalnum() or letter in "-!#$%&'*+.^_`|~"):
            return False
    return text != ""


def ttw__http_fits(headers: str, cookies: str) -> None:
    for name, value in ttw__http_given(headers):
        name.encode("ascii")
        value.encode("latin-1")
    ttw__http_cookie(cookies).encode("latin-1")


def ttw__http_breaks(text: str) -> bool:
    return "\n" in text or "\r" in text


def ttw__http_header(name: str, value: str) -> None:
    key = name.encode("ascii")
    if name == "" or name[0] in " \t\v\f" or ":" in name or ttw__http_breaks(name):
        raise ValueError(f"Invalid header name {key!r}")
    said = value.encode("latin-1")
    plain = value
    for fold in ("\r\n ", "\r\n\t", "\n ", "\n\t", "\r ", "\r\t"):
        plain = plain.replace(fold, ".")
    if ttw__http_breaks(plain):
        raise ValueError(f"Invalid header value {said!r}")


def ttw__http_merge(base: str, extra: dict[str, str] | None) -> str:
    if extra is None:
        return base
    lines = ttw__http_lines(base)
    for key, value in extra.items():
        name = ttw__http_packed(key).replace(":", "\x01c")
        lowered = name.lower()
        lines = [line for line in lines if ttw__http_name(line) != lowered]
        lines.append(name + ": " + ttw__http_packed(value))
    return "\n".join(lines) + "\n"


def ttw__http_has(blob: str, name: str) -> bool:
    for line in ttw__http_lines(blob):
        if ttw__http_name(line) == name:
            return True
    return False


def ttw__http_with(blob: str, name: str, value: str) -> str:
    if ttw__http_has(blob, name.lower()):
        return blob
    return blob + name + ": " + value + "\n"


def ttw__http_pairs_of(blob: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for line in ttw__http_lines(blob):
        key, colon, value = line.partition(":")
        pairs.append((key.strip().lower(), value.strip()))
    return pairs


def ttw__http_scalar(item: Any) -> str:
    text = item.ttw__text
    if text == "true":
        return "true"
    if text == "false":
        return "false"
    if text == "null":
        return ""
    return str(item)


def ttw__http_json_pairs(value: Any | None) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    if value is None:
        return pairs
    for key, item in value.items():
        if item.ttw__text.startswith("["):
            for i in range(len(item)):
                pairs.append((key, ttw__http_scalar(item[ttw__json_loads(str(i))])))
        else:
            pairs.append((key, ttw__http_scalar(item)))
    return pairs


def ttw__http_query(pairs: list[tuple[str, str]]) -> str:
    return "&".join([quote_plus(key) + "=" + quote_plus(value) for key, value in pairs])


def ttw__http_absolute(url: str) -> bool:
    i = url.find("://")
    return i > 0 and "/" not in url[:i]


def ttw__http_join(base: str, url: str) -> str:
    if base == "" or ttw__http_absolute(url):
        return url
    return base.rstrip("/") + "/" + url.lstrip("/")


def ttw__http_target(url: str, query: str) -> str:
    if query == "":
        return url
    page, mark, fragment = url.partition("#")
    joiner = "&" if "?" in page else "?"
    if page.endswith("?"):
        joiner = ""
    return page + joiner + query + mark + fragment


def ttw__http_host(url: str) -> str:
    place = url.partition("://")[2].partition("/")[0].partition("?")[0]
    named = place.rpartition("@")[2].lower()
    return named[1:].partition("]")[0] if named.startswith("[") else named.partition(":")[0]


def ttw__http_env(name: str) -> str:
    return os.environ.get(name.lower()) or os.environ.get(name.upper()) or ""


def ttw__http_env_proxy(scheme: str, host: str) -> str:
    for part in ttw__http_env("no_proxy").split(","):
        name = part.strip().lower().lstrip(".")
        if name == "*" or (name != "" and (host == name or host.endswith("." + name))):
            return ""
    return ttw__http_env(scheme + "_proxy") or ttw__http_env("all_proxy")


def ttw__http_through(client: int, scheme: str, given: str) -> str:
    url = given if given == "" or ttw__http_absolute(given) else "http://" + given
    return ttw__native_net_proxy(client, scheme == "https", url)


def ttw__http_unfit(json: Any | None) -> str:
    if json is None or ttw__native_net_json_fits(json.ttw__text):
        return ""
    return "Out of range float values are not JSON compliant"


def ttw__http_body(json: Any | None, data: Any | None, content: bytes | str | None, spaced: bool) -> bytes:
    if json is not None and spaced:
        return ttw__json_dumps(json, -1, True, False).encode()
    if json is not None:
        return json.ttw__text.encode()
    if data is not None:
        return ttw__http_query(ttw__http_json_pairs(data)).encode()
    if content is None:
        return b""
    if isinstance(content, str):
        return content.encode()
    return content


def ttw__http_kind(json: Any | None, data: Any | None) -> str:
    if json is not None:
        return "application/json"
    if data is not None:
        return "application/x-www-form-urlencoded"
    return ""


def ttw__http_prepare(
    base: str,
    url: str,
    defaults: str,
    headers: dict[str, str] | None,
    params: Any | None,
    json: Any | None,
    data: Any | None,
    content: bytes | str | None,
    spaced: bool,
) -> HttpPrepared:
    merged = ttw__http_merge(defaults, headers)
    kind = ttw__http_kind(json, data)
    if kind != "":
        merged = ttw__http_with(merged, "Content-Type", kind)
    target = ttw__http_target(ttw__http_join(base, url), ttw__http_query(ttw__http_json_pairs(params)))
    return HttpPrepared(target, merged, ttw__http_body(json, data, content, spaced))
"""

ASYNC_CORE = r"""
async def ttw__http_asend(
    client: int,
    method: str,
    url: str,
    headers: str,
    cookies: str,
    body: bytes,
    waits: tuple[float, float],
    follow: bool,
    redirects: int,
) -> HttpRaw:
    patience, within = ttw__http_delay(waits[0]), ttw__http_delay(waits[1])
    request = ttw__native_net_start(client, method, url, headers, cookies, body, within, follow, redirects)
    ttw__native_net_connect_within(request, patience)
    try:
        await ttw__native_net_wait(request)
        raw = ttw__http_raw(request)
        if raw.error in (2, 3, 4):
            raw.text = ""
        return raw
    finally:
        ttw__native_net_release(request)
"""


DECODING = r"""
def ttw__http_charset(kind: str | None) -> str:
    if kind is None:
        return ""
    for part in kind.split(";")[1:]:
        key, equals, value = part.partition("=")
        if key.strip().strip("\"'").lower() == "charset":
            return value.strip().strip("\"'").strip()
    return ""


def ttw__http_codec(encoding: str) -> str:
    words = encoding.lower().replace("-", " ").replace("_", " ").replace(":", " ").split()
    name = " " + "_".join(words) + " "
    if name in "$utf":
        return "utf-8"
    if name in "$latin":
        return "latin-1"
    if name in "$ascii":
        return "ascii"
    if name in "$seven":
        return "utf-7"
    if name in "$plain":
        return "plain"
    if name in "$wide":
        return "wide"
    return ""


def ttw__http_text(content: bytes, encoding: str) -> str:
    codec = ttw__http_codec(encoding)
    if codec == "latin-1":
        return content.decode("latin-1")
    if codec == "ascii" or (codec == "plain" and content.isascii()):
        return content.decode("ascii", errors="replace")
    if codec in ("plain", "wide", "utf-7") and len(content) > 0:
        raise NotImplementedError(f"typethon decodes utf-8, ascii and latin-1 only, and this answer is in {encoding}")
    return content.decode("utf-8", errors="replace")


def ttw__http_json(content: bytes) -> Any:
    return ttw__json_loads(ttw__json_text(content))
"""


def charset_group(name: str) -> str | None:
    try:
        known = codecs.lookup(name).name
        if known in CODECS:
            return CODECS[known]
        return "plain" if ASCII.decode(name) == ASCII.decode("ascii") else "wide"
    except LookupError:
        return None
    except UnicodeError:
        return "wide"


def decoding() -> str:
    names = {*aliases, *aliases.values(), *(m.name for m in iter_modules(encodings.__path__))} - SPECIAL
    grouped = {name: charset_group(name) for name in sorted(names)}
    lists = {group: " ".join(name for name, found in grouped.items() if found == group) for group in GROUPS}
    return render(DECODING, **{group: f" {held} " for group, held in lists.items()})


def render(template: str, **values: str) -> str:
    return Template(template).substitute(values)
