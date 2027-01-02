import operator
from collections.abc import Callable

TABLE: dict[str, Callable[[int, int], int]] = {"+": operator.add, "-": operator.sub, "*": operator.mul}


def applied(how: Callable[[float, float], float], one: float, other: float) -> float:
    return how(one, other)


def main() -> None:
    for sign, how in TABLE.items():
        print(sign, how(7, 3))
    print(applied(operator.truediv, 1.0, 4.0), operator.floordiv(7, 2), operator.mod(7, 4), operator.pow(2, 5))
    print(operator.lt(1, 2), operator.ge("a", "b"), operator.eq([1], [1]), operator.ne(1, 2.5))
    print(operator.neg(3), operator.abs(-2.5), operator.not_([]), operator.truth("a"), operator.invert(5))
    print(operator.contains([1, 2], 2), operator.concat("a", "b"), operator.xor(6, 3), operator.lshift(1, 4))


if __name__ == "__main__":
    main()
