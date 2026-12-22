import random


def main() -> None:
    words = ["a", "b"]
    print(random.choices(words, cum_weights=[1, 3], k=2))


if __name__ == "__main__":
    main()
