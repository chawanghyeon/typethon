import subprocess

import httpx
import requests

PLACES = {
    "/a/1": "b//c",
    "/a/2": "b//c/../d",
    "/a/3": "../../../x",
    "/a//4": "?q=1",
    "/a//5": "c/",
    "/a/6": "/b//c/../d",
    "/a/8": "b//",
    "/a/9": "login?next=http://example.com/x",
}
SERVER = r"""
import json
import socket
import sys

places = json.loads(sys.argv[1])
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for _ in range(4 * len(places)):
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            path = f.readline().decode().split()[1]
            while f.readline() not in (b"\r\n", b""):
                pass
            place = places.get(path, "")
            line = f"302 X\r\nLocation: {place}" if place else "200 X"
            head = f"{line}\r\nContent-Length: {0 if place else len(path)}"
            c.sendall(f"HTTP/1.1 {head}\r\nConnection: close\r\n\r\n{'' if place else path}".encode())
"""


def main() -> None:
    given = "{" + ", ".join(f'"{path}": "{place}"' for path, place in PLACES.items()) + "}"
    server = subprocess.Popen(["python3", "-c", SERVER, given], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    base = f"http://127.0.0.1:{int(server.stdout.readline())}"
    for path, place in PLACES.items():
        print(place, requests.get(base + path, timeout=5).text)
        print(place, httpx.get(base + path, follow_redirects=True, timeout=5).text)
    print(server.wait())


if __name__ == "__main__":
    main()
