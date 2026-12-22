from functools import cached_property


class Box:
    def __init__(self, items: list[int]) -> None:
        self.items = items

    @cached_property
    def total(self) -> int:
        return sum(self.items)


def main() -> None:
    print(Box([1]).total)


if __name__ == "__main__":
    main()
