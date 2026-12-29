from collections import Counter


def tokenize(text: str) -> list[str]:
    return text.lower().split()


def top_words(texts: list[str], n: int = 3) -> list[tuple[str, int]]:
    counter = Counter()
    for text in texts:
        counter.update(tokenize(text))
    return counter.most_common(n)


def lengths(texts: list[str]) -> dict[int, int]:
    sizes = Counter()
    sizes.update([len(word) for text in texts for word in text.split()])
    return dict(sizes)


def main() -> None:
    texts = ["the cat of a cat", "A dog"]
    print(top_words(texts))
    print(lengths(texts))


if __name__ == "__main__":
    main()
