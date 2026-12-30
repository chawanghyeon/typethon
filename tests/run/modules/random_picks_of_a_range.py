import random
from random import Random


def main() -> None:
    rng = Random(4)
    low, high = sorted(rng.sample(range(10), 2))
    print(low, high, rng.sample(range(3, 9), k=3), rng.choice(range(5)), rng.choices(range(4), k=3))
    random.seed(3)
    print(random.sample(range(10), 2), random.choice(range(2, 8)), random.choices(range(4), k=3))
    order = list(range(5))
    rng.shuffle(order)
    print(order)


if __name__ == "__main__":
    main()
