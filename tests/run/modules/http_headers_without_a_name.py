import socket
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

ODD = (b"X-Plain: 0", b": nameless\r\n more", b"From someone", b"From : x\r\n\ty", b"no colon")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        print(self.headers.items())

    def log_message(self, format: str, *args: Any) -> None:
        return None


def asked(server: socket.socket, odd: bytes) -> None:
    conn = HTTPConnection("127.0.0.1", server.getsockname()[1], timeout=5)
    conn.request("GET", "/")
    peer, _ = server.accept()
    with peer:
        peer.recv(65536)
        rest = b"\r\nX-After: 2\r\nContent-Length: 2\r\n\r\nhello"
        peer.sendall(b"HTTP/1.1 200 OK\r\nX-Before: 1\r\n" + odd + rest)
    response = conn.getresponse()
    print(odd, response.getheaders(), response.read())
    conn.close()


def served(server: HTTPServer, odd: bytes) -> None:
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=5) as client:
        client.sendall(b"GET / HTTP/1.0\r\n" + odd + b"\r\nX-After: 2\r\n\r\n")
        server.handle_request()


def main() -> None:
    with socket.create_server(("127.0.0.1", 0)) as listener:
        for odd in ODD:
            asked(listener, odd)
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        for odd in ODD:
            served(server, odd)


if __name__ == "__main__":
    main()
