def main() -> None:
    rows = [[1, 2], [3]]
    print(list(zip(*rows, strict=True)))
    print(list(zip(rows, *rows)))
    print(list(zip(*[(1, "a")])))
    print(list(zip(*[[[1]], [[2]]])))


if __name__ == "__main__":
    main()
