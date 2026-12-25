import random
from dataclasses import dataclass


@dataclass
class Card:
    rank: int
    suit: str


def distributions() -> None:
    random.seed(7)
    print(random.normalvariate(0.0, 1.0), random.normalvariate(10, 2))
    print(random.normalvariate())
    print(random.expovariate(2.0), random.expovariate(0.5))
    print(random.triangular(), random.triangular(1, 10), random.triangular(0.0, 10.0, 2.0))
    print(random.gammavariate(0.5, 1.0), random.gammavariate(1.0, 2.0), random.gammavariate(3.5, 0.7))
    print(random.betavariate(2.0, 5.0), random.betavariate(0.5, 0.5))
    print(random.gauss(), random.gauss(5, 2))
    print(random.randbytes(0), random.randbytes(5), random.randbytes(8))
    print(random.getrandbits(0), random.getrandbits(7))
    print(random.triangular(3.0, 3.0))


def selections() -> None:
    random.seed(11)
    cards = [Card(1, "a"), Card(2, "b"), Card(3, "c"), Card(4, "d")]
    first = random.choice(cards)
    print(first.rank, first.suit)
    picked = random.sample(cards, 2)
    print([c.rank for c in picked])
    words = ["a", "bb", "ccc"]
    print(random.choices(words, k=5))
    print(random.choices(words, [1, 2, 7], k=6))
    print(random.choices(words, weights=[0.5, 0.25, 0.25], k=4))
    print(random.choices(words))
    print("".join(random.choices("ab" + "cd", k=5)), random.choices([w.upper() for w in words], k=3))
    print(random.choices(("x", "y", "z"), k=4), random.choices(range(10, 20), k=4))
    drawn = random.choices(cards, k=3)
    print([c.rank for c in drawn])
    print(random.choice("abcdef"), random.choice(words), random.sample(words, 2))
    weights = [3, 1, 1]
    print(random.choices(words, weights, k=4))
    numbers = [10, 20, 30, 40, 50]
    random.shuffle(cards)
    print([c.rank for c in cards])
    print(random.sample(numbers, 3), random.choice(numbers))


def failures() -> None:
    random.seed(3)
    words = ["a", "b"]
    empty: list[int] = []
    for attempt in range(6):
        try:
            if attempt == 0:
                print(random.choice(empty))
            elif attempt == 1:
                print(random.choices(words, [1], k=2))
            elif attempt == 2:
                print(random.choices(words, [0, 0], k=2))
            elif attempt == 3:
                print(random.gammavariate(-1.0, 1.0))
            elif attempt == 4:
                print(random.sample(words, 3))
            else:
                print(random.randbytes(-1))
        except IndexError as e:
            print("IndexError", e)
        except ValueError as e:
            print("ValueError", e)


def main() -> None:
    distributions()
    selections()
    failures()


if __name__ == "__main__":
    main()
