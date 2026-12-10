def number(v: int | str) -> str:
    match v:
        case 1.5:
            return "float"
        case _:
            return "other"


def listed(v: int | str) -> str:
    match v:
        case list():
            return "list"
        case _:
            return "other"


def main() -> None:
    print(number(1), listed("a"))


if __name__ == "__main__":
    main()
