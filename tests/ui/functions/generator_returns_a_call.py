from collections.abc import Iterator


def close(name: str) -> int:
    print("closing", name)
    return len(name)


def read(name: str, count: int) -> Iterator[int]:
    for i in range(count):
        yield i * 10
    if count > 2:
        return close(name)
    return len(name)


def main() -> None:
    print(list(read("left", 3)), list(read("right", 1)))


if __name__ == "__main__":
    main()
