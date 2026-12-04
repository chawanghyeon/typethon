def total(xs: list[int]) -> int:
    return sum(xs)


def main() -> None:
    xs = [10, 20, 30, 40, 50]
    print(xs[1:3], xs[:2], xs[3:], xs[:], xs[-2:], xs[:-1], xs[4:2], xs[-9:9])
    n = 2
    print(xs[n : n + 2], total(xs[1:]), len(xs[2:]))
    words = ["a", "bb", "ccc"]
    head = words[:2]
    head.append("d")
    print(head, words, words[1:] == ["bb", "ccc"])
    pairs = [(1, "x"), (2, "y")]
    print(pairs[1:])
    for w in words[1:]:
        print(w)
    rest = xs[1:]
    rest[0] = 99
    print(rest, xs)


if __name__ == "__main__":
    main()
