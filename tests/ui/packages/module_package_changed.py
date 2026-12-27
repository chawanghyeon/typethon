import tinypkg


def moved() -> None:
    xs = [1]
    tinypkg.shuffle(xs)
    print(xs)


def read(xs: list[int]) -> None:
    tinypkg.shuffle(xs)


def changed() -> None:
    d: dict[str, int] = tinypkg.table()
    d["a"] = 5
    print(d)


def nested() -> None:
    rows: list[list[int]] = tinypkg.grid()
    rows[0].append(3)
    kept: list[list[int]] = tinypkg.grid().copy()
    kept.append([1])
    made: list[int] = list(tinypkg.squares(3))
    made.append(1)
    print(rows, kept, made)
