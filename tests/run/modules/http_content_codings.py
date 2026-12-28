import subprocess

import httpx
import requests

SERVER = r"""
import gzip
import socket
import zlib

ANSWERS = {
    "/gzip": ("GZip", gzip.compress(b"hello", mtime=0)),
    "/old": ("x-gzip", gzip.compress(b"hello", mtime=0)),
    "/own": ("my-gzip-dictionary", gzip.compress(b"hello", mtime=0)),
    "/raw": ("no-deflate", zlib.compress(b"hello")),
    "/both": ("deflate , gzip", gzip.compress(zlib.compress(b"hello"), mtime=0)),
}
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for _ in range(2 * len(ANSWERS)):
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            coding, body = ANSWERS[f.readline().decode().split()[1]]
            while f.readline() not in (b"\r\n", b""):
                pass
            head = f"HTTP/1.1 200 OK\r\nContent-Encoding: {coding}\r\nContent-Length: {len(body)}\r\n"
            c.sendall(head.encode() + b"Connection: close\r\n\r\n" + body)
"""


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    base = f"http://127.0.0.1:{int(server.stdout.readline())}"
    for path in ("/gzip", "/old", "/own", "/raw", "/both"):
        by_httpx = httpx.get(base + path, timeout=5)
        by_requests = requests.get(base + path, timeout=5)
        print(path, by_httpx.content == b"hello", by_requests.content == b"hello")
    print(server.wait())


if __name__ == "__main__":
    main()
