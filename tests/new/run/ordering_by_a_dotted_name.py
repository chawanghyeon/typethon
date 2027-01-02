import functools
from dataclasses import dataclass


@functools.total_ordering
@dataclass
class A:
    n: int

    def __lt__(self, other: "A") -> bool:
        return self.n < other.n


def main() -> None:
    print(A(1) >= A(2), A(1) < A(2), A(2) > A(1), A(2) <= A(2))


if __name__ == "__main__":
    main()
