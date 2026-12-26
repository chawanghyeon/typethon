import hashlib
import locale
import os
import random
import socket
import tempfile
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")
WIDE = 2**32


def tried(name: str, act: Callable[[], T]) -> None:
    try:
        act()
        print(name, "ran")
    except (OverflowError, TypeError, ValueError, OSError) as e:
        print(name, type(e).__name__, e)


def done(name: str, act: Callable[[], None]) -> None:
    try:
        act()
        print(name, "ran")
    except (OverflowError, TypeError, ValueError, OSError) as e:
        print(name, type(e).__name__, e)


def files(folder: str) -> None:
    made = os.path.join(folder, "made")
    tried("strerror", lambda: os.strerror(WIDE + 2))
    tried("access", lambda: os.access(folder, WIDE))
    tried("open flags", lambda: os.open(made, WIDE))
    tried("open mode", lambda: os.open(made, os.O_CREAT, WIDE))
    done("mkdir", lambda: os.mkdir(made, WIDE))
    done("makedirs", lambda: os.makedirs(made, -WIDE))
    done("chmod", lambda: os.chmod(folder, WIDE + 511))
    done("path mkdir", lambda: Path(made).mkdir(WIDE))
    done("path touch", lambda: Path(made).touch(WIDE))
    done("path chmod", lambda: Path(folder).chmod(WIDE + 511))
    tried("isatty", lambda: os.isatty(WIDE))
    tried("terminal", lambda: os.get_terminal_size(WIDE))
    done("fsync", lambda: os.fsync(-1))
    tried("waitstatus", lambda: os.waitstatus_to_exitcode(WIDE))
    print(os.path.exists(made), os.access(folder, os.R_OK))


def opened(fd: int) -> None:
    try:
        with open(fd) as f:
            print(f.read())
    except (TypeError, ValueError, OSError) as e:
        print("open", type(e).__name__, e)


def sockets() -> None:
    tried("family", lambda: socket.socket(WIDE + 2))
    tried("type", lambda: socket.socket(socket.AF_INET, WIDE + 1))
    tried("proto", lambda: socket.socket(socket.AF_INET, socket.SOCK_STREAM, -WIDE))
    tried("pton", lambda: socket.inet_pton(WIDE + 2, "127.0.0.1"))
    tried("ntop", lambda: socket.inet_ntop(WIDE + 2, b"1234"))
    with socket.socket() as s:
        done("listen", lambda: s.listen(WIDE))
        tried("recv", lambda: s.recv(1, WIDE))
        tried("send", lambda: s.send(b"x", WIDE))
        done("sendall", lambda: s.sendall(b"x", -WIDE))
        done("level", lambda: s.setsockopt(WIDE, 1, 1))
        done("option", lambda: s.setsockopt(1, WIDE, 1))
        done("value", lambda: s.setsockopt(1, 1, WIDE))
        tried("getsockopt", lambda: s.getsockopt(WIDE, 1))
        done("shutdown", lambda: s.shutdown(WIDE))
    with socket.socket(socket.AF_INET6) as six:
        done("flow", lambda: six.bind(("::1", 0, 2**20, 0)))
        done("port", lambda: six.bind(("::1", WIDE, 0, 0)))


def numbers() -> None:
    tried("setlocale", lambda: locale.setlocale(WIDE, "C"))
    tried("randbytes", lambda: random.randbytes(2**28))
    tried("randbytes", lambda: random.randbytes(-1))
    tried("key", lambda: hashlib.pbkdf2_hmac("sha256", b"", b"", 1, WIDE))
    tried("rounds", lambda: hashlib.pbkdf2_hmac("sha256", b"", b"", WIDE))
    tried("no key", lambda: hashlib.pbkdf2_hmac("sha256", b"", b"", 1, 0))
    print(zlib.crc32(b"a", WIDE + 1) == zlib.crc32(b"a", 1), zlib.adler32(b"a", -1))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        files(folder)
    for fd in (WIDE + 1, -1, -WIDE):
        opened(fd)
    sockets()
    numbers()
