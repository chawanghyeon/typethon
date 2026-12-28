import socket
from abc import ABC, abstractmethod
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any


class Answers(ABC):
    @abstractmethod
    def reply(self, text: str) -> None: ...

    def do_GET(self) -> None:
        self.reply("get of the mixin")

    def do_PUT(self) -> None:
        self.reply("put of the mixin")


class Both(Answers):
    def do_DELETE(self) -> None:
        self.reply("delete of the second mixin")


class Handler(Both, BaseHTTPRequestHandler):
    def reply(self, text: str) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(text.encode())

    def do_POST(self) -> None:
        self.reply("post of the handler")

    def do_PUT(self) -> None:
        self.reply("put of the handler")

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
        for method in ("GET", "PUT", "DELETE", "POST", "PATCH"):
            got = ask(server, f"{method} / HTTP/1.0\r\n\r\n".encode())
            print(method, got.split(b"\r\n")[0], got.partition(b"\r\n\r\n")[2][:26])


if __name__ == "__main__":
    main()
