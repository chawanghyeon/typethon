import ast
from dataclasses import dataclass, fields

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.syntax.calls import method_call
from typethon.syntax.walk import walk

REQUEST_SESSION = "        self.session: WebSession = WebSession(ttw__handle=ttw__handle)\n"
CHECKED_METHODS = ("get", "pop", "setdefault")
DEFAULT_AGE = 14 * 24 * 60 * 60
EXPIRED = "expires=Thu, 01 Jan 1970 00:00:00 GMT"

SESSION_CLASS = """
class WebSession:
    def __init__(self, *, ttw__handle: int) -> None:
        self.ttw__handle: int = ttw__handle
        self.ttw__data: dict[str, JsonValue] = {}
        self.ttw__open: bool = False
        self.modified: bool = False

    def ttw__touch(self) -> None:
        if not self.ttw__open:
            raise AssertionError("SessionMiddleware must be installed to access request.session")
        ttw__native_web_touch(self)

    def __len__(self) -> int:
        self.ttw__touch()
        return len(self.ttw__data)

    def __bool__(self) -> bool:
        self.ttw__touch()
        return len(self.ttw__data) > 0

    def __contains__(self, key: str) -> bool:
        self.ttw__touch()
        return key in self.ttw__data

    def __repr__(self) -> str:
        self.ttw__touch()
        return repr(self.ttw__data)

    def __getitem__(self, key: str) -> JsonValue:
        self.ttw__touch()
        return self.ttw__data[key].ttw__own_copy()

    def __setitem__(self: inout[Self], key: str, value: own[JsonValue]) -> None:
        self.ttw__touch()
        self.modified = True
        self.ttw__data[key] = value

    def __delitem__(self: inout[Self], key: str) -> None:
        self.ttw__touch()
        self.modified = True
        del self.ttw__data[key]

    def get(self, key: str, default: JsonValue | None = None) -> JsonValue:
        self.ttw__touch()
        if key in self.ttw__data:
            return self.ttw__data[key].ttw__own_copy()
        if default is None:
            return ttw__json_held("null")
        return default.ttw__own_copy()

    def pop(self: inout[Self], key: str, default: JsonValue | None = None) -> JsonValue:
        self.ttw__touch()
        if key not in self.ttw__data:
            if default is None:
                return ttw__json_held("null")
            return default.ttw__own_copy()
        self.modified = True
        return self.ttw__data.pop(key)

    def setdefault(self: inout[Self], key: str, default: JsonValue | None = None) -> JsonValue:
        self.ttw__touch()
        if key not in self.ttw__data:
            self.modified = True
            self.ttw__data[key] = ttw__json_held("null") if default is None else default.ttw__own_copy()
        return self.ttw__data[key].ttw__own_copy()

    def update(self: inout[Self], other: dict[str, JsonValue]) -> None:
        self.ttw__touch()
        self.modified = True
        for key in other:
            self.ttw__data[key] = other[key].ttw__own_copy()

    def clear(self: inout[Self]) -> None:
        self.ttw__touch()
        self.modified = True
        self.ttw__data.clear()

    def keys(self) -> list[str]:
        self.ttw__touch()
        return [key for key in self.ttw__data]

    def values(self) -> list[JsonValue]:
        self.ttw__touch()
        return [self.ttw__data[key].ttw__own_copy() for key in self.ttw__data]

    def items(self) -> list[tuple[str, JsonValue]]:
        self.ttw__touch()
        return [(key, self.ttw__data[key].ttw__own_copy()) for key in self.ttw__data]

    def ttw__fill(self: inout[Self], loaded: JsonTree) -> None:
        for i in range(ttw__native_json_size(loaded)):
            self.ttw__data[ttw__native_json_key(loaded, i)] = JsonValue(ttw__native_json_value(loaded, i))

    def ttw__dump(self) -> str:
        return ttw__json_dumps(ttw__native_json_of(self.ttw__data), -1, True, False)


"""

