from collections.abc import Callable


def counted(words: list[str]) -> Callable[[], int]:
    return lambda: len(words)


def main() -> None:
    words = ["a", "b"]
    size = counted(words)
    print(size(), words)


if __name__ == "__main__":
    main()
