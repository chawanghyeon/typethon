def report(stock: dict[str, int]) -> list[str]:
    lines: list[str] = []
    for name, count in stock:
        lines.append(f"{name}: {count}")
    return lines


def rises(values: list[int]) -> int:
    count = 0
    for i in len(values):
        if i > 0 and values[i] > values[i - 1]:
            count += 1
    return count


def main() -> None:
    print(report({"apple": 3, "pear": 5}))
    print(rises([1, 3, 2, 4]))
    print([i * 2 for i in len("abc")])


if __name__ == "__main__":
    main()
