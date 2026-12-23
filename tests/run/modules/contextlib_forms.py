import contextlib
import io
import os
import tempfile
from contextlib import closing, nullcontext, redirect_stdout, suppress
from typing import Self

from typethon import inout


class Door:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.shut: bool = False

    def close(self: inout[Self]) -> None:
        self.shut = True
        print("closed", self.name)


def missing(path: str) -> str:
    with suppress(FileNotFoundError):
        with open(path) as f:
            return f.read()
    return "no file"


def several(items: list[int], key: int) -> str:
    seen: list[str] = []
    with suppress(KeyError, IndexError):
        seen.append("start")
        print(items[key])
        seen.append("end")
    return ",".join(seen)


def nothing() -> None:
    with contextlib.suppress(ValueError):
        int("x")
        print("not reached")
    print("after")


def removing(path: str) -> None:
    with suppress(FileNotFoundError):
        os.remove(path)
    print("removed or absent")


def nulls(flag: bool) -> None:
    with nullcontext():
        print("plain")
    with nullcontext(5) as n:
        print(n + 1)
    with nullcontext("text") as t:
        print(t.upper())
    names = ["a", "b"]
    with nullcontext(names) as listed:
        listed.append("c")
        print(listed)


def closings() -> None:
    door = Door("front")
    with closing(door):
        print("inside", door.shut)
    print("after", door.shut)
    with closing(Door("back")) as other:
        print("inside", other.shut)
    try:
        with closing(Door("cellar")) as c:
            print("raising", c.name)
            raise ValueError("boom")
    except ValueError as e:
        print("caught", e)


def captured() -> None:
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("hello")
        print("a", "b", sep="-")
    print("outside", repr(buf.getvalue()))
    with redirect_stdout(io.StringIO()) as inner:
        print("inner text")
        with redirect_stdout(buf):
            print("nested")
        print("still inner")
    print(repr(inner.getvalue()))
    print(repr(buf.getvalue()))


def raised() -> None:
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            print("before")
            raise RuntimeError("stop")
    except RuntimeError as e:
        print("caught", e)
    print(repr(buf.getvalue()))


def both(path: str) -> None:
    with open(path, "w") as out, suppress(ZeroDivisionError), nullcontext(3) as three:
        out.write("one\n")
        print(1 // (three - 3))
        out.write("never\n")
    with open(path) as back:
        print(back.read().splitlines())


def main() -> None:
    folder = tempfile.mkdtemp()
    path = folder + "/data.txt"
    print(missing(path))
    with open(path, "w") as f:
        f.write("present")
    print(missing(path))
    print(several([1, 2], 5), several([1, 2], 1))
    nothing()
    removing(path)
    removing(path)
    nulls(True)
    closings()
    captured()
    raised()
    both(path)


if __name__ == "__main__":
    main()
