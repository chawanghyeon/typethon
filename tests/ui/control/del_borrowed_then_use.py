def main() -> None:
    rows = [["a"], ["b"]]
    first = rows[0]
    print(first)
    del first
    rows.pop()
    print(first)


if __name__ == "__main__":
    main()
