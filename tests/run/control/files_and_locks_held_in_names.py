import os
import tempfile
from pathlib import Path
from typing import Self


class Lock:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> Self:
        print("in", self.name)
        return self

    def __exit__(self, a: object, b: object, c: object) -> None:
        print("out", self.name)


def atomic(path: Path, text: str) -> None:
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".x", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(name, path)
    except BaseException:
        os.unlink(name)
        raise


def locked(lock: Lock) -> None:
    with lock:
        print("held")


def read(path: str) -> str:
    try:
        stream = open(path, encoding="utf-8")
    except FileNotFoundError:
        raise ValueError("no " + path) from None
    with stream:
        for line in stream:
            return line
    return ""


def main() -> None:
    folder = tempfile.mkdtemp()
    p = Path(folder) / "a.txt"
    atomic(p, "one\ntwo\n")
    print(repr(read(str(p))))
    try:
        read(folder + "/none")
    except ValueError as e:
        print(type(e).__name__)
    lock = Lock("a")
    with lock:
        print(lock.name)
    locked(lock)
    with os.fdopen(os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as raw:
        raw.write(b"xy")
    with os.fdopen(os.open(str(p), os.O_RDONLY)) as again:
        print(again.read())
    try:
        os.fdopen(999, "r")
    except OSError as e:
        print(e)


if __name__ == "__main__":
    main()
