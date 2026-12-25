from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serve(name: str) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.wfile.write(name.encode())

    ThreadingHTTPServer(("", 8080), Handler).serve_forever()


def points() -> int:
    @dataclass
    class Point:
        x: int

    return Point(3).x


def main() -> None:
    serve("a")
    print(points())


if __name__ == "__main__":
    main()
