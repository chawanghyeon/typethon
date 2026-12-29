def shape(cells: set[tuple[int, int]]):
    if not cells:
        return ()
    r0 = min(r for r, c in cells)
    return tuple(sorted((r - r0, c) for r, c in cells))


def main() -> None:
    print(shape(set()), shape({(3, 1), (2, 2)}))


if __name__ == "__main__":
    main()
