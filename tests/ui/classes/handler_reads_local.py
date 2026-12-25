from http.server import BaseHTTPRequestHandler, HTTPServer


def serve(greeting: str, port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(greeting.encode())

    HTTPServer(("127.0.0.1", port), Handler).handle_request()


if __name__ == "__main__":
    serve("hi", 0)
