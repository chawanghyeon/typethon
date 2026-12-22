from dataclasses import dataclass, replace


@dataclass
class Bag:
    items: list[int]
    name: str


def main() -> None:
    b = Bag([1], "b")
    print(replace(b, name="c"))


if __name__ == "__main__":
    main()
