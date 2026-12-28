import http.client
import subprocess
import urllib.request

SERVER = r"""
import socket

ANSWERS = {
    b"/short": b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\nConnection: close\r\n\r\nabc",
    b"/cut": b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n5\r\nde",
    b"/bad": b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nzz\r\nabc\r\n0\r\n\r\n",
    b"/garbage": b"hello there\r\n\r\n",
    b"/gone": b"",
}
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for _ in ANSWERS:
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            path = f.readline().split()[1]
            while f.readline() not in (b"\r\n", b""):
                pass
            c.sendall(ANSWERS[path])
"""


def fetch(url: str) -> str:
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return str(r.read())
    except http.client.IncompleteRead as e:
        return f"IncompleteRead {e.partial[:3]!r} {e.expected}"
    except http.client.BadStatusLine:
        return "BadStatusLine"
    except OSError as e:
        return f"OSError {e}"


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    base = f"http://127.0.0.1:{int(server.stdout.readline())}"
    for path in ("/short", "/cut", "/bad", "/garbage"):
        print(path, fetch(base + path))
    try:
        urllib.request.urlopen(base + "/gone", timeout=5).close()
    except http.client.HTTPException as e:
        print("HTTPException", e)
    print(server.wait())


if __name__ == "__main__":
    main()
