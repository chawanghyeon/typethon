import io
import os
import sys
from collections.abc import Iterator
from contextlib import redirect_stdout, suppress
from typing import Self

from typethon import inout


class Recorder:
    def __init__(self) -> None:
        self.buf: io.StringIO = io.StringIO()
        self.sizes: list[int] = []

    def run(self: inout[Self], words: list[str]) -> None:
        with redirect_stdout(self.buf):
            for word in words:
                print(word, end=" ")
                self.sizes.append(len(self.buf.getvalue()))
        self.buf.write("|")


def say(word: str) -> int:
    print(word, end=";")
    return len(word)


def tail(buf: io.StringIO, word: str) -> str:
    print(word, end=";")
    return buf.getvalue()


def marked(buf: inout[io.StringIO], word: str) -> int:
    print(word, end=";")
    buf.write("<mark>")
    print("past", end=";")
    return len(buf.getvalue())


def through_continue(size: int) -> tuple[int, str]:
    buf = io.StringIO()
    n = 0
    with redirect_stdout(buf):
        while len(buf.getvalue()) < size:
            n += 1
            print("ab", end="")
            if n % 2:
                continue
            print("c", end="")
    return n, buf.getvalue()


def through_a_helper() -> None:
    buf = io.StringIO()
    with redirect_stdout(buf):
        first = tail(buf, "one")
        size = marked(buf, "two")
    print(repr(first), size, repr(buf.getvalue()))


def in_one_statement() -> None:
    buf = io.StringIO()
    sizes: list[int] = []
    with redirect_stdout(buf):
        sizes.append(say("a") + len(buf.getvalue()))
        sizes += [say(w) * 100 + len(buf.getvalue()) for w in ["bb", "ccc"]]
        if say("dd") == 2 and buf.getvalue().endswith("dd;"):
            print("yes", end=";")
        buf.write(str(say("h")))
    print(sizes, repr(buf.getvalue()))


def in_fields_and_items() -> None:
    rec = Recorder()
    rec.run(["a", "bc"])
    print("between")
    rec.run(["def"])
    print(rec.sizes, repr(rec.buf.getvalue()))
    bufs = {"x": io.StringIO(), "y": io.StringIO()}
    for name in ("x", "y", "x"):
        with redirect_stdout(bufs[name]):
            print(name, end="")
            size = len(bufs[name].getvalue())
        print(name, size)


def told(name: str) -> Iterator[str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("in", name)
        yield "open " + name
        print("out", name)
    yield buf.getvalue()
    yield buf.getvalue()


def after_the_end() -> None:
    real = sys.stdout
    a = told("a")
    b = told("b")
    seen = [next(a), next(b), next(a)]
    print("back on the real one")
    seen.append(next(b))
    print("late")
    seen.append(next(a))
    seen.append(next(b))
    real.write(f"{seen}\n")


def left_early() -> list[str]:
    seen: list[str] = []
    for word in ["a", "b", "c", "d"]:
        with redirect_stdout(io.StringIO()) as buf, suppress(ValueError):
            say(word)
            if word == "a":
                continue
            if word == "c":
                raise ValueError(buf.getvalue())
            if word == "d":
                seen.append(buf.getvalue())
                break
            say("whole")
        seen.append(buf.getvalue())
    return seen


def at_a_position() -> None:
    buf = io.StringIO("0123456789")
    with redirect_stdout(buf):
        print("ab", end="")
        print(buf.tell(), end=",")
        buf.seek(7)
        print("X", end="")
        rest = buf.read()
        buf.seek(0)
        line = buf.readline()
        buf.truncate(4)
        print("end", end="")
    print(repr(rest), repr(line), repr(buf.getvalue()))


def given_another() -> None:
    out = io.StringIO()
    with redirect_stdout(out):
        print("lost")
        out = io.StringIO()
        out.write("kept")
        print("lost too")
    print(repr(out.getvalue()))


def read_from_the_file(path: str) -> None:
    with open(path, "w+") as out, redirect_stdout(out):
        say("first")
        out.seek(0)
        text = out.read()
        say("second")
        out.write("third;")
        say("fourth")
    with open(path) as back:
        print(repr(text), repr(back.read()))
    os.remove(path)


def main() -> None:
    for size in (1, 4, 11):
        print(through_continue(size))
    through_a_helper()
    in_one_statement()
    in_fields_and_items()
    after_the_end()
    print(left_early())
    at_a_position()
    given_another()
    read_from_the_file("redirect_read_anywhere.txt")
    with suppress(ValueError), redirect_stdout(io.StringIO()) as shut:
        shut.close()
        print("nowhere")
    print("ended")


if __name__ == "__main__":
    main()
