from typing import Any


def told(value: Any) -> str:
    match value:
        case None | int() | float() | str():
            return "plain"
        case list():
            return "many"
        case tuple():
            return "pair"


def main() -> None:
    print(told(1))


if __name__ == "__main__":
    main()
