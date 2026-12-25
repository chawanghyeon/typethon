from __future__ import annotations

import os
import socket
import sys
import typing
from typing import TYPE_CHECKING

from shapes import area

if TYPE_CHECKING:
    from decimal import Decimal

if typing.TYPE_CHECKING:
    from shapes import Shape

try:
    from math import tau
except ImportError:
    tau = 6.28

try:
    import a_module_no_one_has
except ImportError:
    FAST = False
else:
    FAST = True

try:
    from another_missing_module import speedup
except (ImportError, ModuleNotFoundError):

    def speedup(n: int) -> int:
        return n + 1


PY3 = sys.version_info[0] == 3
MODERN = sys.version_info >= (3, 8)

if PY3 and not sys.platform.startswith("win"):

    def text(value: str) -> str:
        return value.upper()

else:

    def text(value):
        return unicode(value)


if os.name == "nt":
    pass

if sys.version_info < (3,):
    range = xrange


def described(shape: Shape) -> str:
    if sys.version_info[:2] < (3, 0):
        return unicode(shape)
    kind = "new" if sys.version_info.major >= 3 else unicode("old")
    return f"{kind} {area(shape):.1f}"


def scaled(value: Decimal) -> str:
    return str(value)


def reuse() -> str:
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        return f"exclusive {socket.SO_EXCLUSIVEADDRUSE}"
    if hasattr(socket, "SO_REUSEADDR") and not hasattr(socket, "SO_NO_SUCH_NAME"):
        return "reuse"
    return "none"


def main() -> None:
    print(reuse())
    print(tau > 6.2, FAST, speedup(2), text("a"), PY3, MODERN)
    print(sys.implementation.name == "cpython", sys.platform in ("darwin", "linux"))


if __name__ == "__main__":
    main()
