def box(cells: list[tuple[int, int]]) -> tuple[int, int] | None:
    if not cells:
        return None
    return min(r for r, c in cells), min(c for r, c in cells)


def width(p: tuple[int, int] | None) -> int:
    a, b = p
    return b - a


def main() -> None:
    low, left = box([(3, 1), (2, 2)])
    print(low, left, width((1, 4)))


if __name__ == "__main__":
    main()
