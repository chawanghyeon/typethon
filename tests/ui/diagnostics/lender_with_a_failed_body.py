from dataclasses import dataclass, field

from typethon import borrow, inout


@dataclass
class Table:
    names: dict[str, int] = field(default_factory=dict)


TABLES = [Table()]


@dataclass
class Parser:
    at: int

    @property
    def names(self) -> borrow[dict[str, int]]:
        global TABLES
        print(len(3))
        return TABLES[self.at].names

    def fill(self) -> None:
        global TABLES
        for table in TABLES:
            self.names.clear()
            print(table.names)


def main() -> None:
    parser = Parser(0)
    parser.fill()
    print(parser.names)


if __name__ == "__main__":
    main()
