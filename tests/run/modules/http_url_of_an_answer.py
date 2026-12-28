import subprocess

import httpx
import requests

SERVER = r"""
import socket

PLACES = {"/go": "/end", "/part": "end#new", "/away": "http://localhost:PORT/end"}
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    port = s.getsockname()[1]
    print(port, flush=True)
    while True:
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            path = f.readline().decode().split()[1]
            while f.readline() not in (b"\r\n", b""):
                pass
            if path == "/slow":
                f.read()
                continue
            place = PLACES.get(path, "").replace("PORT", str(port))
            head = f"302 X\r\nLocation: {place}" if place else "404 X" if path == "/missing" else "200 X"
            c.sendall(f"HTTP/1.1 {head}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
"""
ASKED = ("/page?q=1#top", "/go#top", "/part#top", "/away#a%20b", "/missing#top")


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    port = server.stdout.readline().strip()
    base = f"http://ann:p%40w@127.0.0.1:{port}"
    for asked in ASKED:
        r = requests.get(base + asked, timeout=5)
        print([past.url.replace(port, "PORT") for past in r.history], r.url.replace(port, "PORT"))
        try:
            r.raise_for_status()
        except requests.HTTPError as e:
            print(str(e).replace(port, "PORT"))
    for asked in ASKED:
        print(str(httpx.get(base + asked, follow_redirects=True, timeout=5).url).replace(port, "PORT"))
    print(requests.get(f"http://127.0.0.1:{port}/", timeout=5).url.replace(port, "PORT"))
    try:
        requests.get(base + "/slow#top", timeout=0.2)
    except requests.ReadTimeout as e:
        print(str(e).replace(port, "PORT"))
    server.kill()
    server.wait()


if __name__ == "__main__":
    main()
