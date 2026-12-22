from collections.abc import Callable

HANDLERS: list[Callable[[int], int]] = []


def register(func: Callable[[int], int]) -> Callable[[int], int]:
    HANDLERS.append(func)
    return func


@register
def double(x: int) -> int:
    return x * 2


def main() -> None:
    print(double(2))


if __name__ == "__main__":
    main()
