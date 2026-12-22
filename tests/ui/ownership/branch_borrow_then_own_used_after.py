def main() -> None:
    rows = [["a"], ["b"]]
    if len(rows) > 1:
        first = rows[0]
    else:
        first = ["z"]
    print(first)


if __name__ == "__main__":
    main()
