from typing import Any


def kind(value: int | str | None) -> str:
    if type(value) is str:
        return value.upper()
    if type(value) is not int:
        return "none"
    return str(value + 1)


def count(value: int | None) -> int:
    return value if type(value) is int else 0


def rounds(row: dict[str, Any]) -> int:
    number = row.get("round")
    if type(number) is not int or number < 1:
        return 0
    return number


def main() -> None:
    print(rounds({"round": 2}), rounds({"round": "a"}), rounds({}))
    print(kind("a"), kind(1), kind(None), count(3), count(None))


if __name__ == "__main__":
    main()
