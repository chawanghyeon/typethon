import io
import os
from contextlib import redirect_stdout


def say(word: str) -> None:
    print(word, end=";")


def read_inside() -> None:
    buf = io.StringIO()
    sizes: list[int] = []
    with redirect_stdout(buf):
        say("a")
        sizes.append(len(buf.getvalue()))
        buf.write("[direct]")
        say("b")
        for n in range(3):
            print(n, end="")
            if buf.getvalue().endswith("1"):
                buf.write("!")
        while len(buf.getvalue()) < 20:
            say("more")
        say("last")
    print(sizes, repr(buf.getvalue()))


def nested() -> str:
    outer, inner = io.StringIO(), io.StringIO()
    with redirect_stdout(outer):
        say("one")
        with redirect_stdout(inner):
            say("two")
            print(outer.getvalue(), inner.getvalue(), end="|")
        try:
            say("three")
            outer.write("(tried)")
            raise ValueError(outer.getvalue())
        except ValueError as e:
            outer.write("(caught)")
            say(str(len(str(e))))
    print(repr(inner.getvalue()))
    return outer.getvalue()


def returned() -> str:
    with redirect_stdout(io.StringIO()) as held:
        say("given back")
        return held.getvalue()


def to_file(path: str) -> None:
    with open(path, "w") as out, redirect_stdout(out):
        say("first")
        out.write("second;")
        say("third")
    with open(path) as back:
        print(back.read())


def main() -> None:
    read_inside()
    print(repr(nested()))
    print(repr(returned()))
    to_file("redirect_read_inside.txt")
    os.remove("redirect_read_inside.txt")


if __name__ == "__main__":
    main()
