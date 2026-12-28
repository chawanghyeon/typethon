import contextlib
import os
import ssl
import subprocess
import threading
from collections.abc import Generator, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which

import pytest
from support.native import build_program, run_binary, run_script

BODY = b"hello"
MAKE = "req -x509 -newkey rsa:2048 -nodes -days 30 -subj /CN=localhost -addext subjectAltName=DNS:localhost"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(len(BODY)))
        self.end_headers()
        self.wfile.write(BODY)

    def log_message(self, format: str, *args: object) -> None:
        pass


class Server(ThreadingHTTPServer):
    def handle_error(self, request: object, client_address: object) -> None:
        pass


SUPPORT = Path(__file__).parents[1] / "support"


@pytest.fixture
def secure_context(tmp_path: Path) -> ssl.SSLContext:
    if which("openssl") is None:
        pytest.skip("needs openssl to make a certificate")
    key, cert = tmp_path / "key.pem", tmp_path / "cert.pem"
    subprocess.run(["openssl", *MAKE.split(), "-keyout", key, "-out", cert], check=True, capture_output=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    return context


@contextlib.contextmanager
def serving(context: ssl.SSLContext, handler: type[Handler]) -> Generator[int]:
    with Server(("127.0.0.1", 0), handler) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server.server_port
        server.shutdown()


@pytest.fixture
def secure_port(secure_context: ssl.SSLContext) -> Iterator[int]:
    with serving(secure_context, Handler) as port:
        yield port


def test_a_certificate_nobody_signed_is_refused_as_cpython_refuses_it(secure_port: int, tmp_path: Path) -> None:
    program = (SUPPORT / "tls_clients.py").read_text()
    done, real = run_binary(build_program(program, tmp_path), str(secure_port)), run_script(program, str(secure_port))
    assert done.stdout.count("refused True") == 2
    assert (done.returncode, done.stdout, done.stderr) == (0, real.stdout, "")


SPOILED = """
import http.client
import ssl
import sys


def main() -> None:
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    for _ in range(2):
        c = http.client.HTTPSConnection("localhost", int(sys.argv[1]), timeout=5, context=context)
        c.request("GET", "/")
        try:
            print(c.getresponse().read())
        except ssl.SSLError as e:
            print(type(e).__name__, str(e).startswith("[SSL"), "(_ssl.c:" in str(e))


if __name__ == "__main__":
    main()
"""


class Spoiled(Handler):
    asked = 0

    def do_GET(self) -> None:
        self.wfile.write(b"HTTP/1.1 200 OK\r\nConnection: close\r\n\r\npart")
        Spoiled.asked += 1
        if Spoiled.asked % 2:
            os.write(self.connection.fileno(), b"\x17\x03\x03\x00\x20" + b"x" * 32)
        self.close_connection = True


def test_a_damaged_record_is_an_error_and_a_cut_an_end(secure_context: ssl.SSLContext, tmp_path: Path) -> None:
    with serving(secure_context, Spoiled) as port:
        done, real = run_binary(build_program(SPOILED, tmp_path), str(port)), run_script(SPOILED, str(port))
    assert real.stdout.splitlines()[1] == "b'part'"
    assert (done.returncode, done.stdout, done.stderr) == (0, real.stdout, "")


HUNG_UP = """
import socket
import ssl


def main() -> None:
    context = ssl.create_default_context()
    with socket.create_server(("127.0.0.1", 0)) as server:
        client = socket.create_connection(server.getsockname(), timeout=5)
        peer, _ = server.accept()
        with peer:
            peer.shutdown(socket.SHUT_WR)
            try:
                context.wrap_socket(client, server_hostname="localhost")
            except ssl.SSLError as e:
                print(isinstance(e, ssl.SSLCertVerificationError), str(e).split(" (_ssl.c")[0])


if __name__ == "__main__":
    main()
"""


def test_a_peer_that_hangs_up_in_the_handshake_has_the_text_of_cpython(tmp_path: Path) -> None:
    done, real = run_binary(build_program(HUNG_UP, tmp_path)), run_script(HUNG_UP)
    assert "EOF occurred in violation of protocol" in real.stdout
    assert (done.returncode, done.stdout, done.stderr) == (0, real.stdout, "")


def test_requests_trusts_the_certificates_that_the_environment_names(
    secure_port: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program = (SUPPORT / "ca_clients.py").read_text()
    built = build_program(program, tmp_path)
    monkeypatch.setenv("PYTHONWARNINGS", "ignore")
    seen = []
    for place in ("cert.pem", "", "key.pem", "missing.pem"):
        monkeypatch.setenv("REQUESTS_CA_BUNDLE", str(tmp_path / place))
        done, real = run_binary(built, str(secure_port)), run_script(program, str(secure_port))
        assert (done.returncode, done.stdout, done.stderr) == (0, real.stdout, "")
        seen.append(done.stdout.splitlines()[0])
    assert seen[:3] == ["200", "SSLError", "SSLError"]
    assert "invalid path" in seen[3]
