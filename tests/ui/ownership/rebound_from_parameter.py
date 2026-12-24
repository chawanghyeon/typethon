def doubled(items: list[int]) -> list[int]:
    return [2 * item for item in items]


def returned(items: list[int], rounds: int) -> list[int]:
    held = items
    for _ in range(rounds):
        held = doubled(held)
    return held


def previous(items: list[int], rounds: int) -> int:
    held = items
    total = 0
    for _ in range(rounds):
        before = held
        held = doubled(held)
        total += len(before)
    return total


def main() -> None:
    print(returned([1, 2], 2), previous([1, 2], 2))


if __name__ == "__main__":
    main()
