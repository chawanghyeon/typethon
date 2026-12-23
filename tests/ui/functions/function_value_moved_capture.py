from typethon import own
from collections.abc import Callable


def counted(words: own[list[str]]) -> Callable[[], int]:
    return lambda: len(words)


def main() -> None:
    words = ["a", "b"]
    size = counted(words)
    print(size(), words)


if __name__ == "__main__":
    main()
