from http.server import BaseHTTPRequestHandler
from typing import ClassVar, TextIO

import color

from typethon import inout

LIMIT = 1024 * 1024
most: int = LIMIT


class Capture(BaseHTTPRequestHandler):
    timeout: ClassVar[float | None] = None

    def do_GET(self) -> None:
        print(most)


def show(out: inout[TextIO]) -> None:
    print(color.COLORED, most, LIMIT, Capture.timeout, BaseHTTPRequestHandler.timeout, file=out)
    Capture.timeout = 2.5
    print(Capture.timeout, BaseHTTPRequestHandler.timeout, file=out)
