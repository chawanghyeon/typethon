import gzip
import json
import threading
import time
import zlib
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from support.native import GUARD, run_cpython, run_native
from support.web_client import free_port

HOST = "127.0.0.1"
URL_LINE = 'URL = "http://127.0.0.1:@PORT@"\n'
SLOW_SECONDS = 1.5


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    connections = 0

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
            "/gzip": lambda: self.reply(200, gzip.compress(b"zipped"), {"Content-Encoding": "gzip"}),
            "/deflate": lambda: self.reply(200, zlib.compress(b"deflated"), {"Content-Encoding": "deflate"}),
            "/redirect": lambda: self.reply(302, b"", {"Location": "/hello"}),
            "/loop": lambda: self.reply(302, b"", {"Location": "/loop"}),
            "/conn": lambda: self.reply(200, str(self.number).encode()),
            "/missing": lambda: self.reply(404, b"nope"),
            "/slow": self.slow,
            "/json": lambda: self.reply(200, b'{"a": 1, "b": [1, 2]}', {"Content-Type": "application/json"}),
        }
        if path in table:
            table[path]()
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


def filled(text: str, port: int, closed: int) -> str:
    return text.replace("@PORT@", str(port)).replace("@CLOSED@", str(closed))


def indented(statements: str) -> str:
    return "\n".join("    " + line for line in statements.strip().splitlines())


def sync(statements: str, imports: str = "import httpx") -> str:
    return f"{imports}\n\n{URL_LINE}\n\ndef main() -> None:\n{indented(statements)}\n"


def asynchronous(statements: str, helpers: str = "") -> str:
    head = f"import asyncio\nimport httpx\n\n{URL_LINE}\n{helpers}\n"
    return f"{head}\nasync def main() -> None:\n{indented(statements)}\n"


def echoed(method: str, path: str, kind: str = "", body: str = "", mine: str = "") -> str:
    fields = {"method": method, "path": path, "type": kind, "mine": mine, "body": body}
    return json.dumps(fields, sort_keys=True)


def run(program: str, port: int, tmp_path: Path) -> str:
    guard = ASYNC_GUARD if "async def main" in program else GUARD
    code = filled(program, port, free_port()) + guard
    done = run_native(code, tmp_path)
    assert done.stderr == ""
    assert done.returncode == 0
    return done.stdout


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
    "client_sends": (
        sync(
            """
with httpx.Client(base_url=URL, headers={"X-Mine": "1"}) as client:
    print(client.post("/echo", json={"k": 1}).text)
    print(client.get("/query", params={"a": "x y", "b": 2}).text)
    print(client.put("/form", data={"u": "v w"}).text)
    print(client.delete("/gone").status_code)
"""
        ),
        "\n".join(
            [
                echoed("POST", "/echo", "application/json", '{"k": 1}', "1"),
                echoed("GET", "/query?a=x+y&b=2", mine="1"),
                echoed("PUT", "/form", FORM, "u=v+w", "1"),
                "200",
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
    httpx.get("http://127.0.0.1:@CLOSED@/")
except httpx.ConnectError:
    print("connect error")
except httpx.RequestError:
    print("request error")
"""
        ),
        "read timeout timed out\nconnect error\n",
    ),
    "async_clients": (
        asynchronous(
            """
async with httpx.AsyncClient(base_url=URL) as client:
    await gathered(client)
    try:
        await asyncio.wait_for(fetch(client, "/slow"), 0.2)
    except TimeoutError:
        print("cancelled")
    print(await fetch(client, "/hello"))
    try:
        await client.get("http://127.0.0.1:@CLOSED@/")
    except httpx.ConnectError:
        print("connect error")
""",
            FETCH + GATHERED,
        ),
        "hello abcdefg\ncancelled\nhello\nconnect error\n",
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
    requests.get("http://127.0.0.1:@CLOSED@/")
except requests.ConnectionError:
    print("connection error")
""",
            "import requests",
        ),
        "200 True hello yes OK\n1\n404 Client Error: Not Found for url: http://127.0.0.1:@PORT@/missing\n"
        + echoed("POST", "/echo", FORM, "u=v")
        + "\nconnection error\n",
    ),
}
URLLIB = sync(
    """
with urllib.request.urlopen(URL + "/hello") as r:
    print(r.status, r.read(), r.headers["X-Test"], r.geturl() == URL + "/hello")
try:
    urllib.request.urlopen(URL + "/missing")
except urllib.error.HTTPError as e:
    print(e.code, e)
print(urllib.request.urlopen(URL + "/redirect").read())
""",
    "import urllib.error\nimport urllib.request",
)


@pytest.mark.parametrize("name", CASES)
def test_the_client_prints_what_the_server_sent(name: str, port: int, tmp_path: Path) -> None:
    program, expected = CASES[name]
    assert run(program, port, tmp_path) == expected.replace("@PORT@", str(port))


def test_urlopen_prints_what_cpython_prints(port: int, tmp_path: Path) -> None:
    code = filled(URLLIB, port, free_port()) + GUARD
    want = run_cpython(code)
    assert want.returncode == 0
    assert run(URLLIB, port, tmp_path) == want.stdout
