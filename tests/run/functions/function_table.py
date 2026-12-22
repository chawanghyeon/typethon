from collections.abc import Callable


def add(a: int, b: int) -> int:
    return a + b


def sub(a: int, b: int) -> int:
    return a - b


OPS: dict[str, Callable[[int, int], int]] = {"+": add, "-": sub}


def adder(n: int) -> Callable[[int], int]:
    def inner(x: int) -> int:
        return x + n

    return inner


def main() -> None:
    print(OPS["+"](1, 2), OPS["-"](1, 2))
    f = adder(3)
    print(f(4))


if __name__ == "__main__":
    main()
