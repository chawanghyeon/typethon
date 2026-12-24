from typing import Self

from typethon import inout


class Num:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iadd__(self: inout[Self], k: int) -> Self:
        self.n += k
        return self

    def __isub__(self: inout[Self], k: int) -> Self:
        self.n -= k
        return self

    def __imul__(self: inout[Self], k: int) -> Self:
        self.n *= k
        return self

    def __itruediv__(self: inout[Self], k: int) -> Self:
        self.n = int(self.n / k)
        return self

    def __ifloordiv__(self: inout[Self], k: int) -> Self:
        self.n //= k
        return self

    def __imod__(self: inout[Self], k: int) -> Self:
        self.n %= k
        return self

    def __ipow__(self: inout[Self], k: int) -> Self:
        self.n = self.n**k
        return self

    def __imatmul__(self: inout[Self], k: int) -> Self:
        self.n = self.n * 10 + k
        return self

    def __iand__(self: inout[Self], k: int) -> Self:
        self.n &= k
        return self

    def __ior__(self: inout[Self], k: int) -> Self:
        self.n |= k
        return self

    def __ixor__(self: inout[Self], k: int) -> Self:
        self.n ^= k
        return self

    def __ilshift__(self: inout[Self], k: int) -> Self:
        self.n <<= k
        return self

    def __irshift__(self: inout[Self], k: int) -> Self:
        self.n >>= k
        return self


def main() -> None:
    x = Num(5)
    x += 3
    print(x.n)
    x -= 1
    print(x.n)
    x *= 6
    print(x.n)
    x /= 4
    print(x.n)
    x //= 3
    print(x.n)
    x **= 4
    print(x.n)
    x %= 50
    print(x.n)
    x @= 7
    print(x.n)
    x &= 60
    print(x.n)
    x |= 3
    print(x.n)
    x ^= 9
    print(x.n)
    x <<= 3
    print(x.n)
    x >>= 2
    print(x.n)
    try:
        x //= 0
    except ZeroDivisionError:
        print("ZeroDivisionError", x.n)


if __name__ == "__main__":
    main()
