def main() -> None:
    rows = [(1, 2, 3)]
    print([k for _, (k, v) in enumerate(rows)])
    first, second = 5
    for a, b in [1, 2]:
        print(a, b)
    key, value = {"a", "b"}


if __name__ == "__main__":
    main()
