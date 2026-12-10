def first(v: int | str) -> str:
    match v:
        case int(a, b):
            return f"{a} {b}"
        case _:
            return "other"


def second(v: int | str) -> str:
    match v:
        case str(upper="A"):
            return "a"
        case _:
            return "other"


def main() -> None:
    print(first(1), second("a"))


if __name__ == "__main__":
    main()
