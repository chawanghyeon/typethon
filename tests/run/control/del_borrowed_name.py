from dataclasses import dataclass


@dataclass
class Item:
    name: str
    marks: list[int]


def trim(count: int) -> list[str]:
    seen: list[str] = []
    items = [Item(str(i), [i]) for i in range(count)]
    while items:
        head = items[0]
        try:
            if head.marks[0] % 2 == 0:
                seen.append(head.name)
                del head
                items.pop(0)
                continue
            head.marks.append(7)
            seen.append(f"{head.name}:{head.marks}")
            del head
        finally:
            seen.append(f"left {len(items)}")
        items = [Item(item.name + "'", [*item.marks]) for item in items[1:]]
    return seen


def picked() -> None:
    items = [Item("a", [1]), Item("b", []), Item("c", [2, 3])]
    marked = [item for item in items if item.marks]
    print(len(marked))
    del marked
    items.clear()
    print(items)


def main() -> None:
    for count in range(5):
        print(trim(count))
    picked()


if __name__ == "__main__":
    main()
