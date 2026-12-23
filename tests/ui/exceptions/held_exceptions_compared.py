from dataclasses import dataclass


@dataclass
class Outcome:
    name: str
    error: Exception | None


def lists() -> None:
    errors: list[Exception] = [ValueError("a"), KeyError("b")]
    others: list[Exception] = [ValueError("a")]
    print(errors == others)


def objects() -> None:
    first = Outcome("a", ValueError("bad"))
    second = Outcome("a", None)
    print(first == second)


def main() -> None:
    lists()
    objects()


if __name__ == "__main__":
    main()
