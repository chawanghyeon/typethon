from enum import Enum


class Mark(Enum):
    MISSING = "missing"


def shown(value: str | Mark | None = Mark.MISSING) -> str:
    if isinstance(value, Mark):
        return "nothing given"
    return "None" if value is None else value.upper()


def main() -> None:
    print(shown(), shown(None), shown("a"))


if __name__ == "__main__":
    main()
