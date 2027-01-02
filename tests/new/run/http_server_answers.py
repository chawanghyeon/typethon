import json
import socket
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Self

from typethon import inout

HITS: list[str] = []


class Api(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    error_message_format = "%(code)d %(message)s: %(explain)s"

    def answer(self: inout[Self], text: str, status: int = 200) -> None:
        body = text.encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self: inout[Self]) -> None:
        global HITS
        HITS.append(self.path)
        if self.path == "/crash":
            raise ValueError("broken")
        self.answer(f"{self.command} {self.path} {len(HITS)} {self.headers.get('X-A', '-')}")

    def do_POST(self: inout[Self]) -> None:
        size = int(self.headers.get("Content-Length", "0"))
        try:
            data: dict[str, int] = json.loads(self.rfile.read(size))
        except json.JSONDecodeError as error:
            self.answer(str(error), 400)
            return
        self.answer(json.dumps({key: value * 2 for key, value in data.items()}), 201)

    def version_string(self) -> str:
        return "api"

    def date_time_string(self, timestamp: float | None = None) -> str:
        return "now"

    def log_message(self, format: str, *args: Any) -> None:
        print(">", format % args)


def asked(server: HTTPServer, *parts: str) -> None:
    client = socket.create_connection(("127.0.0.1", server.server_port))
    client.sendall("\r\n".join([*parts[:-1], "", parts[-1]]).encode())
    client.shutdown(socket.SHUT_WR)
    server.handle_request()
    got: list[bytes] = []
    while part := client.recv(65536):
        got.append(part)
    client.close()
    print(b"".join(got).decode())


def main() -> None:
    with HTTPServer(("127.0.0.1", 0), Api) as server:
        print(server.server_address[0], server.server_port > 0)
        asked(server, "GET /a HTTP/1.1", "X-A: 1", "")
        asked(server, "GET /a HTTP/1.0", "")
        asked(server, "GET /b HTTP/1.1", "", "GET /c HTTP/1.1\r\n\r\n")
        asked(server, "POST /b HTTP/1.1", "Content-Length: 8", '{"a": 4}')
        asked(server, "POST /b HTTP/1.1", "Content-Length: 4", "{1:2")
        asked(server, "PUT /<b> HTTP/1.1", "")
        asked(server, "GET //double", "")
        asked(server, "GET /b HTTP/1.1", *["X: 1"] * 120, "")
        asked(server, "GET /crash HTTP/1.1", "")
        asked(server, "GET /after HTTP/1.1", "Connection: close", "")
    print(server.fileno())


if __name__ == "__main__":
    main()
