from collections.abc import Iterator


def upto(n: int) -> Iterator[int]:
    i = 0
    while i < n:
        yield i
        i += 1
    return n


def main() -> None:
    for i in upto(3):
        print(i)


if __name__ == "__main__":
    main()
