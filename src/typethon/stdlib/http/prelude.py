from string import Template

from typethon.middle.natives import Native, Natives
from typethon.middle.types import BOOL, BYTES, FLOAT, INT, NONE, STR, CoroT, Type

SIGNATURES: dict[str, tuple[tuple[Type, ...], Type, str]] = {
    "open_client": ((BOOL,), INT, "open_client"),
    "close_client": ((INT,), NONE, "close_client"),
    "start": ((INT, STR, STR, STR, BYTES, FLOAT, BOOL, INT), INT, "start"),
    "run": ((INT,), NONE, "run"),
    "wait": ((INT,), CoroT("asyncio.net", NONE), "wait"),
    "release": ((INT,), NONE, "release"),
    "error": ((INT,), INT, "error"),
    "error_text": ((INT,), STR, "error_text"),
    "status": ((INT,), INT, "status"),
    "reason": ((INT,), STR, "reason"),
    "headers": ((INT,), STR, "headers"),
    "body": ((INT,), BYTES, "body"),
    "url": ((INT,), STR, "final_url"),
}
NATIVES: Natives = {
    f"net_{name}": (Native(params, result, f"tt_net_{c}"),) for name, (params, result, c) in SIGNATURES.items()
}
MARKER = "tt_net_"

IMPORTS = "from collections.abc import Iterator\nfrom typing import Any, Self\nfrom urllib.parse import quote_plus\n"

CORE = r"""
class HttpRaw:
    def __init__(
        self, error: int, text: str, status: int, reason: str, headers: str, content: bytes, url: str
    ) -> None:
        self.error = error
        self.text = text
        self.status = status
        self.reason = reason
        self.headers = headers
        self.content = content
        self.url = url


class HttpPrepared:
    def __init__(self, url: str, headers: str, body: bytes) -> None:
        self.url = url
        self.headers = headers
        self.body = body


def ttw__http_raw(request: int) -> HttpRaw:
    raw = HttpRaw(
        ttw__native_net_error(request),
        ttw__native_net_error_text(request),
        ttw__native_net_status(request),
        ttw__native_net_reason(request),
        ttw__native_net_headers(request),
        ttw__native_net_body(request),
        ttw__native_net_url(request),
    )
    return raw


def ttw__http_send(
    client: int, method: str, url: str, headers: str, body: bytes, timeout: float, follow: bool, redirects: int
) -> HttpRaw:
    request = ttw__native_net_start(client, method, url, headers, body, timeout, follow, redirects)
    ttw__native_net_run(request)
    raw = ttw__http_raw(request)
    ttw__native_net_release(request)
    return raw


def ttw__http_limit(given: float | None) -> float:
    if given is None:
        return -1.0
    return given


def ttw__http_raw_pairs(blob: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for line in ttw__http_lines(blob):
        key, colon, value = line.partition(":")
        pairs.append((key.strip(), value.strip()))
    return pairs


def ttw__http_wait(given: float | None, default: float) -> float:
    if given is None:
        return -1.0
    if given == -1.0:
        return default
    return given


def ttw__http_lines(blob: str) -> list[str]:
    return [line for line in blob.split("\n") if line != ""]


def ttw__http_name(line: str) -> str:
    return line.partition(":")[0].lower()


def ttw__http_check(key: str, value: str) -> None:
    if key == "" or ":" in key or "\n" in key or "\r" in key or "\n" in value or "\r" in value:
        raise ValueError("illegal header name or value")


def ttw__http_merge(base: str, extra: dict[str, str] | None) -> str:
    if extra is None:
        return base
    lines = ttw__http_lines(base)
    for key, value in extra.items():
        ttw__http_check(key, value)
        lowered = key.lower()
        lines = [line for line in lines if ttw__http_name(line) != lowered]
        lines.append(key + ": " + value)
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
    text = item.text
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
        if item.text.startswith("["):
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
    joiner = "&" if "?" in url else "?"
    if url.endswith("?"):
        joiner = ""
    return url + joiner + query


def ttw__http_cookie(cookies: dict[str, str]) -> str:
    return "; ".join([key + "=" + value for key, value in cookies.items()])


def ttw__http_body(json: Any | None, data: dict[str, str] | None, content: bytes | str | None, spaced: bool) -> bytes:
    if json is not None and spaced:
        return ttw__json_dumps(json, -1, True, False).encode()
    if json is not None:
        return json.text.encode()
    if data is not None:
        return ttw__http_query([(key, value) for key, value in data.items()]).encode()
    if content is None:
        return b""
    if isinstance(content, str):
        return content.encode()
    return content


def ttw__http_kind(json: Any | None, data: dict[str, str] | None) -> str:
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
    data: dict[str, str] | None,
    content: bytes | str | None,
    cookies: dict[str, str] | None,
    spaced: bool,
) -> HttpPrepared:
    merged = ttw__http_merge(defaults, headers)
    kind = ttw__http_kind(json, data)
    if kind != "":
        merged = ttw__http_with(merged, "Content-Type", kind)
    if cookies is not None:
        merged = ttw__http_with(merged, "Cookie", ttw__http_cookie(cookies))
    target = ttw__http_target(ttw__http_join(base, url), ttw__http_query(ttw__http_json_pairs(params)))
    return HttpPrepared(target, merged, ttw__http_body(json, data, content, spaced))
"""

ASYNC_CORE = r"""
async def ttw__http_asend(
    client: int, method: str, url: str, headers: str, body: bytes, timeout: float, follow: bool, redirects: int
) -> HttpRaw:
    request = ttw__native_net_start(client, method, url, headers, body, timeout, follow, redirects)
    try:
        await ttw__native_net_wait(request)
        return ttw__http_raw(request)
    finally:
        ttw__native_net_release(request)
"""


def render(template: str, **values: str) -> str:
    return Template(template).substitute(values)
