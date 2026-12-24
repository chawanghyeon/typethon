from dataclasses import dataclass


@dataclass
class Table:
    rows: dict[str, int]

    def setdefault(self, key: str, value: int) -> int:
        return self.rows.get(key, value)


def main() -> None:
    print(Table({"a": 1}).setdefault("b", 2))
    d = {"a": 1}
    print(d.setdefault("b", 2))


if __name__ == "__main__":
    main()
