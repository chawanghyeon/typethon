from collections.abc import Callable
from typethon import own


def loud(func: own[Callable[[int], int]]) -> Callable[[int], int]:
    print("made")

    def inner(x: int) -> int:
        print("call")
        return func(x) + 1

    return inner


def times(n: int) -> Callable[[own[Callable[[int], int]]], Callable[[int], int]]:
    print("times", n)

    def deco(func: own[Callable[[int], int]]) -> Callable[[int], int]:
        print("deco", n)
        return lambda x: func(x) * n

    return deco


@times(3)
@loud
@times(2)
def fact(x: int) -> int:
    return 1 if x < 2 else x * fact(x - 1)


def main() -> None:
    print(fact(3))
    f = [fact(i) for i in range(3)]
    print(f)


if __name__ == "__main__":
    main()
