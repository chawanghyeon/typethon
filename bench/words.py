def make_text(n: int, seed: int) -> str:
    vocab = "the quick brown fox jumps over lazy dog and cat with hat in a box".split()
    words: list[str] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        w = vocab[seed % len(vocab)]
        words.append(w + str(seed % 97))
    return " ".join(words)


def count(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for w in text.split():
        counts[w] = counts.get(w, 0) + 1
    return counts


def main() -> None:
    n_words = 2000000
    counts = count(make_text(n_words, 42))
    total = 0
    best = ""
    best_n = 0
    for k, v in counts.items():
        total += v
        if v > best_n or (v == best_n and k < best):
            best_n = v
            best = k + ""
    print(len(counts), total, best, best_n)


if __name__ == "__main__":
    main()
