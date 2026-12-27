import tinypkg


def between(n: int) -> bool:
    return 1 < tinypkg.box(n).total() < 5


def same(n: int) -> bool:
    return n == int(tinypkg.add(n, 0)) == tinypkg.box(n).total()


def typed(n: int) -> bool:
    total: int = tinypkg.box(n).total()
    return 1 < total < int(tinypkg.add(n))
