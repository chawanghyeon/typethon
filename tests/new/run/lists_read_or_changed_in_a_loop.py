def main() -> None:
    a = [1]
    b = [2]
    for row in [a, b]:
        row.append(3)
        print(row)
    c = [1]
    d = [2]
    print([len(x) for x in [c, d]], c, d)
    both = [c, d]
    print(both, any(x == [[1], [2]] for x in [both, both]))


if __name__ == "__main__":
    main()
