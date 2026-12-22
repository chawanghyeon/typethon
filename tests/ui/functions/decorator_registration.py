from collections.abc import Callable

HANDLERS: list[Callable[[int], int]] = []


def register(func: Callable[[int], int]) -> Callable[[int], int]:
    count = len(HANDLERS)
    HANDLERS.append(func)
    print(count)
    return func


class Router:
    @register
    def route(self, x: int) -> int:
        return x


@register
def double(x: int) -> int:
    return x * 2


def main() -> None:
    print(double(2))


if __name__ == "__main__":
    main()
