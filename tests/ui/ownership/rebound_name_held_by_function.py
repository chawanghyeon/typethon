from collections.abc import Callable


def twice(names: set[str]) -> int:
    def count() -> int:
        return len(names)

    before = count()
    names = sorted(names)
    return before + len(names)


def reader(text: str) -> Callable[[], int]:
    size = "0"
    for part in text.split():
        print(size)
        size = len(part)
    return lambda: 1


def main() -> None:
    print(twice({"a"}), reader("a b")())


if __name__ == "__main__":
    main()
