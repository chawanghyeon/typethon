def name(value: int | bool) -> str:
    match value:
        case True:
            return "yes"
        case _:
            return "other"


def main() -> None:
    print(name(1))


if __name__ == "__main__":
    main()
