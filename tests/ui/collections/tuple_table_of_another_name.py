SIDES = (2, 3)


class Grid:
    def __init__(self, sizes: tuple[int, int]) -> None:
        self.sizes: tuple[int, int] = sizes

    def side(self, i: int) -> int:
        return self.sizes.index(i)


def area(dims: tuple[int, int]) -> int:
    total = 1
    for i in range(2):
        total += dims.count(i)
    return total


def widest() -> int:
    SIDES = (7, 8)
    return max(SIDES.index(k) for k in (7, 8))


def main() -> None:
    dims = (3, 4)
    sizes = (5, 6)
    w, h = dims
    print(area(dims), w + h, widest(), SIDES[0])
    print([Grid(sizes).side(i) for i in (5, 6)])


if __name__ == "__main__":
    main()
