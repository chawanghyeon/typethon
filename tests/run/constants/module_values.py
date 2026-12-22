from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class Config:
    name: str
    retries: int


@dataclass
class Shop:
    label: str

    def title(self) -> str:
        return self.label + LABEL + str(len(NAMES))


def add_all(xs: list[int]) -> int:
    result = 0
    for x in xs:
        result += x
    return result


PRICES = {"apple": 3, "pear": 5}
PRIMES = [2, 3, 5, 7]
TAGS = {"red", "green"}
CONFIG = Config("shop", 3)
DOUBLED = [p * 2 for p in PRIMES]
NAMES = ["item" + str(p) for p in PRIMES]
LABEL = "-".join(["a", "b"])
TOTAL = add_all(PRIMES) + len(DOUBLED)


def total() -> int:
    result = 0
    for p in PRIMES:
        result += p
    return result


def price(name: str) -> int:
    return PRICES[name]


def describe() -> str:
    return f"{CONFIG.name}:{CONFIG.retries}:{LABEL}"


def has_tag(tag: str) -> bool:
    return tag in TAGS


def shifted() -> Iterator[int]:
    for p in DOUBLED:
        yield p + TOTAL


def scaled(n: int, base: list[int] = PRIMES) -> int:
    def scale(x: int) -> int:
        return x * TOTAL

    result = 0
    for p in base:
        result += scale(p) + n
    return result


def main() -> None:
    print(total(), price("pear"), describe(), has_tag("red"), has_tag("blue"))
    print(PRIMES, DOUBLED, NAMES, PRICES, TOTAL)
    for v in shifted():
        print(v)
    print(scaled(1), scaled(2, [1, 2]))
    print(Shop("x").title())
    shown = CONFIG.name
    print(shown, len(PRIMES), PRIMES[1], 3 in PRIMES)


if __name__ == "__main__":
    main()
