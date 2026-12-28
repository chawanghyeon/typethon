import subprocess
import urllib.request

import httpx
import requests

SERVER = r"""
import socket

LONG = b"X-Long: one\r\n two\r\n\t  three\r\nContent-Length: 2\r\nX-Last:\r\n last\r\n"
HEAD = b"HTTP/1.1 200 OK\r\n" + LONG + b"Connection: close\r\n\r\nok"
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for _ in range(3):
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            while f.readline() not in (b"\r\n", b""):
                pass
            c.sendall(HEAD)
"""


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    url = f"http://127.0.0.1:{int(server.stdout.readline())}/"
    r = requests.get(url, timeout=5)
    print(r.status_code, r.text, repr(r.headers["x-long"]), r.headers["x-last"].split())
    x = httpx.get(url, timeout=5)
    print(x.status_code, x.text, repr(x.headers["x-long"]), repr(x.headers["x-last"]))
    with urllib.request.urlopen(url, timeout=5) as u:
        print(u.status, u.read(), repr(u.headers["x-long"]))
    print(server.wait())


if __name__ == "__main__":
    main()
