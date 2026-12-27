import os

PATH = "lone_returns.txt"
TEXT = b"a\rb\r\nc\n\rd\xc3\xa9\r"


def pieces(raw: bool) -> None:
    with open(PATH, newline="" if raw else None) as f:
        print([line for line in f])
    with open(PATH, encoding="latin-1", newline="") as f:
        print(f.readlines())
    with open(PATH, "r+", newline="") as f:
        print(repr(f.readline()), repr(f.readline(1)), repr(f.readline(-1)), repr(f.read()))


def piped() -> None:
    reader, writer = os.pipe()
    with open(writer, "wb") as out:
        out.write(TEXT)
    with open(reader, newline="") as f:
        print(repr(f.readline()), f.readlines())


def main() -> None:
    with open(PATH, "wb") as out:
        out.write(TEXT)
    with open(PATH, newline="") as f:
        first = f.readline()
        print(repr(first), repr(f.read()))
    with open(PATH, newline="") as f:
        print(repr(f.read(2)), f.readlines())
    with open(PATH, newline="\n") as f:
        print(f.readlines())
    pieces(True)
    pieces(False)
    with open(PATH, "w", newline="") as f:
        f.write("x\ry\r\n")
    with open(PATH, "rb") as g:
        print(g.readlines())
    piped()
    os.remove(PATH)


if __name__ == "__main__":
    main()
