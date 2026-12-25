from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Hello(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()


def main() -> None:
    ThreadingHTTPServer(("127.0.0.1", 0), Hello).server_close()


if __name__ == "__main__":
    main()
