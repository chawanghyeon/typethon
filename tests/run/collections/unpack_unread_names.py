def rows() -> list[tuple[int, str, float]]:
    return [(1, "a", 2.5), (2, "b", 3.5)]


def main() -> None:
    for _, _, x in rows():
        print(x)
    for _, name, _ in rows():
        print(name)
    _, _, z = rows()[0]
    print(z, [n for n, _, _ in rows()])
    for i, (_, s, _) in enumerate(rows()):
        print(i, s)
    _, _, w = 1, "k", 3
    print(w)


if __name__ == "__main__":
    main()
