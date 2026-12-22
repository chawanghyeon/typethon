def next_one(n: int) -> int | None:
    if n > 2:
        return n
    return None


def stale(limit: int) -> int:
    cur = next_one(limit)
    if cur is None:
        return -1
    total = 0
    for step in range(3):
        total += cur
        cur = next_one(step)
    return total + cur


def main() -> None:
    print(stale(5))


if __name__ == "__main__":
    main()
