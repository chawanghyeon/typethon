import random


def main() -> None:
    random.seed(42)
    print(random.random())
    print(random.randint(1, 100))
    print(random.randrange(10))
    print(random.randrange(5, 50, 5))
    print(random.uniform(1, 3))
    print(random.gauss(0.0, 1.0))
    print(random.gauss(1.0, 2.0))
    print(random.getrandbits(40))
    numbers = [1, 2, 3, 4, 5, 6, 7, 8]
    random.shuffle(numbers)
    print(numbers)
    print(random.choice(numbers))
    print(random.sample(numbers, 3))
    words = ["a", "bb", "ccc", "dddd"]
    random.shuffle(words)
    print(words)
    print(random.choice(words))
    print(random.sample(words, 2))
    big = [i * i for i in range(100)]
    print(random.sample(big, 10))
    print(random.sample(big, 4))
    random.seed(1099511627781)
    print(random.random())
    random.seed(-7)
    print(random.random())
    random.seed()
    value = random.random()
    print(value >= 0.0 and value < 1.0)


if __name__ == "__main__":
    main()
