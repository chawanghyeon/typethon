from http.server import BaseHTTPRequestHandler, HTTPServer


class SocketReader:
    def __init__(self, name: str) -> None:
        self.name: str = name


def patience(sock) -> str:
    sock.settimeout(3.0)
    return "3 s"


def agent(headers) -> str:
    return headers.get("User-Agent", "")


def title(reader) -> str:
    return reader.name


class Page(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        text = f"{patience(self.connection)} {agent(self.headers)} {title(SocketReader('x'))}".encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(text)))
        self.end_headers()
        self.wfile.write(text)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 8011), Page).serve_forever()
