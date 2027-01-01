from dataclasses import dataclass


@dataclass
class A:
    x: int


@dataclass
class B(A):
    y: int


class C(A):
    pass


def same(a: A, b: A) -> bool:
    return a == b


def dataclasses_of_a_base() -> None:
    print(same(A(1), A(1)), same(B(1, 2), B(1, 3)), same(B(1, 2), B(1, 2)), same(A(1), B(1, 2)), same(C(1), C(1)))
    print(same(A(1), C(1)), same(C(1), A(1)), [B(1, 2)] == [B(1, 2)])


class P:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __eq__(self, other: object) -> bool:
        print("P eq", self.n)
        return isinstance(other, P) and self.n == other.n


class Q(P):
    def __eq__(self, other: object) -> bool:
        print("Q eq", self.n)
        return isinstance(other, Q) and self.n == other.n


class R(P):
    pass


def overridden() -> None:
    ps: list[P] = [P(1), Q(1), R(1), Q(2)]
    for a in ps:
        for b in ps:
            print(a == b, a != b)
    print(ps[1] in ps, ps == ps)


class Cell:
    def __init__(self, value: int | None) -> None:
        self.value: int | None = value

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Cell):
            return NotImplemented
        return False


@dataclass
class Line:
    first: Cell | None
    width: int


@dataclass
class Row:
    first: Cell
    width: int


def same_object_first() -> None:
    line = Line(Cell(None), 4)
    print(line == line)
    row = Row(Cell(None), 4)
    print(row == row)
    pairs = [(1, Cell(None)), (2, Cell(5))]
    print(pairs == pairs)
    table = {"a": Cell(None), "b": Cell(2)}
    print(table == table)


def main() -> None:
    dataclasses_of_a_base()
    overridden()
    same_object_first()


if __name__ == "__main__":
    main()
