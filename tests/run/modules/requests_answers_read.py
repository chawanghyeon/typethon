import subprocess

import requests

SERVER = r"""
import socket

TEXT = '{"name": "caf\u00e9"}'
ANSWERS = [(200, TEXT.encode(name)) for name in ("utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "latin-1")]
ANSWERS += [(status, b"[]") for status in (404, 599, 600, 999)]
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for status, body in ANSWERS:
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            while f.readline() not in (b"\r\n", b""):
                pass
            head = f"HTTP/1.1 {status} Said\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
            c.sendall(head.encode() + body)
"""


def named(r: requests.Response) -> str:
    try:
        data: dict[str, str] = r.json()
    except requests.exceptions.JSONDecodeError:
        return "not JSON"
    return data["name"]


def judged(r: requests.Response) -> str:
    try:
        r.raise_for_status()
    except requests.HTTPError:
        return "raised"
    return "raised nothing"


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    url = f"http://127.0.0.1:{int(server.stdout.readline())}/"
    for _ in range(5):
        r = requests.get(url, timeout=5)
        print(r.encoding, named(r))
    r = requests.get(url, timeout=5)
    print(r.status_code)
    for _ in range(4):
        r = requests.get(url, timeout=5)
        print(r.status_code, r.ok, bool(r), judged(r))
    print(server.wait())


if __name__ == "__main__":
    main()
