import socket
import subprocess
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.request import urlopen

SERVER = """
import socket

with socket.create_server(("127.0.0.1", 0)) as s:
    print(s.getsockname()[1], flush=True)
    c, _ = s.accept()
    with c:
        c.recv(65536)
        c.sendall(b"HTTP/1.1 200 OK\\r\\nContent-Length: 3\\r\\n\\r\\nabc")
"""


def asked(head: bytes, body: bytes, size: int | None, method: str = "GET") -> None:
    with socket.create_server(("127.0.0.1", 0)) as server:
        conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
        conn.request(method, "/")
        peer, _ = server.accept()
        with peer:
            peer.recv(65536)
            peer.sendall(b"HTTP/1.1 200 OK\r\n" + head + b"\r\n\r\n" + body)
        response = conn.getresponse()
        try:
            print(size, response.read(size))
        except HTTPException as e:
            print(size, type(e).__name__, e)
        except ValueError as e:
            print(size, e)
        conn.close()


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        size = int(self.headers.get("Content-Length", "0"))
        try:
            print(size, self.rfile.read(size))
        except ValueError as e:
            print(size, e)
        self.send_response(204)
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        return None


def in_a_server() -> None:
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        for size in (b"3", b"-1", b"-5"):
            with socket.create_connection(("127.0.0.1", server.server_port), timeout=5) as client:
                client.sendall(b"POST / HTTP/1.0\r\nContent-Length: " + size + b"\r\n\r\nabcdef")
                client.shutdown(socket.SHUT_WR)
                server.handle_request()
                print(client.recv(12))


def with_urllib() -> None:
    server = subprocess.Popen(["python3", "-c", SERVER], stdout=subprocess.PIPE, text=True)
    assert server.stdout is not None
    with urlopen(f"http://127.0.0.1:{int(server.stdout.readline())}/", timeout=5) as page:
        try:
            print(page.read(-5))
        except ValueError as e:
            print(e)
        print(page.read(-1), page.read(-5))
    server.wait()


def main() -> None:
    chunks = b"3\r\nabc\r\n2\r\nde\r\n0\r\n\r\n"
    sizes: list[int | None] = [None, 2, -1, -5]
    for size in sizes:
        asked(b"Content-Length: 3", b"abc", size)
        asked(b"Content-Length: 10", b"abc", size)
        asked(b"Transfer-Encoding: chunked", chunks, size)
        asked(b"X-Length: none", b"abc", size)
        asked(b"Content-Length: 3", b"", size, "HEAD")
    with_urllib()
    in_a_server()


if __name__ == "__main__":
    main()
