import subprocess

import httpx
import requests

SERVER = r"""
import socket

with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for _ in range(26):
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            method, path, _ = f.readline().decode().split()
            given = {}
            while True:
                name, _, value = f.readline().decode().partition(":")
                if not value:
                    break
                given[name.lower()] = value.strip()
            body = f.read(int(given.get("content-length", "0")))
            print(method, path, given.get("content-type"), given.get("content-length"), body, flush=True)
            status = path[1:] if path != "/end" else "200"
            head = f"HTTP/1.1 {status} X\r\nLocation: /end\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
            c.sendall(head.encode())
"""
ASKED = (("PUT", "/301"), ("PATCH", "/301"), ("DELETE", "/301"), ("POST", "/302"), ("PUT", "/308"), ("GET", "/303"))


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    base = f"http://127.0.0.1:{int(server.stdout.readline())}"
    kind = {"Content-Type": "text/plain"}
    for method, path in ASKED:
        print(requests.request(method, base + path, data="sent", headers=kind, timeout=5).status_code)
    print(requests.get(base + "/302", headers=kind, timeout=5).status_code)
    for method, path in ASKED:
        r = httpx.request(method, base + path, content=b"sent", headers=kind, follow_redirects=True, timeout=5)
        print(r.status_code)
    print(server.stdout.read())
    print(server.wait())


if __name__ == "__main__":
    main()
