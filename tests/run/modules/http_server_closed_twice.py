import os
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer


def main() -> None:
    server = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    print(server.fileno() >= 0)
    server.server_close()
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "a.txt")
        with open(path, "w") as f:
            f.write("kept")
            server.server_close()
        with open(path) as f:
            print(f.read(), server.fileno())
    try:
        server.handle_request()
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
