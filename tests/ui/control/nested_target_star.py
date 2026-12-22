def main() -> None:
    rows: list[tuple[int, tuple[int, int, int]]] = [(1, (2, 3, 4))]
    for a, (b, *rest) in rows:
        print(a, b, rest)


if __name__ == "__main__":
    main()
