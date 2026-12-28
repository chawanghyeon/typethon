STATE, PREPARED = "HttpDigestState", "RequestsPrepared"
REQUESTS_AUTH = {
    "AuthBase": "RequestsAuthBase",
    "HTTPBasicAuth": "RequestsHTTPBasicAuth",
    "HTTPProxyAuth": "RequestsHTTPProxyAuth",
    "HTTPDigestAuth": "RequestsHTTPDigestAuth",
}
HTTPX_AUTH = "HttpxDigestAuth"
REQUESTS_MAKER, HTTPX_MAKER = "$requests_login", "$httpx_auth"
KEPT = {f"{STATE}.$set_{name}" for name in ("chal", "last_nonce", "nonce_count", "num_401_calls")}

DIGEST_SOURCE = r"""
class HttpDigestState:
    def __init__(self, *, ttw__handle: int) -> None:
        self.ttw__handle: int = ttw__handle

    @property
    def chal(self) -> dict[str, str]:
        return dict(ttw__http_given(ttw__native_net_noted(self.ttw__handle, 0)))

    def ttw__set_chal(self, value: dict[str, str]) -> None:
        ttw__native_net_note(self.ttw__handle, 0, ttw__http_merge("", value))

    @property
    def last_nonce(self) -> str:
        return ttw__native_net_noted(self.ttw__handle, 1)

    def ttw__set_last_nonce(self, value: str) -> None:
        ttw__native_net_note(self.ttw__handle, 1, value)

    @property
    def nonce_count(self) -> int:
        return int(ttw__native_net_noted(self.ttw__handle, 2) or "0")

    def ttw__set_nonce_count(self, value: int) -> None:
        ttw__native_net_note(self.ttw__handle, 2, str(value))

    @property
    def num_401_calls(self) -> int:
        return int(ttw__native_net_noted(self.ttw__handle, 3) or "0")

    def ttw__set_num_401_calls(self, value: int) -> None:
        ttw__native_net_note(self.ttw__handle, 3, str(value))


def ttw__http_fields(text: str) -> list[str]:
    parts: list[str] = []
    part = ""
    escaped = False
    quoted = False
    for letter in text:
        if escaped:
            part += letter
            escaped = False
        elif quoted and letter == "\\":
            escaped = True
        elif letter == "," and not quoted:
            parts.append(part)
            part = ""
        else:
            if letter == '"':
                quoted = not quoted
            part += letter
    if part != "":
        parts.append(part)
    return [found.strip() for found in parts]


def ttw__http_bare(value: str) -> str:
    return value[1:-1] if value.startswith('"') and value.endswith('"') else value


def ttw__http_hash(algorithm: str) -> str:
    names = {"MD5": "md5", "SHA": "sha1", "SHA-256": "sha256", "SHA-512": "sha512"}
    return names.get(algorithm.upper().removesuffix("-SESS"), "")


def ttw__http_digest(name: str, text: str) -> str:
    raw: bytes = ttw__native_hash(name, text.encode())
    return raw.hex()


def ttw__http_secret(name: str, login: str, after: str) -> str:
    first = ttw__http_digest(name, login)
    return first if after == "" else ttw__http_digest(name, first + after)


def ttw__http_proof(name: str, secret: str, middle: str, asked: str) -> str:
    second = ttw__http_digest(name, asked)
    return ttw__http_digest(name, f"{secret}:{middle}:{second}")


def ttw__http_claims(username: str, chal: dict[str, str], path: str, response: str) -> str:
    realm, nonce = chal["realm"], chal["nonce"]
    return f'Digest username="{username}", realm="{realm}", nonce="{nonce}", uri="{path}", response="{response}"'


def ttw__http_uri(url: str) -> str:
    place = url.partition("://")[2].partition("#")[0]
    start = place.find("/")
    return place[start:] if start >= 0 else "/"
"""

