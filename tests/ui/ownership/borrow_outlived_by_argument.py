from typethon import inout


def grow(xs: inout[list[str]]) -> int:
    xs.append("z")
    xs.append("y")
    return 1


def show(s: str, n: int) -> None:
    print(s, n)


def main() -> None:
    names = ["a"]
    first = names[0]
    show(first, grow(names))


if __name__ == "__main__":
    main()
