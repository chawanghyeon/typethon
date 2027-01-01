from typing import Self

from typethon import inout


class Keys:
    def __init__(self) -> None:
        self.step: int = 0
        self.xs: list[int] = [1, 2, 3, 4]
        self.grid: list[list[int]] = [[1], [2], [3]]

    def tick(self: inout[Self]) -> int:
        self.step += 1
        return self.step

    def shown(self: inout[Self]) -> int:
        return self.xs[self.tick()]

    def grown(self: inout[Self]) -> None:
        self.grid[self.tick()].append(4)


def main() -> None:
    counts = {"a": 1, "b": 2}
    for name in counts:
        counts[name] *= 10
    for name, count in counts.items():
        counts[name] += count
    for count in counts.values():
        counts["a"] -= count
    rows = {"a": [1], "b": [2]}
    for name in rows:
        rows[name].append(len(rows))
        for row in rows.values():
            row.append(0)
    print(counts, rows)
    try:
        counts["c"] += 1
    except KeyError as e:
        print("missing", e)
    keys = Keys()
    print(keys.shown())
    keys.grown()
    print(keys.grid)


if __name__ == "__main__":
    main()
