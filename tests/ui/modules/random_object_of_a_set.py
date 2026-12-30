from random import Random


def main() -> None:
    rng = Random(11)
    s = {1, 2, 3}
    d = {0: 1}
    print(rng.choice(s))
    print(rng.sample(s, 1))
    print(rng.choices(d, k=1))
    print(rng.choice(d))
    print(rng.choice(x for x in (1, 2)))
    print(rng.choice(frozenset(s)))
    print(rng.choice(d.keys()))


if __name__ == "__main__":
    main()
