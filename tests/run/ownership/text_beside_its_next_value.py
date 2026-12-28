def joined(a: str, b: str, c: str) -> str:
    return f"{a}|{b}|{c}"


def assigned() -> None:
    word = "a" * 3
    print(word + (word := word + "b") + word)
    print(joined(word, (word := word.upper()), word))
    print([word, (word := word + "-"), word])
    print(f"{word} {(word := word[1:])} {word}")
    print("{} {}".format(word, (word := word + "+")))
    print((word, len(word), (word := "z" + word), len(word)))
    print(word == (word := word + "!"), word)
    print("a" < word < (word := word + "~"), word)
    print((word := word + "1") + (word := word + "2"))


def called(start: str) -> None:
    word = start + "k"
    size = len(word)

    def longer() -> str:
        nonlocal word, size
        word = "x" + word
        size += 10
        return "p" + word

    print("a" < word < longer(), word)
    print(0 < size < len(longer()) + 9, size)
    print("a" < word < longer() < "q", word, size)
    print("a" < "b" < word < longer(), word)
    print(f"{word} {longer()} {word}")


def main() -> None:
    assigned()
    called("c")


if __name__ == "__main__":
    main()
