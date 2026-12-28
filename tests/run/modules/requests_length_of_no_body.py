import subprocess

import requests

SERVER = r"""
import socket

with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for _ in range(12):
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            method, path, _ = f.readline().decode().split()
            found = method
            while (line := f.readline().decode()) not in ("\r\n", ""):
                if line.lower().startswith("content-length:"):
                    found += " " + line.strip()
            print(found, flush=True)
            head = f"HTTP/1.1 {path[1:]} X\r\nLocation: /200\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
            c.sendall(head.encode())
"""


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    base = f"http://127.0.0.1:{int(server.stdout.readline())}"
    for method in ("GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS", "REPORT"):
        print(requests.request(method, base + "/200", timeout=5).status_code)
    print(requests.delete(base + "/200", data=b"", timeout=5).status_code)
    print(requests.post(base + "/302", timeout=5).status_code)
    print(requests.put(base + "/301", timeout=5).status_code)
    print(server.stdout.read())
    print(server.wait())


if __name__ == "__main__":
    main()
