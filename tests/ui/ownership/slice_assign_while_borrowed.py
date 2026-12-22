def main() -> None:
    rows = [[1], [2], [3]]
    first = rows[0]
    rows[0:2] = [[9]]
    print(first)
    del rows[1:]
    print(first)


if __name__ == "__main__":
    main()
