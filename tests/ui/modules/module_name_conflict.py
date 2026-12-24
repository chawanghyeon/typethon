import dataclasses
import decimal
import typing


class Decimal:
    pass


@dataclasses.dataclass
class P:
    x: typing.Any
    y: typing.List[int]
    z: decimal.Decimal


def main() -> None:
    field = 1
    print(dataclasses.field(), field, decimal.DefaultContext)


if __name__ == "__main__":
    main()
