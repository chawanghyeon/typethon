from typethon.libraries.http.prelude import render

COOKIE, REQUESTS_COOKIES, HTTPX_COOKIES = "HttpCookie", "RequestsCookies", "HttpxCookies"
SESSION_HEADERS, HTTPX_HEADERS = "HttpSessionHeaders", "HttpxSessionHeaders"
CONFLICT = "RequestsCookieConflictError"

COOKIE_CLASS = r"""
class HttpCookie:
    def __init__(
        self,
        *,
        ttw__name: str,
        ttw__value: str,
        ttw__domain: str,
        ttw__path: str,
        ttw__expires: int | None,
        ttw__secure: bool,
    ) -> None:
        self.name: str = ttw__name
        self.value: str = ttw__value
        self.domain: str = ttw__domain
        self.path: str = ttw__path
        self.expires: int | None = ttw__expires
        self.secure: bool = ttw__secure

    def __repr__(self) -> str:
        return f"<Cookie {self.name}={self.value} for {self.domain}{self.path}>"


def ttw__http_cookies_of(blob: str) -> list[HttpCookie]:
    cookies: list[HttpCookie] = []
    for line in ttw__http_lines(blob):
        name, value, domain, path, expires, secure = [ttw__http_unpacked(part) for part in line.split("\x02")]
        ends = None if expires == "-1" else int(expires)
        cookies.append(HttpCookie(
            ttw__name=name,
            ttw__value=value,
            ttw__domain=domain,
            ttw__path=path,
            ttw__expires=ends,
            ttw__secure=secure == "1",
        ))
    return cookies
"""

COOKIES_CLASS = r"""
class $cls:
    def __init__(self, *, ttw__handle: int, ttw__blob: str) -> None:
        self.ttw__handle: int = ttw__handle
        self.ttw__blob: str = ttw__blob

    def ttw__held(self) -> list[HttpCookie]:
        return ttw__http_cookies_of(self.ttw__blob if self.ttw__handle == 0 else ttw__native_net_jar(self.ttw__handle))

    def get(self, name: str, default: str | None = None) -> str | None:
        found = [cookie.value for cookie in self.ttw__held() if cookie.name == name]
        if len(found) > 1:
            raise $conflict
        return found[0] if len(found) == 1 else default

    def ttw__get_or(self, name: str, default: str) -> str:
        found = self.get(name)
        return default if found is None else found

    def set(self, name: str, value: str, domain: str = "", path: str = "/") -> None:
        for part in (name, value, domain, path):
            part.encode("$codec")
        ttw__native_net_jar_set(
            self.ttw__handle,
            ttw__http_packed(name),
            ttw__http_packed(value),
            ttw__http_packed(domain),
            ttw__http_packed(path),
        )

    def update(self, cookies: dict[str, str]) -> None:
        for name, value in cookies.items():
            self.set(name, value)

    def clear(self) -> None:
        ttw__native_net_jar_clear(self.ttw__handle)

    def keys(self) -> list[str]:
        return [cookie.name for cookie in self.ttw__held()]

    def values(self) -> list[str]:
        return [cookie.value for cookie in self.ttw__held()]

    def __getitem__(self, name: str) -> str:
        found = self.get(name)
        if found is None:
            raise KeyError($missing)
        return found

    def __setitem__(self, name: str, value: str) -> None:
        self.set(name, value)

    def __contains__(self, name: str) -> bool:
        return $holds

    def __len__(self) -> int:
        return len(self.ttw__held())
$more
"""

REQUESTS_MORE = r"""
    def items(self) -> list[tuple[str, str]]:
        return [(cookie.name, cookie.value) for cookie in self.ttw__held()]

    def get_dict(self) -> dict[str, str]:
        return dict(self.items())

    def __iter__(self) -> Iterator[HttpCookie]:
        for cookie in self.ttw__held():
            yield cookie

    def __repr__(self) -> str:
        shown = ", ".join([repr(cookie) for cookie in self.ttw__held()])
        return f"<RequestsCookieJar[{shown}]>"
"""

HTTPX_MORE = r"""
    def items(self) -> list[tuple[str, str]]:
        return [(name, self[name]) for name in self.keys()]

    @property
    def jar(self) -> list[HttpCookie]:
        return self.ttw__held()

    def __iter__(self) -> Iterator[str]:
        for cookie in self.ttw__held():
            yield cookie.name

    def __repr__(self) -> str:
        shown = ", ".join([f"<Cookie {held.name}={held.value} for {held.domain} />" for held in self.ttw__held()])
        return f"<Cookies[{shown}]>"
"""

