def copied(items: list[int]) -> list[int]:
    items = items.copy()
    items.append(1)
    return items


def ordered(items: list[int]) -> str:
    items = sorted(items)
    return f"{items[0]} of {items}"


def looped(items: list[int]) -> list[int]:
    """Adds 0, 1 and 2 to each item."""
    for i in range(3):
        items = [x + i for x in items]
    return items


def either(items: dict[str, int], more: bool) -> int:
    if more:
        items = {**items, "more": 1}
    return len(items)


def deep(tree: dict[str, list[list[int]]], rows: list[list[int]]) -> int:
    for key in tree:
        rows = tree[key]
    return len(rows)


def main() -> None:
    print(copied([1]), ordered([2, 1]), looped([1]), either({"a": 1}, True), deep({"a": [[1]]}, []))


if __name__ == "__main__":
    main()