REQUESTS_SOURCE = r"""
class RequestsPrepared:
    def __init__(
        self,
        *,
        ttw__method: str,
        ttw__url: str,
        ttw__headers: str,
        ttw__content: bytes,
        ttw__readable: bool,
    ) -> None:
        body: bytes | str | None = None
        if len(ttw__content) > 0 and ttw__readable:
            body = ttw__content.decode()
        elif len(ttw__content) > 0:
            body = ttw__content
        self.ttw__handle: int = ttw__native_net_open_client(True, 2, "")
        self.method: str = ttw__method
        self.url: str = ttw__url
        self.body: bytes | str | None = body
        ttw__native_net_note(self.ttw__handle, 0, ttw__headers)

    @property
    def headers(self) -> HttpSessionHeaders:
        return HttpSessionHeaders(ttw__handle=self.ttw__handle)


class RequestsAsk:
    def __init__(
        self,
        method: str,
        url: str,
        target: str,
        headers: str,
        jar: str,
        content: bytes,
        readable: bool,
        waits: tuple[float, float],
        follow: bool,
        through: own[dict[str, str]],
        trusts: bool,
        verify: bool | None,
        place: str,
    ) -> None:
        self.method: str = method
        self.url: str = url
        self.target: str = target
        self.headers: str = headers
        self.jar: str = jar
        self.content: bytes = content
        self.readable: bool = readable
        self.waits: tuple[float, float] = waits
        self.follow: bool = follow
        self.through: dict[str, str] = through
        self.trusts: bool = trusts
        self.verify: bool | None = verify
        self.place: str = place


class RequestsAuthBase:
    def __call__(self, r: RequestsPrepared) -> RequestsPrepared:
        raise NotImplementedError("Auth hooks must be callable.")

    def ttw__answered(self, r: RequestsResponse) -> RequestsResponse:
        return r


class RequestsHTTPBasicAuth(RequestsAuthBase):
    def __init__(self, username: str, password: str) -> None:
        self.username: str = username
        self.password: str = password

    def __call__(self, r: RequestsPrepared) -> RequestsPrepared:
        r.headers["Authorization"] = ttw__requests_basic(self.username, self.password)
        return r


class RequestsHTTPProxyAuth(RequestsHTTPBasicAuth):
    def __call__(self, r: RequestsPrepared) -> RequestsPrepared:
        r.headers["Proxy-Authorization"] = ttw__requests_basic(self.username, self.password)
        return r


class RequestsHTTPDigestAuth(RequestsAuthBase):
    def __init__(self, username: str, password: str) -> None:
        self.username: str = username
        self.password: str = password
        self._thread_local: HttpDigestState = HttpDigestState(ttw__handle=ttw__native_net_open_client(True, 2, ""))

    def init_per_thread_state(self) -> None:
        return None

    def build_digest_header(self, method: str, url: str) -> str | None:
        state = self._thread_local
        chal = state.chal
        realm, nonce = chal["realm"], chal["nonce"]
        qop, algorithm, opaque = chal.get("qop", ""), chal.get("algorithm", ""), chal.get("opaque", "")
        kind = algorithm.upper() or "MD5"
        name = ttw__http_hash(kind)
        if name == "" or (kind.endswith("-SESS") and kind != "MD5-SESS"):
            return None
        path = ttw__http_uri(url)
        login = f"{self.username}:{realm}:{self.password}"
        state.nonce_count = state.nonce_count + 1 if nonce == state.last_nonce else 1
        count = f"{state.nonce_count:08x}"
        cnonce = os.urandom(8).hex()
        secret = ttw__http_secret(name, login, f":{nonce}:{cnonce}" if kind == "MD5-SESS" else "")
        if qop != "" and "auth" not in qop.split(","):
            return None
        middle = nonce if qop == "" else f"{nonce}:{count}:{cnonce}:auth"
        response = ttw__http_proof(name, secret, middle, f"{method}:{path}")
        state.last_nonce = nonce
        base = ttw__http_claims(self.username, chal, path, response)
        if opaque != "":
            base += f', opaque="{opaque}"'
        if algorithm != "":
            base += f', algorithm="{algorithm}"'
        if qop != "":
            base += f', qop="auth", nc={count}, cnonce="{cnonce}"'
        return base

    def handle_redirect(self, r: RequestsResponse) -> None:
        if r.is_redirect:
            self._thread_local.num_401_calls = 1

    def handle_401(self, r: RequestsResponse) -> RequestsResponse:
        state = self._thread_local
        given = r.headers.get("www-authenticate", "")
        asked = 400 <= r.status_code < 500 and "digest" in given.lower()
        if not asked or state.num_401_calls >= 2:
            state.num_401_calls = 1
            return r
        state.num_401_calls += 1
        state.chal = ttw__requests_challenge(given)
        return ttw__requests_again(r, self.build_digest_header(ttw__requests_method(r), r.url) or "")

    def ttw__answered(self, r: RequestsResponse) -> RequestsResponse:
        answer = self.handle_401(r)
        self.handle_redirect(answer)
        return answer

    def __call__(self, r: RequestsPrepared) -> RequestsPrepared:
        if self._thread_local.last_nonce != "":
            given = self.build_digest_header(r.method, r.url)
            if given is not None:
                r.headers["Authorization"] = given
        self._thread_local.num_401_calls = 1
        return r


def ttw__requests_basic(username: str, password: str) -> str:
    return "Basic " + ttw__native_net_code(username.encode("latin-1") + b":" + password.encode("latin-1"))


def ttw__requests_login(pair: tuple[str, str] | None) -> RequestsAuthBase | None:
    if pair is None:
        return None
    return RequestsHTTPBasicAuth(pair[0], pair[1])


def ttw__requests_challenge(given: str) -> dict[str, str]:
    start = given.lower().find("digest ")
    fields = given if start < 0 else given[:start] + given[start + 7 :]
    chal: dict[str, str] = {}
    for part in ttw__http_fields(fields):
        name, equals, value = part.partition("=")
        if equals != "":
            chal[name] = ttw__http_bare(value)
    return chal


def ttw__requests_method(r: RequestsResponse) -> str:
    return ttw__native_net_method(r.ttw__asked)


def ttw__requests_answer(request: int, url: str, waits: tuple[float, float]) -> RequestsResponse:
    made = ttw__requests_response(ttw__http_raw(request), url, waits)
    made.ttw__asked = request
    made.ttw__waits = waits
    return made


def ttw__requests_again(r: RequestsResponse, given: str) -> RequestsResponse:
    if given != "":
        ttw__http_header("Authorization", given)
    if not ttw__native_net_answer(r.ttw__asked, given):
        raise NotImplementedError("typethon sends a request again only while `auth` handles its answer")
    ttw__native_net_run(r.ttw__asked)
    made = ttw__requests_answer(r.ttw__asked, r.url, r.ttw__waits)
    $repeated
    return made


def ttw__requests_prepared(ask: RequestsAsk, url: str) -> RequestsPrepared:
    headers = ask.headers
    if len(ask.content) > 0 or ask.method not in ("GET", "HEAD"):
        headers = ttw__http_put(headers, "Content-Length", str(len(ask.content)))
    return RequestsPrepared(
        ttw__method=ask.method,
        ttw__url=url,
        ttw__headers=headers,
        ttw__content=ask.content,
        ttw__readable=ask.readable,
    )


def ttw__requests_started(client: int, ask: RequestsAsk, follow: bool, most: int) -> int:
    ttw__requests_through(client, ask.target, ask.through, ask.trusts)
    held = ttw__native_net_verifies(client)
    ttw__native_net_trust(client, ask.place)
    ttw__native_net_verify(client, ask.place != "" or (held if ask.verify is None else ask.verify))
    patience, within = ttw__http_patience(ask.waits[0]), ttw__http_patience(ask.waits[1])
    request = ttw__native_net_start(
        client, ask.method, ask.target, ask.headers, ask.jar, ask.content, within, follow, most
    )
    ttw__native_net_verify(client, held)
    ttw__native_net_connect_within(request, patience)
    return request


def ttw__requests_authorized(client: int, ask: RequestsAsk, auth: RequestsAuthBase, most: int) -> RequestsResponse:
    request = ttw__requests_started(client, ask, False, most)
    prepared = ttw__requests_prepared(ask, ttw__native_net_url(request))
    try:
        ttw__requests_raise(ttw__http_raw(request), ask.url, ask.waits)
        signed = auth(prepared)
        if signed.method != prepared.method or signed.url != prepared.url:
            raise NotImplementedError("typethon sends only the headers that `auth` sets on the request")
        headers = ttw__native_net_noted(signed.ttw__handle, 0)
        for name, value in ttw__http_given(headers):
            ttw__http_header(name, value)
        ttw__native_net_signed(request, headers)
        ttw__native_net_run(request)
        answer = auth.ttw__answered(ttw__requests_answer(request, ask.url, ask.waits))
        $none_passed
        while ask.follow and ttw__native_net_hop(request):
            $passed
            ttw__native_net_run(request)
            answer = auth.ttw__answered(ttw__requests_answer(request, ask.url, ask.waits))
        $kept
        return answer
    finally:
        ttw__native_net_release(request)
        ttw__native_net_close_client(prepared.ttw__handle)
"""

