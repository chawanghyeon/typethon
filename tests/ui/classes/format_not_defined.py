from dataclasses import dataclass
from decimal import Decimal


@dataclass
class Point:
    x: int


class Base:
    def __str__(self) -> str:
        return "base"


class Special(Base):
    def __format__(self, spec: str) -> str:
        return "special" + spec


def nested_twice() -> str:
    return "{:{:{}}}".format(1, 2, 3)


def main() -> None:
    print(nested_twice())
    p = Point(1)
    print(f"{p:>5}")
    print(format(p, ">5"))
    print("{:>5}".format(p))
    width = 5
    print(f"{p:>{width}}")
    print(format(3, width))
    print(f"{Decimal('1.5'):{width}}")
    bases: list[Base] = [Base(), Special()]
    for b in bases:
        print(f"{b}")


if __name__ == "__main__":
    main()
