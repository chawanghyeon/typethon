def smoothed(values: list[float]) -> float | None:
    level = None
    for v in values:
        if level is None:
            level = v
        else:
            level = 0.5 * v + 0.5 * level
    return level


def smoothed_late(values: list[float]) -> float | None:
    level = None
    for v in values:
        level = 0.5 * v + 0.5 * level if level is not None else v
    return level


def lowest(values: list[int]) -> int | None:
    low = None
    for v in values:
        low = v if low is None or v < low else low
    return low


def came_from(edges: dict[str, str], start: str) -> list[str]:
    seen = {start: None}
    for a, b in edges.items():
        seen[b] = a
    return list(seen)


def path_from(edges: dict[str, str], goal: str) -> list[str]:
    path = []
    at = goal
    while at is not None:
        path.append(at)
        at = edges.get(at)
    return path


def route(edges: dict[str, list[str]], start: str, goal: str) -> list[str]:
    came = {start: None}
    queue = [start]
    while queue:
        at = queue.pop(0)
        for other in edges.get(at, []):
            if other not in came:
                came[other] = at
                queue.append(other)
    path = []
    step = goal
    while step is not None:
        path.append(step)
        step = came.get(step)
    return path[::-1]


def found_after(words: list[str], table: dict[str, int]) -> int:
    got = table["base"]
    total = got
    for word in words:
        got = table.get(word)
        if got is None:
            continue
        total += got
    return total if got is None else -total


def main() -> None:
    print(smoothed([1.0, 2.0, 4.0]), smoothed([]), smoothed_late([1.0, 2.0, 4.0]), lowest([3, 2, 5]), lowest([]))
    links = {"a": "b", "b": "c"}
    print(came_from(links, "a"), path_from(links, "a"))
    print(route({"a": ["b", "c"], "c": ["d"]}, "a", "d"))
    print(found_after(["x", "y"], {"base": 1, "x": 2}), found_after(["x"], {"base": 1, "x": 2}))


if __name__ == "__main__":
    main()
