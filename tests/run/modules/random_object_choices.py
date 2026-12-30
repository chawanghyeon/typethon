from random import Random


def tried(rng_seed: int, names: list[str], weights: list[float]) -> None:
    rng = Random(rng_seed)
    try:
        print(rng.choices(names, weights, k=2))
    except (ValueError, IndexError) as e:
        print(type(e).__name__, e)


def main() -> None:
    rng = Random(11)
    names = ["ada", "bo", "cy"]
    print(rng.choices(names), rng.choices(names, k=4), rng.choices(names, weights=[1.0, 0.0, 5.0], k=6))
    print(rng.choices(("x", "y"), [0.25, 0.75], k=5), rng.choices(names, weights=None, k=2), rng.choices("abc", k=3))
    print(rng.random())
    counts = [3.0, 1.0, 2.0]
    print(rng.choices(names, weights=counts, k=3))
    tried(1, names, [1.0])
    tried(1, names, [0.0, 0.0, 0.0])
    tried(1, [], [])
    tried(1, [], [1.0])
    tried(1, names, [1.0, float("inf"), 2.0])
    print(rng.sample("hello", 2), rng.choice("hello"), rng.choice((1, 2, 3)))


if __name__ == "__main__":
    main()
