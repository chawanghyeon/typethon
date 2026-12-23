import random
from random import Random

from typethon import inout


def draws(rng: inout[random.Random], count: int) -> list[int]:
    out: list[int] = []
    for _ in range(count):
        out.append(rng.randint(1, 100))
    return out


def main() -> None:
    a = random.Random(42)
    b = Random(42)
    print(a.random(), b.random(), a.random() == b.random())
    for seed in [0, 1, 12345, -7, 1099511627776]:
        rng = Random(seed)
        print(seed, rng.random(), rng.getrandbits(31), rng.getrandbits(5), rng.getrandbits(0), rng.getrandbits(40))
        print(draws(rng, 6))
    c = Random(2024)
    d = Random(2024)
    print(c.randrange(10), c.randrange(5, 50), c.randrange(0, 100, 7), c.randrange(100, 0, -9), c.randrange(-20, -5))
    print(
        d.uniform(1.0, 3.0), d.uniform(-2.5, 0.5), d.gauss(0.0, 1.0), d.gauss(10.0, 2.0), d.gauss(), d.gauss(5.0, 0.1)
    )
    nums = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    c.shuffle(nums)
    print(nums)
    words = ["red", "green", "blue", "cyan", "pink"]
    d.shuffle(words)
    print(words)
    print(c.sample(nums, 3), d.sample(words, 2), c.sample(nums, 0), len(c.sample(nums, 10)))
    big = [i * i for i in range(200)]
    print(Random(3).sample(big, 12))
    print(Random(3).sample(big, 4))
    print(c.choice(words), d.choice(nums), c.choice(["x"]))
    states()
    failures()


def states() -> None:
    first = Random(9)
    second = Random(9)
    first.random()
    print(first.random() == second.random(), second.random() == first.random())
    second.seed(9)
    third = Random(9)
    print(second.random() == third.random(), second.getrandbits(20) == third.getrandbits(20))
    random.seed(5)
    x = random.random()
    print(x == Random(5).random())
    loose = Random()
    value = loose.random()
    print(value >= 0.0 and value < 1.0)


def failures() -> None:
    for call in range(5):
        try:
            if call == 0:
                print(Random(1).randrange(0))
            elif call == 1:
                print(Random(1).randrange(5, 5))
            elif call == 2:
                print(Random(1).randint(5, 1))
            elif call == 3:
                print(Random(1).randrange(1, 10, 0))
            else:
                print(Random(1).choice(["a"][:0]))
        except (ValueError, IndexError) as e:
            print(type(e).__name__, e)
    try:
        print(Random(1).sample([1, 2], 3))
    except ValueError as e:
        print(e)
    try:
        print(Random(1).getrandbits(-1))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
