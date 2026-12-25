import copy
from dataclasses import dataclass


@dataclass
class Car:
    n: int


def make() -> list[Car]:
    return [Car(1)]


def main() -> None:
    xs = make()
    a = list(make())
    b = list(copy.deepcopy(xs))
    c = list(copy.deepcopy(xs)) if xs else []
    print(a, b, c)


if __name__ == "__main__":
    main()
