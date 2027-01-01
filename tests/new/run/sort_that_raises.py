from dataclasses import dataclass


@dataclass
class Key:
    number: int

    def __lt__(self, other: "Key") -> bool:
        if self.number == 3:
            raise ValueError("no order")
        return self.number < other.number


def main() -> None:
    rows = [("a", Key(number)) for number in range(20)]
    try:
        rows.sort()
    except ValueError as error:
        print(error, len(rows))


if __name__ == "__main__":
    main()
