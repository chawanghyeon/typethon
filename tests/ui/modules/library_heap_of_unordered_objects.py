from heapq import heappush


class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n


def main() -> None:
    boxes: list[Box] = []
    heappush(boxes, Box(1))
    heappush(boxes, Box(2))
    print(len(boxes))


if __name__ == "__main__":
    main()
