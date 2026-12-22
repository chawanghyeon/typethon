from __future__ import annotations


class Table:
    def __init__(self) -> None:
        self.rows: dict[str, list[int]] = {}

    def pick(self, key: str) -> list[int]:
        return self.rows.get(key, [])


def main() -> None:
    print(Table().pick("a"))


if __name__ == "__main__":
    main()
