from collections.abc import Callable
from typethon import own


def loud(func: own[Callable[[int], int]]) -> Callable[[int], int]:
    print("made")
    return func


class Box:
    @loud
    def twice(self, x: int) -> int:
        return x * 2


def main() -> None:
    @loud
    def once(x: int) -> int:
        return x

    print(once(1), Box().twice(2))


if __name__ == "__main__":
    main()
