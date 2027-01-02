def main() -> None:
    n = 1
    q = "x"
    mixed = {"a": n, "b": q, "c": [1, 2], "d": None}
    print(mixed)
    rows = [1, [2]]
    print(rows)
    print({"a": n, "c": [1, 2]})


if __name__ == "__main__":
    main()
