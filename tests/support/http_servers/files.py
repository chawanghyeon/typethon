import sys
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from typing import Any, Self

from typethon import inout


class Files(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 3.0

    def __init__(self, *args: Any, note: str = "x", **kwargs: Any) -> None:
        self.note: str = note
        super().__init__(*args, directory=sys.argv[2], **kwargs)

    def end_headers(self) -> None:
        self.send_header("X-Note", self.note)
        super().end_headers()

    def do_POST(self: inout[Self]) -> None:
        length = int(self.headers["Content-Length"] or 0)
        text = self.rfile.read(length).decode("utf-8")
        self.send_response(200)
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text[::-1].encode("utf-8"))
        if text == "bye":
            self.close_connection = True

    do_PUT = do_POST

    def log_message(self, format: str, *args: Any) -> None:
        print("> %s [%s]" % (self.address_string(), format % args), flush=True)


def main() -> None:
    with HTTPServer(("127.0.0.1", int(sys.argv[1])), partial(Files, note="yes")) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("> stopped", server.server_address[0], flush=True)


if __name__ == "__main__":
    main()
