from typethon import inout


def f(xs: inout[list[int]]) -> None:
    pass
def main() -> None:
    f([1])


if __name__ == "__main__":
    main()
