def main() -> None:
    rows = ["abc", "de"]
    widths = [1, *(len(row) for row in rows)]
    print(widths, max([4, *(len(row) for row in rows)]), {*(row[0] for row in rows)} == {"a", "d"})
    print((*(row.upper() for row in rows if len(row) > 2), "end"))


if __name__ == "__main__":
    main()
