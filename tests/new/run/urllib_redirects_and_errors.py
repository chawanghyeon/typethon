import subprocess
import urllib.error
import urllib.parse
import urllib.request
from urllib.request import Request, build_opener, urlopen

SERVER = """
import socket

with socket.create_server(("127.0.0.1", 0)) as s:
    print(s.getsockname()[1], flush=True)
    while True:
        c, _ = s.accept()
        with c:
            data = b""
            while b"\\r\\n\\r\\n" not in data:
                data += c.recv(65536)
            head, _, body = data.partition(b"\\r\\n\\r\\n")
            lines = head.decode().split("\\r\\n")
            long = sum(int(l[15:]) for l in lines if l.lower().startswith("content-length:"))
            while len(body) < long:
                body += c.recv(65536)
            method, path, _ = lines[0].split()
            if path == "/end":
                break
            kept = sorted(l for l in lines[1:] if not l.startswith(("Host", "User-Agent")))
            said, more, text = "200 OK", "", f"{method} {path} {kept} {body}"
            if path.startswith("/move/"):
                said, more = path[6:] + " Moved", "Location: /new?a=b c\\r\\n"
            elif path == "/loop":
                said, more = "302 Found", "Location: /loop\\r\\n"
            elif path == "/file":
                said, more = "302 Found", "Location: file:///etc/passwd\\r\\n"
            elif path == "/gone":
                said, more, text = "404 Not Found", "X-Why: gone\\r\\n", "no such page"
            out = text.encode()
            c.sendall(f"HTTP/1.1 {said}\\r\\n{more}Content-Length: {len(out)}\\r\\n\\r\\n".encode() + out)
"""


def show(base: str, path: str, data: bytes | None = None) -> None:
    try:
        with urlopen(base + path, data, timeout=5) as answer:
            print(answer.status, answer.reason, answer.url.removeprefix(base), answer.read().decode())
            print(answer.getheader("X-None", "-"), answer.headers["content-length"] is not None)
    except urllib.error.HTTPError as error:
        print(error, error.code, repr(error.read()[:12]), error.headers.get("X-Why"))
        print(error.reason)
    except urllib.error.URLError as error:
        print("URLError", error.reason)


def refused(url: str) -> None:
    try:
        urlopen(url)
    except urllib.error.URLError as error:
        print(type(error.reason).__name__, isinstance(error, OSError))
    except ValueError as error:
        print(error)


def asked(base: str) -> None:
    request = Request(base + "/echo#part", headers={"X-one": "1", "aCCEPT": "text/*"}, method="PUT")
    request.add_header("Content-Type", "application/json")
    request.data = b'{"a": 1}'
    print(request.get_method(), request.type, request.selector, request.fragment, request.header_items())
    with urlopen(request) as answer:
        print(answer.read().decode())
    opener = build_opener()
    opener.addheaders = [("X-Mine", "yes")]
    with opener.open(base + "/echo") as answer:
        print(answer.read().decode())


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    base = f"http://127.0.0.1:{int(server.stdout.readline())}"
    show(base, "/plain?a=1#part")
    show(base, "/form", urllib.parse.urlencode({"a": "b c"}).encode())
    for path in ("/move/301", "/move/302", "/move/307", "/move/308", "/loop", "/file", "/gone"):
        show(base, path)
    show(base, "/move/303", b"x=1")
    show(base, "/move/307", b"x=1")
    asked(base)
    for url in ("http://127.0.0.1:1/", "plain", "nothing:x", "http://"):
        refused(url)
    try:
        urlopen(base + "/end")
    except ConnectionError as error:
        print(type(error).__name__)
    server.wait()


if __name__ == "__main__":
    main()
