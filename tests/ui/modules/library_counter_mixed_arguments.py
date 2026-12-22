from collections import Counter


def main() -> None:
    print(Counter("ab", a=1))
    print(Counter(**{"a": 1}))


if __name__ == "__main__":
    main()
