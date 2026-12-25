import itertools
from dataclasses import dataclass


@dataclass
class Car:
    n: int
    name: str


def main() -> None:
    cars = [Car(1, "a"), Car(1, "b"), Car(2, "c")]
    for n, held in itertools.groupby(cars, key=lambda c: c.n):
        print(n, [c.name for c in held])
    for c in itertools.chain(cars, cars):
        print(c.name)
    for c in itertools.islice(cars, 2):
        print(c.name)


if __name__ == "__main__":
    main()
