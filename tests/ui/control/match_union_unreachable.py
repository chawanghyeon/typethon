def describe(v: int | str) -> str:
    match v:
        case int():
            return "int"
        case 3:
            return "three"
        case str(s):
            return s


def main() -> None:
    print(describe(3))


if __name__ == "__main__":
    main()
