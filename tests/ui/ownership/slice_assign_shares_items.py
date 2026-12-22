def main() -> None:
    rows = [[1], [2]]
    more = [[3], [4]]
    rows[1:] = more
    rows[:1] = rows[1:]
    print(rows)


if __name__ == "__main__":
    main()