HEADER_PUT = r"""
def ttw__http_put(blob: str, name: str, value: str) -> str:
    packed = ttw__http_packed(name).replace(":", "\x01c")
    lowered = packed.lower()
    lines: list[str] = []
    placed = False
    for line in ttw__http_lines(blob):
        if ttw__http_name(line) != lowered:
            lines.append(line)
        elif not placed:
            lines.append(packed + ": " + ttw__http_packed(value))
            placed = True
    if not placed:
        lines.append(packed + ": " + ttw__http_packed(value))
    return "\n".join(lines) + "\n"
"""

SESSION_HEADERS_CLASS = r"""
class $cls:
    def __init__(self, *, ttw__handle: int, ttw__slot: int = 0) -> None:
        self.ttw__handle: int = ttw__handle
        self.ttw__slot: int = ttw__slot

    def items(self) -> list[tuple[str, str]]:
        held = ttw__http_given(ttw__native_net_noted(self.ttw__handle, self.ttw__slot))
        return [($name, value) for name, value in held]

    def keys(self) -> list[str]:
        return [name for name, value in self.items()]

    def values(self) -> list[str]:
        return [value for name, value in self.items()]

    def get(self, key: str, default: str | None = None) -> str | None:
        lowered = key.lower()
        for name, value in self.items():
            if name.lower() == lowered:
                return value
        return default

    def ttw__get_or(self, key: str, default: str) -> str:
        found = self.get(key)
        return default if found is None else found

    def update(self, headers: dict[str, str]) -> None:
$update

    def setdefault(self, key: str, default: str) -> str:
        if key not in self:
            self[key] = default
        return self[key]

    def pop(self, key: str) -> str:
        found = self[key]
        del self[key]
        return found

    def ttw__pop_given(self, key: str, default: str | None) -> str | None:
        return self.pop(key) if key in self else default

    def ttw__pop_or(self, key: str, default: str) -> str:
        return self.pop(key) if key in self else default

    def clear(self) -> None:
        ttw__native_net_note(self.ttw__handle, self.ttw__slot, "")

    def __setitem__(self, key: str, value: str) -> None:
        held = ttw__native_net_noted(self.ttw__handle, self.ttw__slot)
        ttw__native_net_note(self.ttw__handle, self.ttw__slot, ttw__http_put(held, key, value))

    def __getitem__(self, key: str) -> str:
        found = self.get(key)
        if found is None:
            raise KeyError($key)
        return found

    def __delitem__(self, key: str) -> None:
        if key not in self:
            raise KeyError($key)
        lowered = ttw__http_packed(key).replace(":", "\x01c").lower()
        lines = ttw__http_lines(ttw__native_net_noted(self.ttw__handle, self.ttw__slot))
        kept = [line + "\n" for line in lines if ttw__http_name(line) != lowered]
        ttw__native_net_note(self.ttw__handle, self.ttw__slot, "".join(kept))

    def __contains__(self, key: str) -> bool:
        return self.get(key) is not None

    def __len__(self) -> int:
        return len(self.items())

    def __iter__(self) -> Iterator[str]:
        for name in self.keys():
            yield name

    def __repr__(self) -> str:
$shown
"""

REQUESTS_UPDATE = """        for name, value in headers.items():
            self[name] = value"""
HTTPX_UPDATE = """        held = ttw__native_net_noted(self.ttw__handle, self.ttw__slot)
        ttw__native_net_note(self.ttw__handle, self.ttw__slot, ttw__http_merge(held, headers))"""
REQUESTS_SHOWN = "        return repr(dict(self.items()))"
HTTPX_SHOWN = "        return ttw__httpx_shown(self.items())"


def cookies_class(cls: str) -> str:
    if cls == REQUESTS_COOKIES:
        conflict = f'{CONFLICT}(f"There are multiple cookies with name, {{name!r}}")'
        used = {"more": REQUESTS_MORE, "codec": "latin-1", "holds": "name in self.keys()", "conflict": conflict}
        used["missing"] = 'f"name={name!r}, domain=None, path=None"'
    else:
        conflict = 'HttpxCookieConflict(f"Multiple cookies exist with name={name}")'
        used = {"more": HTTPX_MORE, "codec": "ascii", "holds": "self.get(name) is not None", "conflict": conflict}
        used["missing"] = "name"
    return render(COOKIES_CLASS, cls=cls, **used)


def session_headers_class(cls: str) -> str:
    if cls == HTTPX_HEADERS:
        used = {"name": "name.lower()", "key": "key", "update": HTTPX_UPDATE, "shown": HTTPX_SHOWN}
    else:
        used = {"name": "name", "key": "key.lower()", "update": REQUESTS_UPDATE, "shown": REQUESTS_SHOWN}
    return render(SESSION_HEADERS_CLASS, cls=cls, **used)
