import io
from collections.abc import Iterator
from contextlib import redirect_stdout


class Loud:
    def __str__(self) -> str:
        print("shown")
        return "loud"


def told(name: str) -> Iterator[str]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("in", name)
        yield "open " + name
        print("out", name)
    yield f"{name}: {buf.getvalue()!r}"


def crossed() -> None:
    a = told("a")
    b = told("b")
    c = told("c")
    print("begins")
    opened = [next(a), next(b)]
    closed = [next(a)]
    print(opened, closed)
    opened.append(next(c))
    closed.append(next(b))
    closed.append(next(c))
    print(opened, closed)


def printed_by_str() -> None:
    buf = io.StringIO()
    with redirect_stdout(buf):
        print(Loud())
    print(repr(buf.getvalue()))


def deep(n: int) -> int:
    if n == 0:
        print("bottom")
        return 0
    buf = io.StringIO()
    with redirect_stdout(buf):
        inner = deep(n - 1)
    return inner + len(buf.getvalue())


def main() -> None:
    crossed()
    printed_by_str()
    print(deep(40))


if __name__ == "__main__":
    main()
