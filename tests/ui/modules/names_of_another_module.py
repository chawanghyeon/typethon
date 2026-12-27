from dataclasses import Enum, dataclass
from typing import inout


class Kind(Enum):
    SMALL = "small"
    LARGE = "large"


@dataclass
class Row:
    kind: Kind
    values: list[int]


def double_all(row: inout[Row]) -> None:
    for i in range(len(row.values)):
        row.values[i] *= 2


def main() -> None:
    row = Row(Kind.SMALL, [1, 2, 3])
    double_all(row)
    print(row.values, row.kind.value)


if __name__ == "__main__":
    main()
