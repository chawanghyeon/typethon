def missing(xs: list[int], n: int) -> None:
    try:
        print(xs.index(n))
    except ValueError as e:
        print(e)


def main() -> None:
    missing([1, 2], 7)
    missing([1, 2], -3)
    words = ["a", "it's"]
    for w in ["b\n", 'say "hi"', 'don\'t "x"', "é\t"]:
        try:
            print(words.index(w))
        except ValueError as e:
            print(e)
    flags = [True]
    try:
        print(flags.index(False))
    except ValueError as e:
        print(e)
    pairs = [(1, "a")]
    try:
        print(pairs.index((2, "b")))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
