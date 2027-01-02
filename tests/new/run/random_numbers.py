import random


def main() -> None:
    random.seed(42)
    print(random.random(), random.randint(1, 6), random.randrange(10), random.randrange(5, 50, 5), random.getrandbits(40))
    xs = [1, 2, 3, 4, 5, 6]
    random.shuffle(xs)
    print(xs, random.choice(xs), random.choice("abc"), random.choice((7, 8, 9)), random.choice(range(100)))
    print(random.sample(xs, 3), random.sample(range(1000000), 4), random.choices(xs, k=3), random.choices(["a", "b"], [1, 5], k=6))
    print(random.choices("ab", weights=[1.5, 2.5], k=4), random.choices([1, 2], cum_weights=[1, 3], k=4))
    print(random.uniform(1, 5), random.gauss(0, 1), random.gauss(), random.normalvariate(1, 2), random.expovariate(2))
    print(random.triangular(), random.triangular(1, 5, 2), random.betavariate(2, 3), random.gammavariate(0.5, 1), random.gammavariate(3, 2))
    print(random.randbytes(7))
    r = random.Random(7)
    print(r.random(), r.choice([1, 2, 3]), r.sample(["x", "y", "z"], 2))
    r.seed(-5)
    print(r.randint(0, 10**15), 0 <= random.Random().random() < 1)
    names = [["a"], ["b"], ["c"]]
    print(random.choice(names), random.sample(names, 2))
    for bad in range(5):
        try:
            if bad == 0:
                print(random.randint(5, 1))
            elif bad == 1:
                print(random.choice([0][1:]))
            elif bad == 2:
                print(random.sample([1], 2))
            elif bad == 3:
                print(random.choices([1, 2], [0, 0]))
            else:
                print(random.randrange(3, 3))
        except (ValueError, IndexError) as e:
            print(type(e).__name__, bad)


if __name__ == "__main__":
    main()
