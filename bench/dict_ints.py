def make_values(n: int, seed: int) -> list[int]:
    values: list[int] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        values.append(seed % 100003)
    return values


def count(values: list[int]) -> dict[int, int]:
    counts: dict[int, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts


def group(values: list[int]) -> dict[int, list[int]]:
    groups: dict[int, list[int]] = {}
    for value in values:
        groups.setdefault(value % 5003, []).append(value)
    return groups


def main() -> None:
    n_values = 50000
    values = make_values(n_values, 42)
    counts = count(values)
    repeated = 0
    for value in values:
        if counts[value] > 1:
            repeated += 1
    print(len(counts), repeated)
    groups = group(values)
    largest = 0
    check = 0
    for key in sorted(groups):
        members = groups[key]
        largest = max(largest, len(members))
        check = (check * 31 + len(members) + sum(members)) % 1000000007
    print(len(groups), largest, check)


if __name__ == "__main__":
    main()
