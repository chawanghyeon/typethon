from datetime import date
from decimal import Decimal
from pathlib import Path


class Plain:
    def __init__(self) -> None:
        self.n: int = 1


class Spoken:
    def __init__(self) -> None:
        self.n: int = 1

    def __str__(self) -> str:
        return "spoken"


def main() -> None:
    template = "{}"
    print(template.format(Decimal("1.5")))
    print(template.format(Path("a")))
    print(template.format(date(2024, 1, 2)))
    print(template.format(Plain()))
    print(template.format(Spoken()))


if __name__ == "__main__":
    main()
