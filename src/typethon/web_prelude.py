REQUEST_INIT = "        self.handle = handle\n"
REQUEST_STATE = "        self.state = WebRequestState()\n"
BASE_PATH = 'ttw__web_part(self, 3), "/", "")'
MAKE_REQUEST = """
def ttw__make_request(handle: int) -> WebRequest:
    return WebRequest(handle)
"""
PRELUDE = """
def ttw__sendable(text: str) -> None:
    if not text.isascii():
        text.encode("latin-1")


class WebHeaders:
    def __init__(self) -> None:
        self.names: list[str] = []
        self.values: list[str] = []

    def place(self, key: str) -> int:
        name = key.lower()
        for i in range(len(self.names)):
            if self.names[i] == name:
                return i
        return -1

    def append(self: inout[Self], key: str, value: str) -> None:
        ttw__sendable(key)
        ttw__sendable(value)
        self.names.append(key.lower())
        self.values.append(value)

    def get(self, key: str, default: str | None = None) -> str | None:
        i = self.place(key)
        return self.values[i] if i >= 0 else default

    def get_or(self, key: str, default: str) -> str:
        i = self.place(key)
        return self.values[i] if i >= 0 else default

    def __contains__(self, key: str) -> bool:
        return self.place(key) >= 0

    def __len__(self) -> int:
        return len(self.names)

    def __getitem__(self, key: str) -> str:
        i = self.place(key)
        if i < 0:
            raise KeyError(key)
        return self.values[i]

    def __delitem__(self: inout[Self], key: str) -> None:
        name = key.lower()
        for i in range(len(self.names) - 1, -1, -1):
            if self.names[i] == name:
                del self.names[i]
                del self.values[i]

    def __setitem__(self: inout[Self], key: str, value: str) -> None:
        i = self.place(key)
        if i < 0:
            self.append(key, value)
            return
        ttw__sendable(value)
        self.values[i] = value
        name = key.lower()
        for k in range(len(self.names) - 1, i, -1):
            if self.names[k] == name:
                del self.names[k]
                del self.values[k]


class WebURL:
    def __init__(self, scheme: str, netloc: str, path: str, query: str) -> None:
        self.scheme = scheme
        self.netloc = netloc
        self.path = path
        self.query = query

    @property
    def hostname(self) -> str:
        return self.netloc.partition(":")[0]

    def __str__(self) -> str:
        return f"{self.scheme}://{self.netloc}{self.path}" + (f"?{self.query}" if self.query != "" else "")


class WebAddress:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port


class WebScope:
    def __init__(self, root_path: str, path: str, method: str) -> None:
        self.root_path = root_path
        self.path = path
        self.method = method

    def __getitem__(self, key: str) -> str:
        if key == "root_path":
            return self.root_path
        if key == "path":
            return self.path
        if key == "method":
            return self.method
        if key == "type" or key == "scheme":
            return "http"
        raise KeyError(key)


class WebRequest:
    def __init__(self, handle: int) -> None:
        self.handle = handle

    @property
    def scope(self) -> WebScope:
        return WebScope(ttw__web_part(self, 6), ttw__web_part(self, 1), ttw__web_part(self, 0))

    @property
    def method(self) -> str:
        return ttw__web_part(self, 0)

    @property
    def url(self) -> WebURL:
        return WebURL("http", ttw__web_part(self, 3), ttw__web_part(self, 1), ttw__web_part(self, 2))

    @property
    def base_url(self) -> WebURL:
        return WebURL("http", ttw__web_part(self, 3), "/", "")

    @property
    def client(self) -> WebAddress:
        return WebAddress(ttw__web_part(self, 4), ttw__web_port(self))

    @property
    def headers(self) -> WebHeaders:
        found = WebHeaders()
        for i in range(ttw__web_pairs(self, 0)):
            found.append(ttw__web_pair(self, 0, i, False), ttw__web_pair(self, 0, i, True))
        return found

    @property
    def query_params(self) -> dict[str, str]:
        return ttw__pairs(self, 1)

    @property
    def cookies(self) -> dict[str, str]:
        return ttw__pairs(self, 2)

    @property
    def path_params(self) -> dict[str, str]:
        return ttw__pairs(self, 3)

    async def body(self) -> bytes:
        return ttw__web_encoded(ttw__web_part(self, 5))


class UploadFile:
    def __init__(self, filename: str | None, content_type: str | None, data: own[bytes]) -> None:
        self.filename = filename
        self.content_type = content_type
        self.data = data
        self.at = 0

    @property
    def size(self) -> int:
        return len(self.data)

    async def read(self: inout[Self], size: int = -1) -> bytes:
        end = len(self.data) if size < 0 else min(self.at + size, len(self.data))
        part = self.data[self.at : end]
        self.at = max(self.at, end)
        return part

    async def seek(self: inout[Self], offset: int) -> None:
        self.at = offset

    async def close(self) -> None:
        return


def ttw__pairs(request: WebRequest, kind: int) -> dict[str, str]:
    found: dict[str, str] = {}
    for i in range(ttw__web_pairs(request, kind)):
        found[ttw__web_pair(request, kind, i, False)] = ttw__web_pair(request, kind, i, True)
    return found


class HTTPException(Exception):
    def __init__(self, status_code: int, detail_json: str, headers: own[dict[str, str] | None]) -> None:
        shown = ttw__web_phrase(status_code) if detail_json == "null" else detail_json
        super().__init__(f"{status_code}: {ttw__web_plain(shown)}")
        self.status_code = status_code
        self.detail_json = shown
        self.headers = headers

    @property
    def detail(self) -> str:
        return ttw__web_plain(self.detail_json)


class RequestValidationError(ValueError):
    def __init__(self, errors_json: str, body_json: str) -> None:
        super().__init__(errors_json)
        self.errors_json = errors_json
        self.body_json = body_json

    def errors(self) -> JsonValue:
        return JsonValue(self.errors_json)

    @property
    def body(self) -> JsonValue:
        return JsonValue(self.body_json)


def ttw__http_answer(request: WebRequest, exc: HTTPException) -> None:
    ttw__web_http_response(request, exc.status_code, exc.detail_json, ttw__web_json(exc.headers))


def ttw__refused(request: WebRequest, matched: int) -> HTTPException:
    allowed = ttw__web_allowed(request, matched)
    if allowed == "":
        return HTTPException(404, "null", None)
    return HTTPException(405, "null", {"Allow": allowed})


def ttw__cookie_text(value: str) -> str:
    plain = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!#$%&'*+-.^_`|~:"
    if value != "" and all(c in plain for c in value):
        return value
    kept = plain + " ()/<=>?@[]{}"
    out: list[str] = []
    for c in value:
        if c == '"' or c == chr(92):
            out.append(chr(92) + c)
        elif c in kept:
            out.append(c)
        else:
            out += [f"{chr(92)}{b:03o}" for b in c.encode("latin-1")]
    return '"' + "".join(out) + '"'


class WebResponse:
    def __init__(self, body: own[bytes], status_code: int | None, media_type: str | None) -> None:
        self.body = body
        self.status_code = status_code
        self.media_type = media_type
        self.headers = WebHeaders()

    def set_cookie(
        self: inout[Self],
        key: str,
        value: str = "",
        max_age: int | None = None,
        expires: str | int | None = None,
        path: str | None = "/",
        domain: str | None = None,
        secure: bool = False,
        httponly: bool = False,
        samesite: str | None = "lax",
        partitioned: bool = False,
    ) -> None:
        text = f"{key}={ttw__cookie_text(value)}"
        if domain is not None:
            text += f"; Domain={domain}"
        if expires is not None:
            text += f"; expires={expires if isinstance(expires, str) else ttw__web_date(expires)}"
        if httponly:
            text += "; HttpOnly"
        if max_age is not None:
            text += f"; Max-Age={max_age}"
        if partitioned:
            text += "; Partitioned"
        if path is not None:
            text += f"; Path={path}"
        if samesite is not None:
            text += f"; SameSite={samesite}"
        if secure:
            text += "; Secure"
        self.headers.append("set-cookie", text)

    def delete_cookie(
        self: inout[Self],
        key: str,
        path: str = "/",
        domain: str | None = None,
        secure: bool = False,
        httponly: bool = False,
        samesite: str | None = "lax",
    ) -> None:
        self.set_cookie(
            key,
            max_age=0,
            expires=0,
            path=path,
            domain=domain,
            secure=secure,
            httponly=httponly,
            samesite=samesite,
        )


def ttw__made_response(
    body: own[bytes], status_code: int, media_type: str | None, headers: dict[str, str] | None
) -> WebResponse:
    made = WebResponse(body, status_code, media_type)
    if headers is not None:
        for name, value in headers.items():
            made.headers.append(name, value)
    if "content-length" not in made.headers and not (status_code < 200 or status_code in (204, 304)):
        made.headers.append("content-length", str(len(made.body)))
    if media_type is not None and "content-type" not in made.headers:
        charset = media_type.startswith("text/") and "charset=" not in media_type.lower()
        made.headers.append("content-type", media_type + "; charset=utf-8" if charset else media_type)
    return made


async def ttw__http_exception_handler(request: WebRequest, exc: HTTPException) -> WebResponse:
    if exc.status_code < 200 or exc.status_code == 204 or exc.status_code == 205 or exc.status_code == 304:
        return ttw__made_response(b"", exc.status_code, None, exc.headers)
    body = ttw__web_encoded('{"detail":' + exc.detail_json + "}")
    return ttw__made_response(body, exc.status_code, "application/json", exc.headers)


async def ttw__request_validation_exception_handler(request: WebRequest, exc: RequestValidationError) -> WebResponse:
    body = ttw__web_encoded('{"detail":' + exc.errors_json + "}")
    return ttw__made_response(body, 422, "application/json", None)


def ttw__redirect_response(url: str, status_code: int, headers: dict[str, str] | None) -> WebResponse:
    made = ttw__made_response(b"", status_code, None, headers)
    made.headers["location"] = url
    return made
"""

SECURITY = """
def ttw__sec_header(request: WebRequest, name: str) -> str:
    for i in range(ttw__web_pairs(request, 0)):
        if ttw__web_pair(request, 0, i, False).lower() == name:
            return ttw__web_pair(request, 0, i, True)
    return ""


def ttw__sec_pair(request: WebRequest, kind: int, name: str) -> str:
    found = ""
    for i in range(ttw__web_pairs(request, kind)):
        if ttw__web_pair(request, kind, i, False) == name:
            found = ttw__web_pair(request, kind, i, True)
    return found
"""
