def main() -> None:
    xs = [1, None, 2.5]
    total = 0.0
    for x in xs:
        total += x or 0.0
    print(total)
    rows = [("a", 1, None), ("b", 2.5, 3), ("c", None, 4.5)]
    print(rows)


if __name__ == "__main__":
    main()
