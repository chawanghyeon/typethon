class Seat:
    def __init__(self, row: int) -> None:
        self.row = row


def same_name(first: str, second: str) -> bool:
    return first is second


def other_count(count: int, limit: int) -> bool:
    return count is not limit


def same_seat(first: Seat, second: Seat) -> bool:
    return first is second


def main() -> None:
    print(same_name("a", "a"), other_count(1, 2))


if __name__ == "__main__":
    main()
