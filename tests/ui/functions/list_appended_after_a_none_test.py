class Box:
    def __init__(self, size: int) -> None:
        self.size = size


def smallest(sizes: list[int], need: int) -> Box | None:
    for size in sizes:
        if size >= need:
            return Box(size)
    return None


def pack(needs: list[int]):
    boxes = []
    for need in needs:
        box = smallest([2, 4, 8], need)
        if box is None:
            continue
        boxes.append(box)
    return boxes


def report(boxes):
    for box in boxes:
        print(box.size)


def main() -> None:
    report(pack([1, 3, 9]))


if __name__ == "__main__":
    main()
