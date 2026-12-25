from dataclasses import dataclass

from typethon import own


class Box:
    def __init__(self, size: int) -> None:
        self.size: int = size


def keep(boxes: own[list[Box]], box: own[Box] = Box(1)) -> int:
    boxes.append(box)
    return len(boxes)


@dataclass
class Shelf:
    box: Box = Box(2)


def main() -> None:
    print(keep([]), Shelf().box.size)


if __name__ == "__main__":
    main()
