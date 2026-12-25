import json
import select
import shutil
import socket
import ssl
import subprocess
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from support.native import same_as_cpython

HOST = "127.0.0.1"
OPENED = {"requests": "Session", "httpx": "Client"}
SUPPORT = Path(__file__).parents[1] / "support"


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        return None

    def reply(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def answer(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        seen = f"{self.headers['Host']} {self.headers['Proxy-Authorization']}"
        self.reply(200, f"{self.command} {self.path} {seen} {body.decode()}".encode())

    def do_GET(self) -> None:
        self.answer()

    def do_POST(self) -> None:
        self.answer()

    def do_CONNECT(self) -> None:
        if self.headers["Proxy-Authorization"] is None:
            self.reply(407, b"")
            return
        with socket.create_connection((HOST, int(self.path.rpartition(":")[2]))) as far:
            self.send_response(200)
            self.end_headers()
            ends = {far: self.connection, self.connection: far}
            while all(passed_on(end, ends[end]) for end in select.select([*ends], [], [])[0]):
                pass
        self.close_connection = True


class Echo(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return None

    def do_POST(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.wfile.write(json.dumps({"type": self.headers["Content-Type"], "body": body}).encode())

    def do_PUT(self) -> None:
        self.do_POST()


def passed_on(end: socket.socket, other: socket.socket) -> bool:
    data = end.recv(65536)
    if data:
        other.sendall(data)
    return bool(data)


def serving(handler: type[BaseHTTPRequestHandler], keys: Path | None = None) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((HOST, 0), handler)
    if keys is not None:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(keys)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def ports(tmp_path: Path) -> Iterator[list[str]]:
    openssl = shutil.which("openssl")
    if openssl is None:
        pytest.skip("openssl makes the certificate of the server behind the proxy")
    keys = tmp_path / "keys.pem"
    made = [openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost", "-days", "2"]
    subprocess.run([*made, "-keyout", str(keys), "-out", str(tmp_path / "cert.pem")], check=True, capture_output=True)
    keys.write_bytes(keys.read_bytes() + (tmp_path / "cert.pem").read_bytes())
    servers = [serving(Proxy), serving(Proxy, keys)]
    yield [str(server.server_address[1]) for server in servers]
    for server in servers:
        server.shutdown()
        server.server_close()


def test_a_client_reaches_a_server_through_a_proxy(ports: list[str], tmp_path: Path) -> None:
    same_as_cpython((SUPPORT / "http_proxies.py").read_text(), ports, tmp_path)


@pytest.mark.parametrize("library", ["requests", "httpx"])
def test_each_form_of_files_sends_what_the_library_sends(library: str, tmp_path: Path) -> None:
    sent = tmp_path / "sent.txt"
    sent.write_text("one\ntwo\n")
    server = serving(Echo)
    program = (SUPPORT / "http_uploads.py").read_text().replace("requests", library).replace("Session", OPENED[library])
    same_as_cpython(program, [f"http://{HOST}:{server.server_address[1]}", str(sent)], tmp_path)
    server.shutdown()
    server.server_close()
