from __future__ import annotations


def neighbors(grid: list[list[bool]], r: int, c: int) -> int:
    count = 0
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            rr = r + dr
            cc = c + dc
            if 0 <= rr < len(grid) and 0 <= cc < len(grid[0]) and grid[rr][cc]:
                count += 1
    return count


def step(grid: list[list[bool]]) -> list[list[bool]]:
    new: list[list[bool]] = []
    for r in range(len(grid)):
        row: list[bool] = []
        for c in range(len(grid[r])):
            n = neighbors(grid, r, c)
            row.append(n == 3 or (grid[r][c] and n == 2))
        new.append(row)
    return new


def show(grid: list[list[bool]]) -> None:
    for row in grid:
        line = ""
        for cell in row:
            line += "#" if cell else "."
        print(line)


def main() -> None:
    grid: list[list[bool]] = []
    for _ in range(5):
        grid.append([False] * 5)
    grid[1][2] = True
    grid[2][2] = True
    grid[3][2] = True
    for _ in range(2):
        show(grid)
        print()
        grid = step(grid)


if __name__ == "__main__":
    main()
