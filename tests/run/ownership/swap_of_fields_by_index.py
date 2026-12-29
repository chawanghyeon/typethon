from dataclasses import dataclass


@dataclass
class Seat:
    row: int
    fare: float
    name: str


def main() -> None:
    seats = [Seat(1, 0.5, "a"), Seat(2, 0.25, "b")]
    i, j = 0, 1
    seats[i].name, seats[j].name = seats[j].name, seats[i].name
    seats[i].row, seats[j].row = seats[j].row, seats[i].row
    print(seats)
    i = j
    seats[i].name, seats[j].name = seats[j].name, seats[i].name
    print(seats)
    named = {"a": Seat(1, 2.0, "x"), "b": Seat(3, 4.0, "y")}
    named["a"].name, named["b"].name = named["b"].name, named["a"].name
    print(named)
    grid = [[1, 2], [3, 4]]
    for a, b in ((0, 1), (0, 0), (1, 1)):
        grid[a][0], grid[b][1] = grid[b][1], grid[a][0]
        print(grid)


if __name__ == "__main__":
    main()
