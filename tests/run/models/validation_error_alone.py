from pydantic import ValidationError


def number(text: str) -> int:
    try:
        return int(text)
    except ValidationError:
        return -2
    except ValueError:
        return -1


def main() -> None:
    print(number("4"), number("x"))


if __name__ == "__main__":
    main()
