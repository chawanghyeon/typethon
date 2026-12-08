from dataclasses import dataclass


@dataclass
class Point:
    x: int
    label: str


def main() -> None:
    xs = [1, 2, 3]
    names = ["ann", "o'neil", 'say "hi"']
    table = {"a": [1.5, 2.0], "b": []}
    p = Point(3, "tab\there")
    maybe: str | None = None
    pair = (1, "x")
    print(str(xs), repr(xs), str(names), repr("it's"), repr('a"b'), repr("é\n"), repr(3), repr(2.5), repr(True))
    print(f"{xs} {names} {table} {p} {maybe} {pair}")
    print(f"{xs!r} {names!s} {p!r} {'quote'!r} {7!r} {maybe!r}")
    print(f"[{xs!s:>12}] [{'ab'!r:^8}] [{p!s:.9}]")
    text = str(table) + "|" + repr(p)
    print(text, len(text), str({1, 2}), repr(maybe), str(maybe))
    maybe = "set"
    print(repr(maybe), str(maybe), f"{maybe!r}")
    t = (1, 2)
    o: int | None = 3
    print(str(t), repr(o), f"{t} {o!r}", str((1.5, True)))


if __name__ == "__main__":
    main()
