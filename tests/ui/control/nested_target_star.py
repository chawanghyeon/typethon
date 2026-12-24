def main() -> None:
    rows: list[tuple[int, tuple[int, str, int]]] = [(1, (2, "x", 4))]
    for a, (b, *rest) in rows:
        print(a, b, rest)


if __name__ == "__main__":
    main()