HTTPX_SOURCE = r"""
class HttpxDigestAuth:
    def __init__(self, username: str, password: str, *, ttw__basic: bool = False) -> None:
        self.ttw__username: str = username
        self.ttw__password: str = password
        self.ttw__basic: bool = ttw__basic
        self.ttw__state: HttpDigestState = HttpDigestState(
            ttw__handle=0 if ttw__basic else ttw__native_net_open_client(True, 1, ""),
        )

    def ttw__first(self, client: int, method: str, url: str) -> str:
        if self.ttw__basic:
            return "Basic " + ttw__native_net_basic(self.ttw__username, self.ttw__password)
        return "" if len(self.ttw__state.chal) == 0 else self.ttw__signed(client, method, url)

    def ttw__again(self, client: int, method: str, url: str, raw: HttpRaw) -> str:
        if self.ttw__basic or raw.error != 0 or raw.status != 401$elsewhere:
            return ""
        for name, value in ttw__http_raw_pairs(raw.headers):
            if name.lower() == "www-authenticate" and value.lower().startswith("digest "):
                self.ttw__state.chal = ttw__httpx_challenge(value[7:])
                self.ttw__state.nonce_count = 1
                return self.ttw__signed(client, method, url)
        return ""

    def ttw__signed(self, client: int, method: str, url: str) -> str:
        chal = self.ttw__state.chal
        nonce, opaque = chal["nonce"], chal.get("opaque", "")
        algorithm = chal.get("algorithm", "MD5")
        name = ttw__http_hash(algorithm)
        if name == "":
            raise $unknown
        path = ttw__http_uri(ttw__http_normal(client, url))
        count = f"{self.ttw__state.nonce_count:08x}"
        cnonce = os.urandom(8).hex()
        self.ttw__state.nonce_count += 1
        login = f"{self.ttw__username}:{chal['realm']}:{self.ttw__password}"
        after = f":{nonce}:{cnonce}" if algorithm.lower().endswith("-sess") else ""
        plain = "qop" not in chal
        if not plain:
            ttw__httpx_qop(chal["qop"])
        middle = nonce if plain else f"{nonce}:{count}:{cnonce}:auth"
        response = ttw__http_proof(name, ttw__http_secret(name, login, after), middle, f"{method}:{path}")
        base = ttw__http_claims(self.ttw__username, chal, path, response)
        base += f", algorithm={algorithm}"
        if opaque != "":
            base += f', opaque="{opaque}"'
        if not plain:
            base += f', qop=auth, nc={count}, cnonce="{cnonce}"'
        return base


def ttw__httpx_auth(pair: tuple[str, str] | None) -> HttpxDigestAuth | None:
    if pair is None:
        return None
    return HttpxDigestAuth(pair[0], pair[1], ttw__basic=True)


def ttw__httpx_challenge(fields: str) -> dict[str, str]:
    chal: dict[str, str] = {}
    for part in ttw__http_fields(fields):
        name, equals, value = part.partition("=")
        if equals == "":
            raise ValueError("not enough values to unpack (expected 2, got 1)")
        chal[$field] = ttw__http_bare($held)
    if "realm" not in chal or "nonce" not in chal:
        raise HttpxProtocolError("Malformed Digest WWW-Authenticate header")
    return chal


def ttw__httpx_qop(qop: str) -> None:
    kinds = qop.replace(", ", ",").split(",")
    if "auth" in kinds:
        return
    if kinds == ["auth-int"]:
        raise NotImplementedError("Digest auth-int support is not yet implemented")
    raise HttpxProtocolError(f'Unexpected qop value "{qop.encode()!r}" in digest auth')


def ttw__http_normal(client: int, url: str) -> str:
    request = ttw__native_net_start(client, "GET", url, "", "", b"", -1.0, False, 0)
    found: str = ttw__native_net_url(request)
    ttw__native_net_release(request)
    return found
"""
