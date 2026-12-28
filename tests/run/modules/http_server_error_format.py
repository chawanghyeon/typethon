import socket
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any


class Handler(BaseHTTPRequestHandler):
    error_message_format = "[%(code)05d|%(code)i|%(code)x|%(code)5s] %(message)s\n"
    error_content_type = "text/plain"

    def do_GET(self) -> None:
        self.send_error(404, "no <such> page")

    def do_PUT(self) -> None:
        self.send_error(507)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: ANN401
        return None


def ask(server: HTTPServer, request: bytes) -> bytes:
    data = b""
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=5) as client:
        client.sendall(request)
        client.shutdown(socket.SHUT_WR)
        server.handle_request()
        while True:
            part = client.recv(65536)
            if part == b"":
                return data
            data += part


def main() -> None:
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        for method in ("GET", "PUT", "PATCH"):
            got = ask(server, f"{method} / HTTP/1.0\r\n\r\n".encode())
            print(got.split(b"\r\n")[0], got.partition(b"\r\n\r\n")[2])


if __name__ == "__main__":
    main()
