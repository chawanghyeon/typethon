import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_text(json.dumps({"a": 1}))

    def send_text(self, text):
        body = text.encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)


def main():
    if json.dumps([]) == "{}":
        ThreadingHTTPServer(("", 8000), Handler).serve_forever()
    print("done")


if __name__ == "__main__":
    main()
