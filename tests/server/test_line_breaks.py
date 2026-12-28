import ast
import contextlib
import re
import socketserver
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import ClassVar

import pytest
from support.native import build_program, run_binary, run_script
from support.web_client import HOST

from typethon.libraries.http import connections, httpx_prelude, requests_prelude, urllib_prelude
from typethon.libraries.http.editions import HTTPX

BROKEN = "a\\r\\nX-Bad: b"
GIVEN = {
    "str": (f'"{BROKEN}"',),
    "dict[str, str]": (f'{{"{BROKEN}": "b"}}', f'{{"X-A": "{BROKEN}"}}', '{"X-A": "a\\nX-Bad: b"}'),
    "Any": (f'{{"{BROKEN}": "{BROKEN}"}}',),
}
SOURCES = {
    "requests.request": (requests_prelude.requests_source(False), "ttw__requests_request"),
    "httpx.request": (httpx_prelude.source(HTTPX, False, False, False), "ttw__httpx_request"),
    "urllib.request.Request": (urllib_prelude.urllib_source(set()), "UrlRequest.__init__"),
    "line.request": (Path(connections.__path__[0], "definitions.py").read_text(), "HTTPConnection.request"),
}
FIRST = {"method": '"PUT"', "url": "URL"}
START = """
import http.client
import sys
import urllib.request

import httpx
import requests

URL = f"http://127.0.0.1:{sys.argv[1]}/"


def ask(number: int) -> None:
    line = http.client.HTTPConnection("127.0.0.1", int(sys.argv[1]), timeout=5)
"""
END = """

def main() -> None:
    for i in range(COUNT):
        try:
            ask(i)
            print(i, "sent")
        except Exception as e:
            print(i, type(e).__name__)


if __name__ == "__main__":
    main()
"""


def declared(source: str, name: str) -> Iterator[tuple[str, str]]:
    outer, _, method = name.rpartition(".")
    tree = ast.parse(re.sub(r"\$\w+", "", source))
    if outer != "":
        tree = next(d for d in ast.walk(tree) if isinstance(d, ast.ClassDef) and d.name == outer)
    taken = next(d.args for d in ast.walk(tree) if isinstance(d, ast.FunctionDef) and d.name == method)
    for a in [*taken.args, *taken.kwonlyargs]:
        if a.annotation is not None and a.arg != "self":
            yield a.arg, ast.unparse(a.annotation)


def asked() -> list[str]:
    calls = []
    for called, (source, name) in SOURCES.items():
        params = dict(declared(source, name))
        usual = {name: text for name, text in FIRST.items() if name in params}
        for param, kind in params.items():
            for bad in GIVEN.get(next(iter({*kind.split(" | ")} & {*GIVEN}), ""), ()):
                text = f"URL + {bad}" if param == "url" else bad
                given = ", ".join(f"{name}={value}" for name, value in {**usual, param: text}.items())
                calls.append(f"{called}({given})")
    return calls


def program(calls: list[str]) -> str:
    lines = []
    for i, call in enumerate(calls):
        opened = f"urllib.request.urlopen({call}, timeout=5).close()" if call.startswith("urllib") else call
        lines.append(f"    {'if' if i == 0 else 'elif'} number == {i}:\n        {opened}\n")
    return START + "".join(lines) + END.replace("COUNT", str(len(calls)))


class Recording(socketserver.BaseRequestHandler):
    heads: ClassVar[list[bytes]] = []

    def handle(self) -> None:
        self.request.settimeout(5)
        with contextlib.suppress(OSError):
            held = b""
            while b"\r\n\r\n" not in held and (piece := self.request.recv(65536)):
                held += piece
            self.heads.append(held.partition(b"\r\n\r\n")[0])
            self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")


@pytest.fixture
def port() -> Iterator[int]:
    Recording.heads = []
    with socketserver.ThreadingTCPServer((HOST, 0), Recording) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield server.server_address[1]
        server.shutdown()


def test_a_line_break_in_any_text_that_a_client_takes_adds_no_header(port: int, tmp_path: Path) -> None:
    calls = asked()
    assert len(calls) > 20
    done = run_binary(build_program(program(calls), tmp_path), str(port))
    assert (done.returncode, done.stderr, done.stdout.count("\n")) == (0, "", len(calls))
    assert [head for head in Recording.heads if re.search(rb"[\r\n]X-Bad:", head)] == []
    want = run_script(program(calls), str(port)).stdout
    pairs = zip(calls, done.stdout.splitlines(), want.splitlines(), strict=True)
    assert [(call, got, said) for call, got, said in pairs if got != said and "proxy=" not in call] == []
