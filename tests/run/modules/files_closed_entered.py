import io
import os
import tempfile
from typing import BinaryIO, TextIO

from typethon import inout


def used_again(f: inout[TextIO], lines: list[str]) -> str:
    try:
        with f:
            f.writelines(lines)
            return "entered"
    except ValueError as e:
        return str(e)


def bytes_again(f: inout[BinaryIO]) -> str:
    try:
        with f:
            return "entered"
    except ValueError as e:
        return str(e)


def in_place(path: str) -> str:
    f = open(path)
    with f:
        print(repr(f.read()))
    try:
        with f:
            return "entered"
    except ValueError as e:
        return str(e)


def lines_in_place(path: str, lines: list[bytes]) -> str:
    f = open(path, "wb")
    f.writelines(lines)
    f.close()
    try:
        f.writelines(lines)
        return "nothing written"
    except ValueError as e:
        return str(e)


def main() -> None:
    nothing: list[str] = []
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "text")
        held = open(path, "w")
        print(used_again(held, ["a\n"]), held.closed)
        print(used_again(held, nothing))
        try:
            held.writelines(nothing)
        except ValueError as e:
            print(e)
        print(in_place(path))
        raw = open(path, "rb")
        print(bytes_again(raw), bytes_again(raw))
        print(lines_in_place(path, []))
        buffer = io.BytesIO()
        print(bytes_again(buffer), bytes_again(buffer))


if __name__ == "__main__":
    main()
