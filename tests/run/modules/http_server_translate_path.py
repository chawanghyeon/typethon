import socket
from http.server import HTTPServer, SimpleHTTPRequestHandler
from typing import Any, Self

from typethon import inout


class Handler(SimpleHTTPRequestHandler):
    def do_LIST(self: inout[Self]) -> None:
        for folder in ("", "/", "site", "site/"):
            self.directory = folder
            print(repr(folder), repr(self.translate_path(self.path)))
        self.send_response(204)
        self.end_headers()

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
        for path in ("/", "/a.txt", "/sub/b.txt?x=1", "/sub/", "/../c"):
            print(path, ask(server, f"LIST {path} HTTP/1.0\r\n\r\n".encode()).split(b"\r\n")[0])


if __name__ == "__main__":
    main()
