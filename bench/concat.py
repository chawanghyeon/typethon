def make_word(parts: list[str], seed: int) -> str:
    word = ""
    for _ in range(4):
        word += parts[seed % len(parts)]
        seed //= 7
    return word


def make_text(n: int, seed: int) -> str:
    parts = ["a", "ka", "tro", "li", "stra", "mo", "en"]
    text = ""
    for i in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        if i > 0:
            text += " "
        text += make_word(parts, seed)
    return text


def main() -> None:
    n_words = 40000
    text = make_text(n_words, 42)
    print(len(text), text.count("ka"), text.count("stra"))
    print(text[:30])


if __name__ == "__main__":
    main()
