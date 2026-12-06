from dataclasses import dataclass


@dataclass
class Box:
    items: list[int]


def pick(xs: list[int]) -> int:
    return len(xs) - 1


def main() -> None:
    grid = [[1, 2, 3], [4, 5]]
    d = {1: [5, 6], 2: [7]}
    b = Box([9, 8, 7])
    i = 1
    print(grid[i][len(grid[i]) - 1], d[1][len(d[1]) - 1], b.items[pick(b.items)])
    grid[0][len(grid[0]) - 1] = 30
    d[2][pick(d[2])] += 70
    b.items[pick(b.items)] = 0
    grid[1][abs(-1)] -= 1
    print(grid, d, b.items)


if __name__ == "__main__":
    main()
