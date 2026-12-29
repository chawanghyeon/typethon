import random
from contextlib import contextmanager


@contextmanager
def seeded(seed, label="run"):
    print("start", label)
    random.seed(seed)
    try:
        yield
    finally:
        print("end", label)


def main() -> None:
    with seeded(7):
        first = random.random()
    with seeded(7, "again"):
        print(first == random.random())


if __name__ == "__main__":
    main()
