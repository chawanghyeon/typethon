def main() -> None:
    rows = [[3, 1], [2, 9], [5]]
    print(list(map(max, [1, 5], [3, 2])), list(map(pow, [2, 3], [3, 2])), list(map(sorted, rows)))
    print(sorted(rows, key=sum), max(rows, key=min), min(rows, key=max))
    print(list(filter(any, [[0, 1], [0]])), all(map(all, rows)))
    sums = map(sum, rows)
    print(next(sums), list(sums))
    rows.sort(key=sum)
    print(rows)


if __name__ == "__main__":
    main()
