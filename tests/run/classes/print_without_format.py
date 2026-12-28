import io
import logging
import sys
from dataclasses import dataclass


class Money:
    def __init__(self, cents: int) -> None:
        self.cents: int = cents

    def __str__(self) -> str:
        return f"{self.cents / 100:.2f}"

    def __format__(self, spec: str) -> str:
        return f"<{self.cents}:{spec}>"


@dataclass
class Shape:
    name: str


@dataclass
class Square(Shape):
    side: int

    def __format__(self, spec: str) -> str:
        return f"{self.side:{spec}}"


def shown(shape: Shape) -> str:
    out = io.StringIO()
    print(shape, 1.5, None, file=out)
    return out.getvalue()


def main() -> None:
    price = Money(1250)
    print(price)
    print(price, file=sys.stdout)
    out = io.StringIO()
    print("total", price, sep="=", file=out)
    print(repr(out.getvalue()))
    print(repr(shown(Square("a", 2))))
    print(f"{price} {price!s} {price:x}")
    logging.basicConfig(stream=sys.stdout, format="%(message)s")
    logging.warning(price)
    logging.warning("price %s", price)


if __name__ == "__main__":
    main()
