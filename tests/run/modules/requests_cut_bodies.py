import subprocess

import requests

SERVER = r"""
import socket

HEAD = b"HTTP/1.1 200 OK\r\nConnection: close\r\n"
ANSWERS = {
    b"/short": HEAD + b"Content-Length: 10\r\n\r\nabc",
    b"/cut": HEAD + b"Transfer-Encoding: chunked\r\n\r\n3\r\nabc\r\n5\r\nde",
    b"/bad": HEAD + b"Transfer-Encoding: chunked\r\n\r\nzz\r\nabc\r\n0\r\n\r\n",
    b"/slow": HEAD + b"Content-Length: 10\r\n\r\nabc",
    b"/silent": b"",
    b"/gone": b"",
}
with socket.create_server(("127.0.0.1", 0)) as s:
    s.settimeout(5)
    print(s.getsockname()[1], flush=True)
    for _ in ANSWERS:
        c, _ = s.accept()
        with c, c.makefile("rb") as f:
            path = f.readline().split()[1]
            while f.readline() not in (b"\r\n", b""):
                pass
            c.sendall(ANSWERS[path])
            if path in (b"/slow", b"/silent"):
                f.read()
"""


def main() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    port = server.stdout.readline().strip()
    for path in ("/short", "/cut", "/bad", "/slow", "/silent", "/gone"):
        try:
            r = requests.get(f"http://127.0.0.1:{port}{path}", timeout=0.5)
            print(r.status_code, r.text)
        except requests.exceptions.ChunkedEncodingError:
            print(path, "ChunkedEncodingError")
        except requests.exceptions.ReadTimeout as e:
            print(path, "ReadTimeout", str(e).replace(port, "PORT"))
        except requests.ConnectionError as e:
            print(path, "ConnectionError", "timed out" in str(e))
    print(server.wait())


if __name__ == "__main__":
    main()
