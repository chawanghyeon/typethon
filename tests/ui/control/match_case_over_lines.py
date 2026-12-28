from typing import Literal

Kind = Literal["add", "drop", "keep"]


def never(kind: Kind) -> int:
    match kind:
        case "add":
            return 1
        case "drop" | "keep":
            return 2
        case (
            "add"
            | "drop"
        ):
            return 3


def missing(kind: Kind) -> int:
    match kind:
        case "add":
            return 1
        case (  # the case of a drop
            "drop"
        ):
            return 2


def nested(kind: Kind, n: int) -> int:
    match kind:
        case "add":
            return 1
        case "drop":
            match n:
                case 1:
                    return 2
                case _:
                    print("other")
                    return 3


def main() -> None:
    print(never("keep"), missing("add"), nested("drop", 2))


if __name__ == "__main__":
    main()
