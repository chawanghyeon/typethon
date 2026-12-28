import http.server
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(204)
        self.end_headers()


class Closed(HTTPServer):
    def verify_request(self, request: object, client_address: tuple[str, int]) -> bool:
        return False


class Named(http.server.HTTPServer):
    name = "mine"


def main() -> None:
    with Closed(("127.0.0.1", 0), Handler) as server:
        server.handle_request()
    HTTPServer(("127.0.0.1", 0), Handler).server_close()


if __name__ == "__main__":
    main()
