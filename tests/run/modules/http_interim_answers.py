import subprocess
import urllib.error
import urllib.request

import httpx
import requests

SERVER = r"""
import socket

LAST = b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\nConnection: close\r\n\r\ndone"
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for _ in range(11):
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            status = f.readline().decode().split()[1][1:]
            while f.readline() not in (b"\r\n", b""):
                pass
            first = f"HTTP/1.1 {status} First\r\nLink: </a.css>\r\nContent-Length: 9\r\n\r\n"
            c.sendall(first.encode() + LAST)
"""


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    base = f"http://127.0.0.1:{int(server.stdout.readline())}"
    with requests.Session() as session:
        for path in ("/100", "/101", "/103", "/199"):
            r = session.get(base + path, timeout=5)
            print(path, r.status_code, r.reason, repr(r.text), r.headers.get("link"))
    for path in ("/100", "/103", "/199"):
        x = httpx.get(base + path, timeout=5)
        print(path, x.status_code, x.reason_phrase, repr(x.text), x.headers.get("link"))
    x = httpx.get(base + "/101", headers={"Connection": "upgrade", "Upgrade": "other"}, timeout=5)
    print("/101", x.status_code, x.reason_phrase, repr(x.text), x.headers.get("link"))
    for path in ("/100", "/101", "/103"):
        try:
            with urllib.request.urlopen(base + path, timeout=5) as u:
                print(path, u.status, u.read())
        except urllib.error.HTTPError as e:
            print(path, e.code, e.reason, e.read(), e.headers["link"])
    print(server.wait())


if __name__ == "__main__":
    main()
