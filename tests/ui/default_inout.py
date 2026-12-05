from typethon import inout


def f(x: inout[int] = 1) -> None:
    x += 1


def main() -> None:
    f()


if __name__ == "__main__":
    main()
