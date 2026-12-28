import subprocess

import requests

SERVER = r"""
import socket

KINDS = ("text/plain; charset=latin-1", "text/plain", "application/json", "image/png")
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for kind in KINDS:
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            while f.readline() not in (b"\r\n", b""):
                pass
            head = f"HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\nContent-Length: 2\r\nConnection: close\r\n\r\n"
            c.sendall(head.encode() + b"\xc3\xa9")
"""


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    url = f"http://127.0.0.1:{int(server.stdout.readline())}/"
    for _ in range(3):
        r = requests.get(url, timeout=5)
        print(r.encoding, len(r.text))
        r.encoding = "utf-8"
        print(r.encoding, len(r.text))
        r.encoding = None
        print(r.encoding)
    r = requests.get(url, timeout=5)
    print(r.encoding, len(r.content))
    r.encoding = r.encoding or "latin-1"
    print(r.encoding, len(r.text))
    print(server.wait())


if __name__ == "__main__":
    main()
