from collections import Counter


def main() -> None:
    words: Counter[str] = Counter()
    words.update([1, 2])
    words.update({1: 2})
    print(words)


if __name__ == "__main__":
    main()
