from collections.abc import Iterator


def each(xs: list[str], n: int) -> Iterator[str]:
    for x in xs:
        yield x * n


def two() -> int:
    print("two")
    return 2


def made() -> list[str]:
    print("made")
    return ["a", "b"]


def main() -> None:
    for x in each(n=two(), xs=made()):
        print(x)
    it = each(n=2, xs=["c", "d"])
    print(next(it))
    print(list(it))


if __name__ == "__main__":
    main()
