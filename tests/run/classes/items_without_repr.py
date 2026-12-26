from collections import deque


class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x: int = x
        self.y: int = y


def point(text: str) -> Point:
    left, right = text.split(",")
    return Point(int(left), int(right))


def main() -> None:
    rows: deque[deque[Point]] = deque()
    rows.append(deque())
    rows[0].append(point("5,6"))
    print(len(rows), rows[0][0].y)
    held: deque[deque[int]] = deque()
    held.append(deque([1, 2]))
    print(held, held == held, deque([1, 2]) in held, held.count(deque([1])))


if __name__ == "__main__":
    main()
