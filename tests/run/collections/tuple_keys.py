def neighbors(x: int, y: int) -> list[tuple[int, int]]:
    return [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]


def reachable(walls: set[tuple[int, int]], size: int) -> set[tuple[int, int]]:
    seen: set[tuple[int, int]] = {(0, 0)}
    frontier = [(0, 0)]
    while frontier:
        x, y = frontier.pop()
        for nx, ny in neighbors(x, y):
            if 0 <= nx < size and 0 <= ny < size and (nx, ny) not in walls and (nx, ny) not in seen:
                seen.add((nx, ny))
                frontier.append((nx, ny))
    return seen


def distances(walls: set[tuple[int, int]], size: int) -> dict[tuple[int, int], int]:
    dist: dict[tuple[int, int], int] = {(0, 0): 0}
    queue = [(0, 0)]
    i = 0
    while i < len(queue):
        x, y = queue[i]
        i += 1
        for p in neighbors(x, y):
            if 0 <= p[0] < size and 0 <= p[1] < size and p not in walls and p not in dist:
                dist[p] = dist[(x, y)] + 1
                queue.append(p)
    return dist


def main() -> None:
    walls = {(1, 1), (1, 2), (2, 1), (3, 3), (-1, -2)}
    open_cells = reachable(walls, 5)
    print(len(open_cells), open_cells)
    print(sorted(open_cells)[:6], (4, 4) in open_cells)
    corner, named = (4, 4), ("b", 2)
    print(corner in ((1, 2), (4, 4)), (5, 6) not in ((1, 2), corner), named in (("a", 1), ("b", 2)))
    dist = distances(walls, 5)
    print(dist[(4, 4)], dist.get((1, 1), -1), len(dist), [(k, v) for k, v in dist.items()][:4])
    print({(1, 2), (3, -4), (5, 6)}, {((5, 6), True), ((1, -2), False), ((0, 0), True)})
    print({(n, n * n) for n in range(-6, 6)}, set(neighbors(0, 0)))
    for x, y in walls:
        print(x * 10 + y, end=" ")
    print()
    for k, d in dist.items():
        if k[0] + k[1] < 2:
            print(k, k[0], d)
    corners = {(0, 0), (0, 4), (4, 0), (4, 4)}
    print(corners & open_cells, corners - open_cells, walls | corners, walls ^ {(1, 1), (9, 9)})
    corners.discard((0, 4))
    print(corners.pop(), corners, (True, -1) in {(True, -1), (False, 0)})
    print({(1 << 62, -(1 << 62)), (-1, -2), (1 << 61, 7)})
    try:
        walls.remove((7, 7))
    except KeyError as e:
        print("missing", e)
    try:
        print(dist[(9, 9)])
    except KeyError as e:
        print("missing", e)
    names = {("ann", 3), ("bo", 1), ("ann", 3)}
    print(len(names), ("bo", 1) in names, sorted(names), sorted(names, key=lambda p: p[1]))
    tally: dict[tuple[str, int], int] = {}
    for p in [("ann", 3), ("bo", 1), ("ann", 3), ("cy", 0)]:
        tally[p] = tally.get(p, 0) + 1
    print(tally, tally[("ann", 3)], ("bo", 2) in tally)
    pairs = [(1, 2), (3, 4), (1, 2)]
    print((1, 2) in pairs, pairs.index((3, 4)), pairs.count((1, 2)), (5, 6) not in pairs)
    try:
        raise KeyError((1, "a"))
    except KeyError as e:
        print("raised", e)
    del dist[(0, 0)]
    print(len(dist), (0, 0) in dist, {((1, 2), (3, 4)): "a"}[((1, 2), (3, 4))])


if __name__ == "__main__":
    main()
