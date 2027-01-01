def main() -> None:
    header = ["name", "size"]
    rows = [["a", "b"], ["ccc", "dddddd"]]
    for row in [header] + rows:
        print("|".join(row))
    print(header)
    for row in [header, header]:
        print(row)
    for row in [header] + [header]:
        print(row)
    for row in rows + [header] + [header]:
        print(row)
    print(header, rows)


if __name__ == "__main__":
    main()