SESSION_PRELUDE = """
def ttw__session_key(secret: str) -> bytes:
    return ttw__native_hash("sha1", b"itsdangerous.Signersigner" + secret.encode("utf-8"))


def ttw__session_mac(text: str, key: bytes) -> str:
    mac: bytes = ttw__native_hmac("sha1", key, text.encode("ascii"))
    encoded: bytes = ttw__native_b64_encode(mac, b"-_")
    return encoded.rstrip(b"=").decode("ascii")


def ttw__session_seconds(stamp: str) -> int:
    padded = stamp + "=" * ((4 - len(stamp) % 4) % 4)
    raw: bytes = ttw__native_b64_decode(padded, b"-_", False)
    seconds = 0
    for byte in raw:
        seconds = seconds * 256 + byte
    return seconds


def ttw__session_stamp(seconds: int) -> bytes:
    digits = f"{seconds:x}"
    if len(digits) % 2 == 1:
        digits = "0" + digits
    return bytes.fromhex(digits)


def ttw__session_unsign(text: str, key: bytes, max_age: int, limited: bool) -> str:
    if not text.isascii():
        return ""
    head, dot, given = text.rpartition(".")
    if dot == "" or not ttw__native_equal(given, ttw__session_mac(head, key)):
        return ""
    value, dot_again, stamp = head.rpartition(".")
    if dot_again == "":
        return ""
    if limited:
        age = ttw__native_now() - ttw__session_seconds(stamp)
        if age > max_age or age < 0:
            return ""
    return value


def ttw__session_sign(text: str, key: bytes) -> str:
    payload: bytes = ttw__native_b64_encode(text.encode("utf-8"), b"+/")
    stamp: bytes = ttw__native_b64_encode(ttw__session_stamp(ttw__native_now()), b"-_")
    head = payload.decode("ascii") + "." + stamp.rstrip(b"=").decode("ascii")
    return head + "." + ttw__session_mac(head, key)


def ttw__session_open(request: inout[WebRequest], key: bytes, name: str, max_age: int, limited: bool) -> bool:
    request.session.ttw__open = True
    cookies: dict[str, str] = request.cookies
    given = cookies.get(name)
    if given is None:
        return False
    payload = ttw__session_unsign(given, key, max_age, limited)
    if payload == "":
        return False
    raw: bytes = ttw__native_b64_decode(payload, b"+/", False)
    loaded = ttw__native_json_read(raw.decode("utf-8"))
    if ttw__native_json_is(loaded, "dict"):
        request.session.ttw__fill(loaded)
    return True


def ttw__session_close(
    request: WebRequest, response: inout[WebResponse], key: bytes, opened: bool, prefix: str, suffix: str, cleared: str
) -> None:
    if ttw__native_web_touched(request):
        ttw__vary(response, "Cookie")
    if not request.session.modified:
        return
    if len(request.session) > 0:
        signed = ttw__session_sign(request.session.ttw__dump(), key)
        response.headers.append("set-cookie", prefix + signed + suffix)
    elif opened:
        response.headers.append("set-cookie", cleared)
"""


@dataclass(frozen=True)
class SessionPlan:
    key: str
    cookie: str
    age: str
    limited: str
    prefix: str
    suffix: str
    cleared: str


def cookie_flags(same_site: str, secure: bool, domain: str | None, partitioned: bool) -> str:
    flags = f"httponly; samesite={same_site}"
    flags += "; secure" if secure else ""
    flags += f"; domain={domain}" if domain is not None else ""
    return flags + ("; partitioned" if partitioned else "")


def session_plan(key: str, cookie: str, max_age: int | None, path: str, flags: str) -> SessionPlan:
    age = f"Max-Age={max_age}; " if max_age is not None else ""
    return SessionPlan(
        key,
        repr(cookie),
        str(max_age if max_age is not None else 0),
        str(max_age is not None),
        repr(f"{cookie}="),
        repr(f"; path={path}; {age}{flags}"),
        repr(f"{cookie}=null; path={path}; {EXPIRED}; {flags}"),
    )


def held_session(held: str) -> SessionPlan:
    return SessionPlan(*(f"{held}.{part.name}" for part in fields(SessionPlan)))


def session_lines(head: str, following: str, plan: SessionPlan) -> list[str]:
    return [
        head,
        f"    key = {plan.key}",
        f"    opened = ttw__session_open(request, key, {plan.cookie}, {plan.age}, {plan.limited})",
        f"    response = await {following}(request)",
        f"    ttw__session_close(request, response, key, opened, {plan.prefix}, {plan.suffix}, {plan.cleared})",
        "    return response",
    ]


def session_call(node: ast.AST) -> ast.Call | None:
    found = method_call(node) if isinstance(node, ast.expr) else None
    if found is None:
        return None
    call, method = found
    named = isinstance(method.value, ast.Attribute) and method.value.attr == "session"
    return call if named and method.attr in CHECKED_METHODS else None


def check_session_calls(body: list[ast.stmt]) -> None:
    for stmt in body:
        for node in walk(stmt):
            call = session_call(node)
            if call is None:
                continue
            assert isinstance(call.func, ast.Attribute)
            name = call.func.attr
            if call.keywords:
                raise error_at(call, Code.INVALID_ARGUMENTS, f"`session.{name}` takes its arguments by position")
            if name == "pop" and len(call.args) == 1:
                raise error_at(
                    call,
                    Code.INVALID_ARGUMENTS,
                    "`session.pop(key)` raises `KeyError` for a missing key in CPython, so typethon asks for a default",
                    help_only("give the default, as `session.pop(key, None)`"),
                )
