def rank(candidate: tuple[str, list[str], dict[str, list[int]]]) -> int:
    _, header, names = candidate
    return len(header) + len(names)


def both(xs: list[tuple[str, list[str]]]) -> int:
    n = 0
    for x in xs:
        name, parts = x
        n += len(name) + len(parts)
    name, parts = xs[0]
    return n + len(parts)


def main() -> None:
    print(rank(("a", ["b"], {})), both([("a", ["b"])]))


if __name__ == "__main__":
    main()
