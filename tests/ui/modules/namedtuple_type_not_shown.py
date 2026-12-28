from collections import namedtuple

Row = namedtuple("Row", "name size")


def read(line: str) -> Row:
    name, _, size = line.partition(" ")
    return Row(name, int(size))


def main() -> None:
    print(read("a 3"))


if __name__ == "__main__":
    main()
