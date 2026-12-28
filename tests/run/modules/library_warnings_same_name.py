import math
import warnings
from collections.abc import Callable


def old(n: int) -> int:
    warnings.warn("old is old", DeprecationWarning, stacklevel=2)
    return n


class Matrix:
    def __init__(self, n: float) -> None:
        self.n: float = n

    def sqrt(self) -> float:
        warnings.warn("sqrt is old", DeprecationWarning, stacklevel=2)
        return math.sqrt(self.n)


def run(old: Callable[[int], int]) -> int:
    return old(3)


def run_twice(old: Callable[[int], int]) -> int:
    return run(old) + run(old)


def double(n: int) -> int:
    return n * 2


def main() -> None:
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        print(old(1), run(double), run_twice(double))
        print(Matrix(9.0).sqrt(), math.sqrt(16.0))
    print([(str(w.message), w.lineno) for w in seen])


if __name__ == "__main__":
    main()
