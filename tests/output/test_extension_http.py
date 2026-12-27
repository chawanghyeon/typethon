from pathlib import Path

import requests
from support.native import both
from support.sanitized_module import sanitized_lines

MODULE = """import urllib.error
import urllib.request

import httpx
import requests
from requests.auth import HTTPDigestAuth

SESSION: requests.Session = requests.Session()
SIGNED: requests.Session = requests.Session()
CLIENT: httpx.Client = httpx.Client(timeout=5.0)


def sign() -> None:
    global SIGNED
    SIGNED.auth = HTTPDigestAuth("me", "secret")


def ask(kind: str, url: str) -> str:
    if kind == "client":
        return CLIENT.get(url).text
    if kind == "open":
        with urllib.request.urlopen(url, timeout=5.0) as answer:
            return answer.read().decode()
    if kind == "signed":
        return SIGNED.get(url, timeout=5.0).text
    return SESSION.get(url, timeout=5.0, verify=kind != "unchecked").text


def checked(kind: str, url: str) -> None:
    if kind == "requests":
        requests.post(url, data=b"sent", timeout=5.0).raise_for_status()
    if kind == "httpx":
        httpx.post(url, content=b"sent").raise_for_status()
    if kind == "urllib":
        urllib.request.urlopen(url, data=b"sent", timeout=5.0)


def handled(kind: str, url: str) -> None:
    try:
        checked(kind, url)
    except (requests.RequestException, httpx.HTTPError, urllib.error.URLError) as e:
        raise ValueError("handled") from e


def fails(kind: str, url: str) -> str:
    if kind == "scheme":
        return requests.get("nope").text
    if kind == "host":
        return requests.get("http://").text
    if kind == "adapter":
        return requests.get("ftp://x").text
    if kind == "loop":
        return requests.get(url + "/loop", timeout=5.0).text
    if kind == "looped":
        return httpx.get(url + "/loop", follow_redirects=True).text
    if kind == "protocol":
        return httpx.get("nope").text
    if kind == "json":
        return str(httpx.get(url + "/plain").json())
    return httpx.get(url + "/slow", timeout=0.01).text
"""
SERVER = """import http.server
import threading
import time

import mod


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def answer(self, status, body, *headers):
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/loop":
            return self.answer(302, b"", ("Location", "/loop"))
        if self.path == "/slow":
            time.sleep(0.2)
        if self.path == "/signed" and "authorization" not in self.headers:
            return self.answer(401, b"", ("WWW-Authenticate", 'Digest realm="r", nonce="n", qop="auth"'))
        return self.answer(200, self.path.encode())

    def do_POST(self):
        body = self.rfile.read(int(self.headers["content-length"]))
        kind = ("Content-Type", "text/plain; charset=latin-1")
        self.answer(500, body, ("Set-Cookie", "a=b; Path=/"), ("X-Two", "1"), ("X-Two", "2"), kind)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        pass


server = Server(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
port = str(server.server_port)
url = "http://127.0.0.1:" + port


def together(kind, path, count=8):
    got = []
    threads = [threading.Thread(target=lambda: got.append(mod.ask(kind, url + path))) for _ in range(count)]
    started = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return got, time.monotonic() - started
"""
FAILURES = """

def told(e):
    kind = type(e)
    print(kind.__module__, kind.__name__, str(e).replace(port, "PORT"), type(e.__cause__).__name__)


def answered(e):
    r = e.response
    print(type(r).__module__, r.status_code, r.text, dict(r.cookies), r.headers["x-two"], r.encoding, r.request.method)
    print(str(r.url).replace(port, "PORT"), str(r.request.url).replace(port, "PORT"), e.request is r.request)


for kind in ("requests", "httpx"):
    for call in (mod.checked, mod.handled):
        try:
            call(kind, url + "/refused")
        except Exception as e:
            told(e)
            answered(e.__cause__ or e)
for call in (mod.checked, mod.handled):
    try:
        call("urllib", url + "/refused")
    except Exception as e:
        told(e)
        cause = e.__cause__ or e
        print(cause.code, cause.reason, cause.headers.get_all("x-two"), cause.read(), cause.read())
for kind in ("scheme", "host", "adapter", "loop", "looped", "json"):
    try:
        print(mod.fails(kind, url))
    except Exception as e:
        print(type(e).__module__, type(e).__name__, str(e).replace(port, "PORT"))
for kind in ("protocol", "slow"):
    try:
        print(mod.fails(kind, url))
    except Exception as e:
        print(type(e).__module__, type(e).__name__, e)
"""
THREADS = """
for kind in ("session", "unchecked", "client", "open"):
    got, took = together(kind, "/slow")
    print(kind, set(got), len(got), took < 1.2)
mod.sign()
print(together("signed", "/signed")[0])
"""


def test_an_http_error_leaves_a_module_as_the_class_of_its_package(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, SERVER + FAILURES)
    assert got == want


def test_threads_send_requests_side_by_side(tmp_path: Path) -> None:
    got, want = both(tmp_path, MODULE, SERVER + THREADS)
    assert got == want
    assert "False" not in got


INSTALLED = f"import sys\nsys.path.append({str(Path(requests.__file__).parents[1])!r})\n"
ALONE = """
for kind in ("requests", "httpx"):
    try:
        mod.checked(kind, url + "/refused")
    except Exception as e:
        print(type(e).__module__, type(e).__mro__[-3].__name__, "500" in str(e), hasattr(e, "response"))
"""


def test_requests_of_a_module_are_memory_safe(tmp_path: Path) -> None:
    caller = INSTALLED + SERVER + FAILURES + THREADS.replace("took < 1.2", "took > 0")
    lines = sanitized_lines(MODULE, caller, tmp_path)
    assert lines[-1] == str(["/signed"] * 8)


def test_a_module_sends_requests_where_the_package_is_not_installed(tmp_path: Path) -> None:
    lines = sanitized_lines(MODULE, SERVER + ALONE, tmp_path)
    assert lines == ["mod Exception True False", "mod Exception True False"]
