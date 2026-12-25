import http.server
import json
import sys
from typing import Any
from urllib.parse import parse_qs, urlparse

NOTES: dict[str, Any] = {}


class Api(http.server.BaseHTTPRequestHandler):
    store: dict[str, Any] = {}
    hits = 0

    def answer(self, data: Any, status: int = 200, extra: dict[str, str] | None = None) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        Api.hits += 1
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/items":
            self.answer({"items": self.store, "limit": query.get("limit", ["10"])[0], "hits": Api.hits})
        elif parsed.path == "/headers":
            self.answer({k: v for k, v in self.headers.items() if k.startswith("X-")}, extra={"X-A": "1"})
        elif parsed.path == "/crash":
            raise ValueError("broken")
        elif "X-Two" in self.headers:
            self.answer(dict(self.headers.items())["X-Two"])
        elif parsed.path == "/who":
            self.answer([self.command, self.request_version, self.client_address[0], self.headers.get_content_type()])
        else:
            self.send_error(404)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or "0")
        try:
            data = json.loads(self.rfile.read(length))
        except json.JSONDecodeError as exc:
            self.answer({"error": str(exc)}, 400)
            return
        name: str = data["id"]
        self.store[name] = data
        self.answer(self.store[name], status=201)

    def do_DELETE(self) -> None:
        self.store.pop(self.path.rsplit("/", 1)[-1], None)
        self.send_response(204)
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        print(">", format % args, flush=True)


def run(port: int) -> None:
    httpd = http.server.HTTPServer(("", port), Api)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    httpd.server_close()
    print("> bye", Api.hits, flush=True)


if __name__ == "__main__":
    run(int(sys.argv[1]))
