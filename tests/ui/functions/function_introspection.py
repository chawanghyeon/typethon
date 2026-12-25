import inspect
from collections.abc import Callable


def apply(f: Callable[[int], int]) -> int:
    return f(1)


def main() -> None:
    print(apply(lambda x: x + 1), inspect.signature(apply))


if __name__ == "__main__":
    main()
