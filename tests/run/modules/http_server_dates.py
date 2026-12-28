import os
import socket
import tempfile
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from typing import Any

SINCE = (
    "Tue, 14 Nov 2023 22:13:20 GMT",
    "Tue, 14 Nov 2023 22:13:19 GMT",
    "Wed Oct 21 07:28:00 2037",
    "21 oct 37 07:28 GMT",
    "Wednesday, 21-Oct-37 07:28:00 GMT",
    "Wed, 21 Oct 2037 07:28:00 -0000",
    "Wed, 21 Oct 2037 07:28:00 +0900",
    "Wed, 31 Feb 2037 07:28:00 GMT",
    "Wed, 21 Oct 2037 25:28:00 GMT",
    "21 Oct 99999999999999999999 07:28:00 GMT",
    "tomorrow",
)


class Handler(SimpleHTTPRequestHandler):
    def do_DATES(self) -> None:
        for moment in (0.5, -1.5, -0.25, 1.9999999, 86399.99999999):
            print(moment, self.date_time_string(moment))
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
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "kept.txt")
        with open(path, "w") as f:
            f.write("kept")
        os.utime(path, (1700000000.0, 1700000000.0))
        with HTTPServer(("127.0.0.1", 0), partial(Handler, directory=folder)) as server:
            print(ask(server, b"DATES / HTTP/1.0\r\n\r\n").split(b"\r\n")[0])
            for date in SINCE:
                got = ask(server, f"GET /kept.txt HTTP/1.0\r\nIf-Modified-Since: {date}\r\n\r\n".encode())
                print(date, got.split(b"\r\n")[0])


if __name__ == "__main__":
    main()
