import subprocess
import urllib.request

import httpx
import requests

SERVER = r"""
import socket

HEADS = (
    b"HTTP/1.0 200 OK\nContent-Type: text/plain\nX-Old: yes\n\n",
    b"HTTP/1.1 200 OK\r\nX-Old: mixed\nContent-Length: 6\r\n\nhello\nleft",
    b"HTTP/1.1 200\nX-Old: \n\r\n",
)
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for head in HEADS:
        for _ in range(3):
            c, _ = s.accept()
            with c, c.makefile("rb") as f:
                while f.readline() not in (b"\r\n", b""):
                    pass
                for part in (head, b"" if b"left" in head else b"hello\n"):
                    c.sendall(part)
"""


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    url = f"http://127.0.0.1:{int(server.stdout.readline())}/"
    for _ in range(3):
        r = requests.get(url, timeout=5)
        print(r.status_code, repr(r.reason), repr(r.headers["x-old"]), repr(r.text))
        x = httpx.get(url, timeout=5)
        print(x.status_code, repr(x.reason_phrase), repr(x.headers["x-old"]), repr(x.text))
        with urllib.request.urlopen(url, timeout=5) as u:
            print(u.status, repr(u.reason), repr(u.headers["x-old"]), u.read())
    print(server.wait())


if __name__ == "__main__":
    main()
