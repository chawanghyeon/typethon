import math
from math import pi, inf

QUARTER = pi / 4


def area(r: float, scale: float = pi, most: float = inf) -> float:
    return min(r * r * scale, most)


def turn(x: float, by: float = -math.tau / 2, grid: list[int] = [0] * 3) -> float:
    return x + by + len(grid)




def main() -> None:
    print(area(2.0), area(2.0, 1.0), turn(1.0), QUARTER)
    table = {"sin": math.sin, "cos": math.cos}
    for name, f in table.items():
        print(name, f(0.5))
    print(list(map(math.floor, [1.5, -1.5])), sorted([3.5, -1.0], key=math.fabs))
    print(pow(38, -1, 137), pow(38, -2, 137), pow(3, -1, -7), pow(5, -1, 1))
    try:
        print(pow(2, -1, 4))
    except ValueError as error:
        print(error)
    print(max(map(math.sqrt, [4.0, 9.0])), math.fsum(x / 10 for x in range(10)), math.prod((2, 3.5)))


if __name__ == "__main__":
    main()
