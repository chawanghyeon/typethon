import subprocess

import requests

SERVER = r"""
import socket

with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for i in range(3):
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            while f.readline() not in (b"\r\n", b""):
                pass
            head = f"HTTP/1.1 302 Found\r\nLocation: /{i}\r\nContent-Length: 5\r\n"
            c.sendall(f"{head}Connection: close\r\n\r\nmoved".encode())
"""


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    port = server.stdout.readline().strip()
    with requests.Session() as session:
        session.max_redirects = 2
        try:
            session.get(f"http://127.0.0.1:{port}/start", timeout=5)
        except requests.TooManyRedirects as e:
            print(e)
            last = e.response
            if last is not None:
                print(last.status_code, last.headers["location"], last.text, last.url.replace(port, "PORT"))
    print(server.wait())


if __name__ == "__main__":
    main()
