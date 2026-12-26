import base64
import gzip
import hashlib
import importlib.util
import json
import re
import socket
import threading
import time
import zlib
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from support.native import GUARD, build_program, run_binary, run_script, same_as_cpython
from support.web_client import free_port

HOST = "127.0.0.1"
URLS = """URL = f"http://127.0.0.1:{sys.argv[1]}"
CLOSED = f"http://127.0.0.1:{sys.argv[2]}/"
PLAIN = f"https://127.0.0.1:{sys.argv[3]}/"
"""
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

    def do_DELETE(self) -> None:
        self.route("DELETE")


@pytest.fixture(scope="module")
def port() -> Iterator[int]:
    server = ThreadingHTTPServer((HOST, 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def indented(statements: str) -> str:
    return "\n".join("    " + line for line in statements.strip().splitlines())


def sync(statements: str, imports: str = "import httpx") -> tuple[str, str]:
    return imports, indented(statements)


def asynchronous(statements: str, helpers: str = "") -> str:
    head = f"import asyncio\nimport httpx\nimport sys\n\n{URLS}\n{helpers}\n"
    return f"{head}\nasync def main() -> None:\n{indented(statements)}\n{ASYNC_GUARD}"


def together(cases: dict[str, tuple[str, str]]) -> str:
    imports = sorted({"import sys", *(line for given, _ in cases.values() for line in given.splitlines())})
    funcs = "".join(f"def case_{name}() -> None:\n{body}\n\n\n" for name, (_, body) in cases.items())
    picks = "".join(f'    if sys.argv[4] == "{name}":\n        case_{name}()\n' for name in cases)
    return "\n".join(imports) + f"\n\n{URLS}\n\n{funcs}def main() -> None:\n{picks}{GUARD}"


def echoed(method: str, path: str, kind: str = "", body: str = "", mine: str = "") -> str:
    fields = {"method": method, "path": path, "type": kind, "mine": mine, "body": body}
    return json.dumps(fields, sort_keys=True)


ASYNC_GUARD = '\n\nif __name__ == "__main__":\n    asyncio.run(main())\n'
FORM = "application/x-www-form-urlencoded"
FETCH = """
async def fetch(client: httpx.AsyncClient, path: str) -> str:
    r = await client.get(path)
    return r.text

"""
GATHERED = """
async def gathered(client: httpx.AsyncClient) -> None:
    a, b = await asyncio.gather(fetch(client, "/hello"), fetch(client, "/chunked"))
    print(a, b)

"""
CASES = {
    "get": (
        sync(
            """
r = httpx.get(URL + "/hello")
print(r.status_code, r.reason_phrase, r.text, r.content, r.headers["x-test"], r.is_success)
"""
        ),
        "200 OK hello b'hello' yes True\n",
    ),
    "framing": (
        sync(
            """
for path in ("/chunked", "/gzip", "/deflate"):
    print(httpx.get(URL + path).text)
"""
        ),
        "abcdefg\nzipped\ndeflated\n",
    ),
    "redirects": (
        sync(
            """
r = httpx.get(URL + "/redirect")
print(r.status_code, r.headers["location"], r.is_redirect)
f = httpx.get(URL + "/redirect", follow_redirects=True)
print(f.status_code, f.text)
try:
    httpx.get(URL + "/loop", follow_redirects=True)
except httpx.TooManyRedirects as e:
    print("loop", str(e))
"""
        ),
        "302 /hello True\n200 hello\nloop Exceeded maximum allowed redirects.\n",
    ),
    "header_default": (
        sync(
            """
r = httpx.get(URL + "/hello")
print(r.headers.get("x-test", "").split(";"), r.headers.get("x-none", "none").upper(), r.headers.get("x-none"))
"""
        ),
        "['yes'] NONE None\n",
    ),
    "client_sends": (
        sync(
            """
with httpx.Client(base_url=URL, headers={"X-Mine": "1"}) as client:
    print(client.post("/echo", json={"k": 1}).text)
    print(client.get("/query", params={"a": "x y", "b": 2}).text)
    print(client.put("/form", data={"u": "v w"}).text)
    print(client.delete("/gone").status_code)
    try:
        client.post("/echo", json={"k": float("nan")})
    except ValueError:
        print("no NaN in JSON")
"""
        ),
        "\n".join(
            [
                echoed("POST", "/echo", "application/json", '{"k": 1}', "1"),
                echoed("GET", "/query?a=x+y&b=2", mine="1"),
                echoed("PUT", "/form", FORM, "u=v+w", "1"),
                "200",
                "no NaN in JSON",
            ]
        )
        + "\n",
    ),
    "json_value": (
        sync(
            """
data = httpx.get(URL + "/json").json()
print(data["a"], data["b"])
"""
        ),
        "1 [1, 2]\n",
    ),
    "status_error": (
        sync(
            """
r = httpx.get(URL + "/missing")
print(r.status_code, r.is_client_error, r.text)
try:
    r.raise_for_status()
except httpx.HTTPStatusError as e:
    print(e.response.status_code, str(e).split("\\n")[0])
"""
        ),
        "404 True nope\n404 Client error '404 Not Found' for url 'http://127.0.0.1:@PORT@/missing'\n",
    ),
    "keep_alive": (
        sync(
            """
with httpx.Client() as client:
    print(client.get(URL + "/conn").text == client.get(URL + "/conn").text)
print(httpx.get(URL + "/conn").text == httpx.get(URL + "/conn").text)
"""
        ),
        "True\nFalse\n",
    ),
    "timeouts_and_refusals": (
        sync(
            """
try:
    httpx.get(URL + "/slow", timeout=0.2)
except httpx.ReadTimeout as e:
    print("read timeout", str(e))
try:
    httpx.get(CLOSED)
except httpx.ConnectError:
    print("connect error")
except httpx.RequestError:
    print("request error")
"""
        ),
        "read timeout timed out\nconnect error\n",
    ),
    "requests": (
        sync(
            """
r = requests.get(URL + "/hello")
print(r.status_code, r.ok, r.text, r.headers["X-Test"], r.reason)
with requests.Session() as s:
    print(s.get(URL + "/json").json()["a"])
    m = s.get(URL + "/missing")
    try:
        m.raise_for_status()
    except requests.exceptions.HTTPError as e:
        print(e)
print(requests.post(URL + "/echo", data={"u": "v"}).text)
try:
    requests.post(URL + "/echo", json={"k": float("inf")})
except requests.exceptions.InvalidJSONError:
    print("no Infinity in JSON")
try:
    requests.get(CLOSED)
except requests.ConnectionError:
    print("connection error")
""",
            "import requests",
        ),
        "200 True hello yes OK\n1\n404 Client Error: Not Found for url: http://127.0.0.1:@PORT@/missing\n"
        + echoed("POST", "/echo", FORM, "u=v")
        + "\nno Infinity in JSON\nconnection error\n",
    ),
}
ASYNC = asynchronous(
    """
async with httpx.AsyncClient(base_url=URL) as client:
    await gathered(client)
    try:
        await asyncio.wait_for(fetch(client, "/slow"), 0.2)
    except TimeoutError:
        print("cancelled")
    print(await fetch(client, "/hello"))
    try:
        await client.get(CLOSED)
    except httpx.ConnectError:
        print("connect error")
""",
    FETCH + GATHERED,
)
GATHERS = "hello abcdefg\ncancelled\nhello\nconnect error\n"
URLLIB = sync(
    """
with urllib.request.urlopen(URL + "/hello") as r:
    print(r.status, r.read(), r.headers["X-Test"], r.geturl() == URL + "/hello")
try:
    urllib.request.urlopen(URL + "/missing")
except urllib.error.HTTPError as e:
    print(e.code, e)
print(urllib.request.urlopen(URL + "/redirect").read())
body = json.dumps({"a": 1}).encode()
request = urllib.request.Request(URL + "/echo", data=body, headers={"Content-Type": "application/json", "x-mine": "me"})
print(request.get_method(), request.headers, request.full_url == URL + "/echo", request.has_header("X-mine"))
with urllib.request.urlopen(request, timeout=5.0) as r:
    print(json.loads(r.read()))
request = urllib.request.Request(URL + "/echo", method="PUT")
request.add_header("X-Mine", "you é")
with urllib.request.urlopen(request, data=b"raw") as r:
    print(json.load(r))
for path in ["/gzip", "/missing"]:
    request = urllib.request.Request(URL + path, headers={"User-Agent": "test"})
    try:
        print(urllib.request.urlopen(request).read())
    except OSError as e:
        print(type(e).__name__, isinstance(e, urllib.error.URLError))
try:
    urllib.request.urlopen(CLOSED)
except urllib.error.URLError as e:
    print("closed")
try:
    urllib.request.urlopen(urllib.request.Request(URL + "/hello", headers={"X-Bad": "a\\nb"}))
except ValueError as e:
    print(e)
""",
    "import json\nimport urllib.error\nimport urllib.request",
)

ROBOTS = sync(
    """
rules = urllib.robotparser.RobotFileParser(URL + "/robots.txt")
rules.read()
print(rules, float(rules.mtime()) > 0.0)
print([rules.can_fetch("bot", URL + path) for path in ["/", "/private/a", "/caf%c3%a9"]])
for path in ["/missing", "/forbidden"]:
    rules = urllib.robotparser.RobotFileParser(URL + path)
    rules.read()
    print(rules.can_fetch("bot", URL + "/private"), rules.allow_all, rules.disallow_all)
unreached = urllib.robotparser.RobotFileParser(CLOSED)
try:
    unreached.read()
except OSError:
    print("closed")
""",
    "import urllib.robotparser",
)
PATIENT = sync(
    """
socket.setdefaulttimeout(0.3)
try:
    print(urllib.request.urlopen(URL + "/slow").read())
except OSError:
    print("late")
print(urllib.request.urlopen(URL + "/slow", timeout=None).read())
print(urllib.request.urlopen(URL + "/slow", timeout=20).read())
socket.setdefaulttimeout(None)
print(urllib.request.urlopen(URL + "/slow").read())
""",
    "import socket\nimport urllib.request",
)


OPENERS = """
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: HTTPResponse,
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


class Marked(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: HTTPResponse,
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        following = super().redirect_request(req, fp, code, msg, headers, newurl)
        if following is None:
            return None
        print(code, msg, headers.get("Location"), following.get_method(), following.unverifiable)
        return urllib.request.Request(newurl.replace("/hello", "/echo"), headers={"X-Mine": "marked"})


class Twice(urllib.request.HTTPRedirectHandler):
    max_repeats = 2


def refused(opener: urllib.request.OpenerDirector, path: str) -> None:
    try:
        with opener.open(URL + path, timeout=30) as r:
            print(r.status, r.read())
    except urllib.error.HTTPError as e:
        print(repr(e), e, e.code, e.status, e.reason, e.url == URL + path, e.geturl() == e.url, e.headers["Location"])


def chunks(r: HTTPResponse) -> list[bytes]:
    found: list[bytes] = []
    while True:
        chunk = r.read(2)
        if not chunk:
            return found
        found.append(chunk)


def main() -> None:
    refused(urllib.request.build_opener(NoRedirect), "/redirect")
    refused(urllib.request.build_opener(NoRedirect()), "/redirect")
    refused(urllib.request.build_opener(), "/redirect")
    refused(urllib.request.build_opener(Twice), "/loop")
    refused(urllib.request.build_opener(urllib.request.ProxyHandler({})), "/loop")
    with urllib.request.build_opener(Marked).open(URL + "/redirect") as r:
        print(json.loads(r.read())["mine"], r.url == URL + "/echo")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor())
    opener.addheaders = [("User-agent", "mine"), ("X-Mine", "standing")]
    print(opener.open(URL + "/enter").read(), opener.open(URL + "/cookies").read())
    print(json.load(opener.open(urllib.request.Request(URL + "/echo", data=b"x=1"), timeout=5))["mine"])
    with urllib.request.urlopen(URL + "/hello") as r:
        print(r.length, chunks(r), r.length, r.read(), r.getheader("x-test"), r.getheader("nope", "-"), r.closed)
        print(r.info().get("X-Test"), r.headers.get_content_charset(), r.headers.get("nope", "none"))
    print(r.closed, r.readlines(), [line for line in r])
    both = urllib.request.Request(URL + "/echo", headers={"X-Mine": "sent"}, method="")
    both.add_unredirected_header("X-Mine", "once")
    print(both.get_method(), json.load(urllib.request.urlopen(both))["mine"])
    with urllib.request.urlopen(URL + "/chunked") as r:
        print(r.length, r.readline(), [line for line in r])
    for line in urllib.request.urlopen(URL + "/korean"):
        print(len(line))
    print(urllib.request.urlopen(URL + "/korean").headers.get_content_charset())
    try:
        urllib.request.urlopen(URL + "/missing")
    except urllib.error.HTTPError as e:
        with e:
            print(e.read(2), e.read(), e.fp is None, e.closed)
        print(e.closed)
    try:
        urllib.request.urlopen(URL + "/missing")
    except urllib.error.HTTPError as e:
        print(e.info().get_content_type(), e.read())
        e.close()
    try:
        urllib.request.urlopen(URL + "/slow", timeout=0.2)
    except TimeoutError as e:
        print("late", e)
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    print(urllib.request.urlopen(URL + "/hello", context=context).read())
    secure = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context))
    print(secure.open(URL + "/hello").read())
    installed = urllib.request.build_opener(NoRedirect)
    installed.addheaders = [("X-Mine", "installed")]
    urllib.request.install_opener(installed)
    print(json.load(urllib.request.urlopen(URL + "/echo"))["mine"])
    try:
        urllib.request.urlopen(URL + "/redirect")
    except urllib.error.HTTPError as e:
        print(e)
"""
OPENER_IMPORTS = """import json
import ssl
import sys
import urllib.error
import urllib.request
from http.client import HTTPMessage, HTTPResponse
"""


def basic(login: str) -> str:
    return "Basic " + base64.b64encode(login.encode()).decode()


SAFE = {
    "httpx_seconds": (
        sync("""
for seconds in (float("nan"), 1e300, float("inf"), -1.0, -1e300):
    try:
        httpx.get(URL + "/plain", timeout=seconds)
        print("sent")
    except (ValueError, OverflowError) as e:
        print(type(e).__name__, e)
"""),
        "ValueError Invalid value NaN (not a number)\n"
        "OverflowError timestamp out of range for platform time_t\n"
        "OverflowError timestamp out of range for platform time_t\n"
        "ValueError Timeout value out of range\n"
        "OverflowError timestamp out of range for platform time_t\n",
    ),
    "requests_seconds": (
        sync(
            """
for seconds in (float("nan"), 1e300, float("inf"), -1.0, -1e300):
    try:
        requests.get(URL + "/plain", timeout=seconds)
        print("sent")
    except (ValueError, OverflowError) as e:
        print(type(e).__name__, e)
""",
            "import requests",
        ),
        "ValueError Invalid value NaN (not a number)\n"
        "OverflowError timestamp out of range for platform time_t\n"
        "OverflowError timestamp out of range for platform time_t\n"
        + "".join(
            f"ValueError Attempted to set connect timeout to {seconds}, "
            "but the timeout cannot be set to a value less than or equal to 0.\n"
            for seconds in (-1.0, -1e300)
        ),
    ),
    "httpx_cookies": (
        sync(
            """
with httpx.Client(cookies={"lang": "ko"}) as client:
    client.post(URL + "/login")
    print(client.get(URL + "/cookies").text)
    print(client.get(URL + "/deep/cookies").text)
    print(client.get(URL + "/cookies", cookies={"once": "1"}).text)
    client.get(URL + "/logout")
    print(client.get(URL + "/cookies").text)
    print(client.get(URL + "/enter", follow_redirects=True).text)
    print(client.get(URL + "/cookies", headers={"Cookie": "a=b"}).text)
with httpx.Client() as client:
    print(client.get(URL + "/away", cookies={"once": "1"}, follow_redirects=True).text)
    print(client.get(URL + "/away", headers={"Cookie": "a=b"}, follow_redirects=True).text)
    client.post(URL + "/login")
    print(client.get(URL + "/away", follow_redirects=True).text)
print(httpx.get(URL + "/enter", follow_redirects=True).text)
"""
        ),
        "lang=ko; session=s3cret\ndeep=1; lang=ko; session=s3cret\nlang=ko; once=1; session=s3cret\nlang=ko\n"
        "lang=ko; entered=1\na=b\n-\n-\n-\nentered=1\n",
    ),
    "requests_cookies": (
        sync(
            """
with requests.Session() as session:
    session.post(URL + "/login")
    print(session.get(URL + "/cookies").text)
    print(session.get(URL + "/cookies", cookies={"once": "1"}).text)
    print(session.get(URL + "/away").text)
    session.get(URL + "/logout")
    print(session.get(URL + "/cookies").text)
    print(session.get(URL + "/enter").text)
print(requests.get(URL + "/enter", cookies={"once": "1"}).text)
print(requests.get(URL + "/away", headers={"Cookie": "a=b"}).text)
""",
            "import requests",
        ),
        "session=s3cret\nsession=s3cret; once=1\n-\n-\nentered=1\nonce=1; entered=1\n-\n",
    ),
    "httpx_injection": (
        sync(
            """
for value in ["1\\nX-Admin: yes", "1\\r\\n", "1\\x002", " 1"]:
    try:
        print(httpx.get(URL + "/hello", headers={"X-Mine": value}).text)
    except httpx.LocalProtocolError as e:
        print(e)
    try:
        print(httpx.get(URL + "/hello", cookies={"a": value}).text)
    except httpx.LocalProtocolError as e:
        print(e)
for name in ["X Mine", "X:Mine", "X\\nMine"]:
    try:
        print(httpx.get(URL + "/hello", headers={name: "1"}).text)
    except httpx.LocalProtocolError as e:
        print(e)
try:
    print(httpx.request("GET /x HTTP/1.1\\r\\nX: y\\r\\n\\r\\n", URL + "/hello").text)
except httpx.LocalProtocolError as e:
    print(e)
for url in ["http://127.0.0.1\\x00.example.com/", URL + "/hel\\tlo", URL + "/hel\\x7flo"]:
    try:
        print(httpx.get(url).text)
    except httpx.InvalidURL as e:
        print(str(e).partition(" at ")[0])
"""
        ),
        "Illegal header value b'1\\nX-Admin: yes'\nIllegal header value b'a=1\\nX-Admin: yes'\n"
        "Illegal header value b'1\\r\\n'\nIllegal header value b'a=1\\r\\n'\n"
        "Illegal header value b'1\\x002'\nIllegal header value b'a=1\\x002'\n"
        "Illegal header value b' 1'\nhello\n"
        "Illegal header name b'X Mine'\nIllegal header name b'X:Mine'\nIllegal header name b'X\\nMine'\n"
        "Illegal method characters\n"
        "Invalid non-printable ASCII character in URL, '\\x00'\n"
        "Invalid non-printable ASCII character in URL, '\\t'\n"
        "Invalid non-printable ASCII character in URL, '\\x7f'\n",
    ),
    "requests_injection": (
        sync(
            """
for value in ["1\\nX-Admin: yes", " 1"]:
    try:
        print(requests.get(URL + "/hello", headers={"X-Mine": value}).text)
    except requests.RequestException as e:
        print(e)
try:
    print(requests.get(URL + "/hello", headers={"X\\nMine": "1"}).text)
except ValueError as e:
    print(e)
try:
    print(requests.get(URL + "/hello", cookies={"a": "1\\nX-Admin: yes"}).text)
except ValueError as e:
    print(e)
try:
    print(requests.request("GET\\n", URL + "/hello").text)
except ValueError as e:
    print(e)
print(requests.get(URL + "/hel\\tlo").json()["path"])
for tail in ("/a%2fb", "/%41%7e", "/50% off", "/x?q=100%", "/%zz", "/a%2f%?b=%20"):
    print(requests.get(URL + tail, params={"p": "1%"}).json()["path"])
""",
            "import requests",
        ),
        "Invalid leading whitespace, reserved character(s), or return character(s) in header value: "
        "'1\\nX-Admin: yes'\n"
        "Invalid leading whitespace, reserved character(s), or return character(s) in header value: ' 1'\n"
        "Invalid leading whitespace, reserved character(s), or return character(s) in header name: 'X\\nMine'\n"
        "Invalid header value b'a=1\\nX-Admin: yes'\n"
        "Method cannot contain non-token characters 'GET\\n' (found at least '\\n')\n"
        "/hel%09lo\n"
        "/a%2Fb?p=1%25\n/A~?p=1%25\n/50%25%20off?p=1%25\n/x?q=100%25&p=1%25\n/%25zz?p=1%25\n"
        "/a%252F%25?b=%20&p=1%25\n",
    ),
    "one_post": (
        sync(
            """
with httpx.Client() as client:
    before = int(client.get(URL + "/dropped").text)
    try:
        print(client.post(URL + "/drop", json={"amount": 10}).text)
    except httpx.RemoteProtocolError as e:
        print(e)
    print(int(client.get(URL + "/dropped").text) - before)
"""
        ),
        "Server disconnected without sending a response.\n1\n",
    ),
    "httpx_targets": (
        sync(
            """
print(httpx.get(URL + "/a/b?next=/x/y", follow_redirects=True).json()["path"])
print(httpx.get(URL + "/a#top", params={"q": "1"}).json()["path"])
print(httpx.get(URL + "/auth/seen", headers={"Host": "other"}).text)
HOST = URL.removeprefix("http://")
print(httpx.get("http://jo%40x.com:p%20w@" + HOST + "/auth/hop", follow_redirects=True).text)
print(httpx.get("http://user@" + HOST + "/auth/seen").text)
"""
        ),
        f"/a/c\n/a?q=1\nother | -\n{HOST}:@PORT@ | {basic('jo@x.com:p w')}\n{HOST}:@PORT@ | {basic('user:')}\n",
    ),
    "requests_targets": (
        sync(
            """
print(requests.get(URL + "/a/b?next=/x/y").json()["path"])
HOST = URL.removeprefix("http://")
print(requests.get("http://jo%40x.com:p%20w@" + HOST + "/auth/hop").text)
print(requests.get("http://user@" + HOST + "/auth/seen").text)
""",
            "import requests",
        ),
        f"/a/c\n{HOST}:@PORT@ | {basic('jo@x.com:p w')}\n{HOST}:@PORT@ | -\n",
    ),
    "httpx_text": (
        sync(
            """
for path in ["/latin", "/korean/plain", "/unknown"]:
    r = httpx.get(URL + path)
    print(r.encoding, ascii(r.text))
"""
        ),
        "utf-8 'caf\\ufffd'\neuc-kr 'plain'\nutf-8 'caf\\xe9'\n",
    ),
    "requests_text": (
        sync(
            """
for path in ["/latin", "/korean/plain", "/unknown"]:
    r = requests.get(URL + path)
    print(r.encoding, ascii(r.text))
""",
            "import requests",
        ),
        "ISO-8859-1 'caf\\xe9'\nEUC-KR 'plain'\nnope 'caf\\xe9'\n",
    ),
    "requests_errors": (
        sync(
            """
for late in [True, False]:
    try:
        if late:
            raise requests.ConnectTimeout("late")
        raise requests.exceptions.InvalidHeader("bad")
    except requests.Timeout as e:
        print("timeout", e, isinstance(e, requests.Timeout), isinstance(e, requests.ConnectionError))
    except requests.RequestException as e:
        print("other", e, isinstance(e, ValueError))
try:
    raise requests.ConnectTimeout("late")
except requests.ConnectionError as e:
    print("connection", e)
""",
            "import requests",
        ),
        "timeout late True True\nother bad True\nconnection late\n",
    ),
    "httpx_limits": (
        sync(
            """
for path in ["twice", "two", "letters", "empty", "return"]:
    try:
        print(path, httpx.get(URL + "/length/" + path).text)
    except httpx.RemoteProtocolError:
        print(path, "refused")
print(httpx.get(URL + "/packed/5").text, httpx.get(URL + "/packed/6").text)
print(len(httpx.get(URL + "/wide").headers["x-two"]))
try:
    print(httpx.get(URL + "/wider").text)
except httpx.RemoteProtocolError:
    print("too wide")
"""
        ),
        "twice hello\ntwo refused\nletters refused\nempty refused\nreturn refused\npacked packed\n40000\ntoo wide\n",
    ),
    "requests_limits": (
        sync(
            """
for path in ["twice", "letters", "empty"]:
    print(path, requests.get(URL + "/length/" + path).text)
print(requests.get(URL + "/packed/5").text, len(requests.get(URL + "/wide").headers["x-two"]))
try:
    print(requests.get(URL + "/packed/6").text)
except requests.exceptions.ContentDecodingError as e:
    print(e)
""",
            "import requests",
        ),
        "twice hello\nletters hello\nempty hello\npacked 40000\nToo many content encodings in the chain: 6 > 5\n",
    ),
}
UNREADABLE = "typethon decodes utf-8, ascii and latin-1 only, and this answer is in"
CHARSET = 'print({library}.get(URL + "/korean").content)\nprint({library}.get(URL + "/korean").text)'
REFUSED = """
try:
    {library}.get(PLAIN)
except {error}:
    print("refused")
"""
OWN = {
    "httpx_handshake": (sync(REFUSED.format(library="httpx", error="httpx.ConnectError")), "refused\n"),
    "requests_handshake": (
        sync(REFUSED.format(library="requests", error="requests.exceptions.SSLError"), "import requests"),
        "refused\n",
    ),
    "requests_null_host": (
        sync(
            """
try:
    print(requests.get(f"{URL}\\x00.example.com/hello").text)
except requests.exceptions.InvalidURL:
    print("invalid url")
""",
            "import requests",
        ),
        "invalid url\n",
    ),
}
ASKED = {**CASES, **SAFE, **OWN}


def reject_tls(listener: socket.socket) -> None:
    while True:
        try:
            link, _ = listener.accept()
        except OSError:
            return
        with link:
            link.recv(65536)
            link.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n")


@pytest.fixture(scope="module")
def ports(port: int) -> Iterator[list[str]]:
    with socket.create_server((HOST, 0)) as listener:
        threading.Thread(target=reject_tls, args=(listener,), daemon=True).start()
        yield [str(port), str(free_port()), str(listener.getsockname()[1])]


@pytest.mark.parametrize("library", ["httpx", "requests"])
def test_the_client_does_what_the_library_does(library: str, ports: list[str], tmp_path: Path) -> None:
    cases = {name: given for name, (given, _) in ASKED.items() if given[0] == f"import {library}"}
    program = together({**cases, "charset": sync(CHARSET.format(library=library), f"import {library}")})
    exe = build_program(program, tmp_path)
    want = {name: (0, ASKED[name][1].replace("@PORT@", ports[0]), "") for name in cases}
    done = {name: run_binary(exe, *ports, name) for name in cases}
    assert {name: (d.returncode, d.stdout, d.stderr) for name, d in done.items()} == want
    if importlib.util.find_spec(library):
        real = {name: run_script(program, *ports, name) for name in cases if name in SAFE}
        assert {name: (d.returncode, d.stdout, "") for name, d in real.items()} == {name: want[name] for name in real}
    stopped = run_binary(exe, *ports, "charset")
    assert (stopped.returncode, stopped.stdout) == (101, "b'\\xc7\\xd1\\xb1\\xdb'\n")
    assert f"{UNREADABLE} euc-kr" in stopped.stderr


def test_an_async_client_does_what_the_library_does(ports: list[str], tmp_path: Path) -> None:
    done = run_binary(build_program(ASYNC, tmp_path), *ports)
    assert (done.returncode, done.stdout, done.stderr) == (0, GATHERS, "")


def test_urlopen_prints_what_cpython_prints(ports: list[str], tmp_path: Path) -> None:
    same_as_cpython(together({"opened": URLLIB}), [*ports, "opened"], tmp_path)


@pytest.mark.parametrize("case", [ROBOTS, PATIENT], ids=["robots", "patient"])
def test_what_opens_urls_for_a_program_prints_what_cpython_prints(
    case: tuple[str, str], ports: list[str], tmp_path: Path
) -> None:
    same_as_cpython(together({"opened": case}), [*ports, "opened"], tmp_path)


def test_openers_print_what_cpython_prints(ports: list[str], tmp_path: Path) -> None:
    same_as_cpython(f"{OPENER_IMPORTS}\n{URLS}\n{OPENERS}{GUARD}", ports, tmp_path)


def test_the_logins_of_a_program_reach_the_server_as_the_libraries_send_them(ports: list[str], tmp_path: Path) -> None:
    program = (Path(__file__).parents[1] / "support" / "http_logins.py").read_text()
    same_as_cpython(program, [f"http://{HOST}:{ports[0]}"], tmp_path)


def test_the_clients_of_a_program_print_what_the_libraries_print(ports: list[str], tmp_path: Path) -> None:
    program = (Path(__file__).parents[1] / "support" / "http_clients.py").read_text()
    same_as_cpython(program, [f"http://{HOST}:{ports[0]}"], tmp_path)


def test_no_client_sends_a_line_that_a_program_put_in_a_header(ports: list[str], tmp_path: Path) -> None:
    program = (Path(__file__).parents[1] / "support" / "http_lines.py").read_text()
    same_as_cpython(program, [f"http://{HOST}:{ports[0]}"], tmp_path)
