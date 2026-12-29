import gzip
import hashlib
import json
import re
import time
import zlib
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler

SLOW_SECONDS = 1.5
PAST = "Thu, 01 Jan 1970 00:00:00 GMT"
HASHES = {"MD5": "md5", "SHA": "sha1", "SHA-256": "sha256", "SHA-512": "sha512"}
FIELD = re.compile(r'(\w+)=(?:"([^"]*)"|([^\s,]+))')
REALM = "a, realm"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    connections = 0
    dropped = 0

    def setup(self) -> None:
        super().setup()
        type(self).connections += 1
        self.number = type(self).connections

    def log_message(self, format: str, *args: object) -> None:
        return None

    def reply(self, status: int, body: bytes, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def chunked(self) -> None:
        self.send_response(200)
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()
        for part in (b"ab", b"cd", b"efg"):
            self.wfile.write(b"%x\r\n%s\r\n" % (len(part), part))
        self.wfile.write(b"0\r\n\r\n")

    def login(self) -> None:
        self.send_response(200)
        cookies = ["session=s3cret; Path=/; HttpOnly", "old=1; Max-Age=0", "deep=1; Path=/deep", "safe=1; Secure"]
        for cookie in [*cookies, "far=1; Domain=example.com"]:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def drop(self) -> None:
        type(self).dropped += 1
        self.close_connection = True

    def framed(self, length: str, cookie: str = "a=1") -> None:
        self.send_response(200)
        self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", length)
        self.end_headers()
        self.wfile.write(b"hello")
        self.close_connection = True

    def members(self, last: bytes, cut: int) -> None:
        parts = gzip.compress(b"one ", mtime=0) + gzip.compress(b"two", mtime=0) + last
        self.reply(200, parts[: len(parts) - cut], {"Content-Encoding": "gzip"})

    def packed(self, times: int) -> None:
        body = b"packed"
        for _ in range(times):
            body = gzip.compress(body, mtime=0)
        self.reply(200, body, {"Content-Encoding": ", ".join(["gzip"] * times)})

    def wide(self, size: int) -> None:
        self.reply(200, b"wide", {"X-One": "a" * size, "X-Two": "b" * size})

    def written(self, body: bytes, kind: str) -> None:
        self.reply(200, body, {"Content-Type": kind})

    def seen(self, *names: str) -> None:
        self.reply(200, " | ".join(self.headers.get(name, "-") for name in names).encode())

    def signed(self, method: str, given: dict[str, str]) -> bool:
        kind = given["algorithm"].upper()
        if kind.endswith("-SESS") and "cnonce" not in given:
            return False

        def digest(text: str) -> str:
            return hashlib.new(HASHES[kind.removesuffix("-SESS")], text.encode()).hexdigest()

        first, nonce = digest(f"me:{REALM}:pw"), given["nonce"]
        if kind.endswith("-SESS"):
            first = digest(f"{first}:{nonce}:{given['cnonce']}")
        middle = f"{nonce}:{given['nc']}:{given['cnonce']}:auth" if "qop" in given else nonce
        whole = digest(f"{first}:{middle}:{digest(f'{method}:{self.path}')}")
        return given["uri"] == self.path and given["realm"] == REALM and given["response"] == whole

    def digest(self, method: str, body: bytes) -> None:
        _, _, kind, qop, _ = self.path.split("/", 4)
        written = self.headers.get("Authorization", "")
        given = {name: quoted or bare for name, quoted, bare in FIELD.findall(written)}
        if written.startswith("Digest ") and self.signed(method, given):
            seen = [given.get("nc", "-"), given.get("opaque", "-"), self.headers.get("Cookie", "-"), body.decode()]
            self.reply(200, " | ".join(seen).encode())
            return
        asks = f'Digest realm="{REALM}", nonce="n0", opaque="kept", algorithm={kind}'
        asks += ', qop="auth,auth-int"' if qop == "auth" else ""
        self.reply(401, b"asked", {"WWW-Authenticate": asks, "Set-Cookie": "step=1; Path=/digest"})

    def safety(self) -> dict[str, Callable[[], None]]:
        elsewhere = f"http://localhost:{self.connection.getsockname()[1]}/cookies"
        return {
            "/cookies": lambda: self.seen("Cookie"),
            "/deep/cookies": lambda: self.seen("Cookie"),
            "/login": self.login,
            "/logout": lambda: self.reply(200, b"", {"Set-Cookie": f"session=; Expires={PAST}; Path=/"}),
            "/enter": lambda: self.reply(302, b"", {"Set-Cookie": "entered=1; Path=/", "Location": "/cookies"}),
            "/away": lambda: self.reply(302, b"", {"Location": elsewhere}),
            "/drop": self.drop,
            "/dropped": lambda: self.reply(200, str(self.dropped).encode()),
            "/a/b?next=/x/y": lambda: self.reply(302, b"", {"Location": "c"}),
            "/auth/hop": lambda: self.reply(302, b"", {"Location": "seen"}),
            "/auth/seen": lambda: self.seen("Host", "Authorization"),
            "/auth/move": lambda: self.reply(302, b"", {"Location": "token"}),
            "/auth/token": lambda: self.seen("X-Token", "Authorization", "Proxy-Authorization"),
            "/digest/hop": lambda: self.reply(302, b"", {"Location": "MD5/auth/z"}),
            "/latin": lambda: self.written("caf\xe9".encode("latin-1"), "text/html"),
            "/wide/16": lambda: self.written('{"a": "\ud55c"}'.encode("utf-16"), "application/data"),
            "/wide/32": lambda: self.written('{"a": "\ud55c"}'.encode("utf-32"), "application/data"),
            "/wide/32-be": lambda: self.written('{"a": "\ud55c"}'.encode("utf-32-be"), "application/data"),
            "/korean": lambda: self.written("\ud55c\uae00".encode("euc-kr"), "text/plain; charset=euc-kr"),
            "/korean/plain": lambda: self.written(b"plain", "text/plain; charset=EUC-KR"),
            "/unknown": lambda: self.written("caf\xe9".encode(), 'text/plain; charset="nope"'),
        }

    def limits(self) -> dict[str, Callable[[], None]]:
        return {
            "/length/twice": lambda: self.framed("5, 5"),
            "/length/two": lambda: self.framed("5, 6"),
            "/length/letters": lambda: self.framed("5x"),
            "/length/empty": lambda: self.framed(""),
            "/length/return": lambda: self.framed("5", "a=1\rX-Admin: yes"),
            "/members": lambda: self.members(b"", 0),
            "/members/spoiled": lambda: self.members(b"junk", 0),
            "/members/cut": lambda: self.members(b"", 9),
            "/cut": lambda: self.reply(200, zlib.compress(b"deflated")[:-4], {"Content-Encoding": "deflate"}),
            "/packed/5": lambda: self.packed(5),
            "/packed/6": lambda: self.packed(6),
            "/wide": lambda: self.wide(40_000),
            "/wider": lambda: self.wide(200_000),
        }

    def slow(self) -> None:
        time.sleep(SLOW_SECONDS)
        try:
            self.reply(200, b"late")
        except OSError:
            self.close_connection = True

    def route(self, method: str) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        path = self.path
        table = {
            "/hello": lambda: self.reply(200, b"hello", {"X-Test": "yes"}),
            "/chunked": self.chunked,
            "/gzip": lambda: self.reply(200, gzip.compress(b"zipped", mtime=0), {"Content-Encoding": "gzip"}),
            "/deflate": lambda: self.reply(200, zlib.compress(b"deflated"), {"Content-Encoding": "deflate"}),
            "/redirect": lambda: self.reply(302, b"", {"Location": "/hello"}),
            "/loop": lambda: self.reply(302, b"", {"Location": "/loop"}),
            "/conn": lambda: self.reply(200, str(self.number).encode()),
            "/missing": lambda: self.reply(404, b"nope"),
            "/robots.txt": lambda: self.reply(200, b"User-agent: *\nDisallow: /private\nDisallow: /caf\xc3\xa9\n"),
            "/forbidden": lambda: self.reply(403, b"no"),
            "/slow": self.slow,
            "/json": lambda: self.reply(200, b'{"a": 1, "b": [1, 2]}', {"Content-Type": "application/json"}),
            **self.safety(),
            **self.limits(),
        }
        if path in table:
            table[path]()
            return
        if path.startswith("/digest/"):
            self.digest(method, body)
            return
        if path == "/parts":
            self.reply(200, repr(body).encode())
            return
        echo = {
            "method": method,
            "path": path,
            "type": self.headers.get("Content-Type", ""),
            "mine": self.headers.get("X-Mine", ""),
            "body": body.decode(),
        }
        if echo["type"] == "application/json":
            echo["body"] = json.dumps(json.loads(body), sort_keys=True)
        self.reply(200, json.dumps(echo, sort_keys=True).encode(), {"Content-Type": "application/json"})

    def do_GET(self) -> None:
        self.route("GET")

    def do_POST(self) -> None:
        self.route("POST")

    def do_PUT(self) -> None:
        self.route("PUT")

    def do_QUERY(self) -> None:
        self.route("QUERY")

    def do_DELETE(self) -> None:
        self.route("DELETE")
